"""高德 Web 服务 API 异步代理客户端（含令牌桶限流与二级 LRU 缓存，成员 A 负责）."""

import asyncio
import re
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.config import get_settings


def _as_text(value: Any) -> str:
    """高德对无值字段返回空列表 []，统一安全转换为字符串."""
    return value if isinstance(value, str) else ""


def _to_int(value: Any, default: int = 0) -> int:
    """高德数字字段可能是字符串，安全转为整数."""
    try:
        return int(float(_as_text(value) or value))
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(_as_text(value) or value)
    except (TypeError, ValueError):
        return default


def _append_polyline(target: List[str], polyline: Any) -> None:
    """把高德 'lng,lat;lng,lat' 折线串追加到目标点列，并去掉相邻重复点."""
    text = _as_text(polyline)
    if not text:
        return
    for pair in text.split(";"):
        pair = pair.strip()
        if not pair or "," not in pair:
            continue
        if not target or target[-1] != pair:
            target.append(pair)


def _collect_walking_points(walking: Dict[str, Any], points: List[str]) -> None:
    """公交方案中的步行段（含步行导航步骤折线）."""
    steps = walking.get("steps") or []
    for step in steps:
        if isinstance(step, dict):
            _append_polyline(points, step.get("polyline"))
    if not steps:
        _append_polyline(points, walking.get("polyline"))


def _collect_bus_points(bus: Dict[str, Any], points: List[str]) -> None:
    """公交/地铁乘车段：取第一条（推荐）线路的站点折线."""
    lines = bus.get("buslines") or []
    if lines and isinstance(lines[0], dict):
        _append_polyline(points, lines[0].get("polyline"))


def _collect_railway_points(railway: Dict[str, Any], points: List[str]) -> None:
    """城际铁路段：用上/下车站坐标衔接."""
    for key in ("dep_station", "arr_station"):
        station = railway.get(key)
        if isinstance(station, dict):
            _append_polyline(points, station.get("location"))


def _transit_line_name(segment: Dict[str, Any]) -> str:
    """提取公交方案内的线路名，用于生成「地铁2号线 → 402路」式摘要."""
    bus = segment.get("bus")
    if isinstance(bus, dict):
        lines = bus.get("buslines") or []
        if lines and isinstance(lines[0], dict):
            return _as_text(lines[0].get("name")).split("(")[0]
    railway = segment.get("railway")
    if isinstance(railway, dict):
        rail_name = _as_text(railway.get("name"))
        if rail_name:
            return rail_name
    return ""


def parse_route_response(data: Optional[Dict[str, Any]], mode: str) -> Optional[Dict[str, Any]]:
    """解析高德路径规划响应，输出统一结构（真实道路折线 polyline + 距离耗时）.

    步行/驾车：拼接 route.paths[0].steps[].polyline；
    公交：在 route.transits 中择优（耗时最短），依序拼接步行段、乘车段与铁路段折线。
    """
    if not isinstance(data, dict) or data.get("status") != "1":
        return None
    route = data.get("route")
    if not isinstance(route, dict):
        return None

    if mode == "transit":
        transits = route.get("transits") or []
        if not transits:
            return None
        best = min(transits, key=lambda t: _to_int(t.get("duration"), 10**9))
        points: List[str] = []
        line_names: List[str] = []
        rides = []
        segments = best.get("segments") or []
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            walking = segment.get("walking")
            if isinstance(walking, dict):
                _collect_walking_points(walking, points)
            bus = segment.get("bus")
            if isinstance(bus, dict):
                _collect_bus_points(bus, points)
                lines = bus.get("buslines") or []
                line = next((entry for entry in lines if isinstance(entry, dict)), None)
                if line:
                    boarding = line.get("departure_stop") or {}
                    alighting = line.get("arrival_stop") or {}
                    name = _as_text(line.get("name"))
                    direction_parts = re.match(r"^(.*?)\s*[（(]([^()（）]+?)(?:--+|→|至)([^()（）]+)[）)]$", name)
                    rides.append({
                        "line": direction_parts[1] if direction_parts else name,
                        "board": str(boarding.get("name") or "") if isinstance(boarding, dict) else "",
                        "alight": str(alighting.get("name") or "") if isinstance(alighting, dict) else "",
                        "direction": direction_parts[3].strip() if direction_parts else _as_text(line.get("direction")),
                        "boardLocation": _as_text(boarding.get("location")) if isinstance(boarding, dict) else "",
                        "alightLocation": _as_text(alighting.get("location")) if isinstance(alighting, dict) else "",
                    })
            railway = segment.get("railway")
            if isinstance(railway, dict):
                _collect_railway_points(railway, points)
            name = _transit_line_name(segment)
            if name and (not line_names or line_names[-1] != name):
                line_names.append(name)

        duration_sec = _to_int(best.get("duration"))
        return {
            "mode": "transit",
            "source": "amap",
            "distanceMeters": _to_int(best.get("distance")),
            "durationSec": duration_sec,
            "durationMin": max(1, round(duration_sec / 60)),
            "polyline": ";".join(points),
            "pointCount": len(points),
            "transit": {
                "cost": _to_float(best.get("cost")),
                "walkingDistanceMeters": _to_int(best.get("walking_distance")),
                "segmentCount": len(segments),
                "lineNames": line_names,
                "rides": rides,
                "lineSummary": " → ".join(line_names) or "步行",
                "alternativeCount": len(transits),
            },
        }

    paths = route.get("paths") or []
    if not paths:
        return None
    path = paths[0]
    points = []
    steps = path.get("steps") or []
    for step in steps:
        if isinstance(step, dict):
            _append_polyline(points, step.get("polyline"))

    duration_sec = _to_int(path.get("duration"))
    return {
        "mode": mode,
        "source": "amap",
        "distanceMeters": _to_int(path.get("distance")),
        "durationSec": duration_sec,
        "durationMin": max(1, round(duration_sec / 60)),
        "polyline": ";".join(points),
        "pointCount": len(points),
        "stepCount": len(steps),
        "tolls": _to_float(path.get("tolls")),
    }


class _TokenBucketLimiter:
    """简单异步令牌桶限流器，防止并发请求触发高德 QPS 上限."""

    def __init__(self, qps: int = 3) -> None:
        self._interval = 1.0 / max(qps, 1)
        self._lock = asyncio.Lock()
        self._last_ts = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait_sec = self._last_ts + self._interval - now
            if wait_sec > 0:
                await asyncio.sleep(wait_sec)
            self._last_ts = time.monotonic()


class AmapClient:
    """高德地图 Web 服务 API 异步代理，内置 LRU 缓存与本地降级能力."""

    BASE_URL = "https://restapi.amap.com/v3"

    def __init__(self, max_cache_size: int = 512) -> None:
        settings = get_settings()
        self.api_key = settings.AMAP_WEB_SERVICE_KEY
        self._limiter = _TokenBucketLimiter(settings.AMAP_QPS_LIMIT)
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self._max_cache_size = max_cache_size
        # 记录最近一次失败原因，供接口层做降级说明（如 INVALID_USER_KEY / 限流超时）
        self.last_error: str = ""

    def _get_cache(self, key: str) -> Optional[Any]:
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def _set_cache(self, key: str, value: Any) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        if len(self._cache) > self._max_cache_size:
            self._cache.popitem(last=False)

    async def _request(self, path: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.api_key:
            self.last_error = "AMAP_KEY_NOT_CONFIGURED"
            return None
        cache_key = f"{path}:{sorted(params.items())}"
        cached = self._get_cache(cache_key)
        if cached is not None:
            self.last_error = ""
            return cached

        await self._limiter.acquire()
        query = {**params, "key": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{self.BASE_URL}{path}", params=query)
                if resp.status_code == 429:
                    self.last_error = "AMAP_RATE_LIMIT"
                    return None
                if resp.status_code != 200:
                    self.last_error = "AMAP_AUTH" if resp.status_code in (401, 403) else "AMAP_SERVICE_UNAVAILABLE"
                    return None
                data = resp.json()
            if data.get("status") == "1":
                self.last_error = ""
                self._set_cache(cache_key, data)
                return data
            info = (_as_text(data.get("info")) or "").upper()
            if any(word in info for word in ("LIMIT", "QUOTA", "OVER_QUERY")):
                self.last_error = "AMAP_RATE_LIMIT"
            elif any(word in info for word in ("KEY", "SIGNATURE", "PRIVILEGE", "NOT_ALLOWED")):
                self.last_error = "AMAP_AUTH"
            else:
                self.last_error = "AMAP_NO_ROUTE"
        except httpx.TimeoutException:
            self.last_error = "AMAP_TIMEOUT"
        except httpx.TransportError:
            self.last_error = "AMAP_NETWORK"
        except (ValueError, TypeError, AttributeError):
            self.last_error = "AMAP_INVALID_RESPONSE"
        return None

    async def search_poi(self, keywords: str, city: str = "武汉", limit: int = 5) -> List[Dict[str, Any]]:
        """关键字搜索真实 POI."""
        data = await self._request(
            "/place/text",
            {"keywords": keywords, "city": city, "citylimit": "true", "offset": limit},
        )
        return (data or {}).get("pois", [])

    async def search_around(
        self, lng: float, lat: float, keywords: str = "", radius_m: int = 1000, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """周边缓冲区搜索真实餐饮/酒店 POI."""
        data = await self._request(
            "/place/around",
            {"location": f"{lng:.6f},{lat:.6f}", "keywords": keywords, "radius": radius_m, "offset": limit},
        )
        return (data or {}).get("pois", [])

    async def get_weather(self, adcode: str = "420100") -> Dict[str, Any]:
        """获取武汉市（adcode=420100）预报天气，无 Key 时返回安全默认晴好结构."""
        data = await self._request("/weather/weatherInfo", {"city": adcode, "extensions": "all"})
        if data and data.get("forecasts"):
            casts = data["forecasts"][0].get("casts", [])
            has_rain = any("雨" in c.get("dayweather", "") for c in casts[:3])
            return {"city": "武汉", "casts": casts[:4], "has_rain_alert": has_rain, "source": "amap"}
        return {
            "city": "武汉",
            "casts": [{"date": "2026-12-12", "dayweather": "多云", "daytemp": "15", "nighttemp": "7"}],
            "has_rain_alert": False,
            "source": "fallback",
        }

    async def get_route_raw(
        self, origin: Tuple[float, float], destination: Tuple[float, float], mode: str = "transit"
    ) -> Optional[Dict[str, Any]]:
        """调用高德路径规划 API 返回原始响应（未配 Key 或限流时返回 None 交由上层估算）."""
        orig_str = f"{origin[0]:.6f},{origin[1]:.6f}"
        dest_str = f"{destination[0]:.6f},{destination[1]:.6f}"
        endpoint_map = {
            "walking": "/direction/walking",
            "driving": "/direction/driving",
            "transit": "/direction/transit/integrated",
        }
        path = endpoint_map.get(mode, "/direction/driving")
        params: Dict[str, Any] = {"origin": orig_str, "destination": dest_str}
        if mode == "transit":
            params["city"] = "武汉"
        return await self._request(path, params)

    async def get_route(
        self, origin: Tuple[float, float], destination: Tuple[float, float], mode: str = "transit"
    ) -> Optional[Dict[str, Any]]:
        """返回解析后的真实道路路线：距离、耗时与拼接好的高德 polyline 折线.

        结构：{mode, source, distanceMeters, durationSec, durationMin, polyline, pointCount, transit?}
        """
        raw = await self.get_route_raw(origin, destination, mode=mode)
        return parse_route_response(raw, mode)
