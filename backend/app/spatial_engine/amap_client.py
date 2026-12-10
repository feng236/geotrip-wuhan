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


def _optional_float(value: Any) -> Optional[float]:
    """高德数值字段可能是字符串、空列表或缺失，无值时返回 None（区别于 0）."""
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str:
    """高德字符串字段常以空列表 [] 表示无值."""
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    return str(value).strip() if value not in (None, "[]") else ""


# 周边检索类目 → 高德 typecode（v3 place/around 支持用 | 合并多个类型）
NEARBY_KIND_SPECS: Dict[str, Dict[str, str]] = {
    "food": {"types": "050000", "keywords": "", "nodeType": "FOOD", "label": "餐饮"},
    "hotel": {"types": "100000", "keywords": "", "nodeType": "HOTEL", "label": "住宿"},
    "transit": {"types": "150500|150700", "keywords": "", "nodeType": "TRANSIT", "label": "交通站点"},
    "parking": {"types": "150900", "keywords": "", "nodeType": "PARKING", "label": "停车场"},
}


def parse_nearby_poi(poi: Dict[str, Any], kind: str) -> Optional[Dict[str, Any]]:
    """把高德 place/around 单条 POI 规整成前端可直接渲染的扁平结构.

    关键点：评分/人均/营业时间藏在 `biz_ext` 里，且类型不统一
    （字符串 "4.4"、空列表 []、缺失），必须逐字段容错。
    """
    if not isinstance(poi, dict):
        return None
    name = _clean_text(poi.get("name"))
    location = _clean_text(poi.get("location"))
    if not name or "," not in location:
        return None
    try:
        lng_text, lat_text = location.split(",", 1)
        lng, lat = float(lng_text), float(lat_text)
    except (TypeError, ValueError):
        return None

    biz = poi.get("biz_ext") if isinstance(poi.get("biz_ext"), dict) else {}
    rating = _optional_float(biz.get("rating"))
    cost = _optional_float(biz.get("cost"))
    if cost is None or cost <= 0:
        cost = None
    if rating is not None and rating <= 0:
        rating = None

    spec = NEARBY_KIND_SPECS.get(kind) or NEARBY_KIND_SPECS["food"]
    type_parts = [part.strip() for part in _clean_text(poi.get("type")).split(";") if part.strip()]
    distance = _optional_float(poi.get("distance"))

    return {
        "poiId": _clean_text(poi.get("id")) or f"{lng:.5f}_{lat:.5f}_{name}",
        "name": name,
        "address": _clean_text(poi.get("address")) or "武汉市",
        "location": {"lng": lng, "lat": lat},
        "distance": int(distance) if distance is not None else None,
        "rating": round(rating, 1) if rating is not None else None,
        "cost": round(cost, 2) if cost is not None else None,
        "openHours": _clean_text(biz.get("open_time")),
        "tel": _clean_text(poi.get("tel")),
        "typeLabel": (type_parts[1] if len(type_parts) > 1 else type_parts[0]) if type_parts else spec["label"],
        "typecode": _clean_text(poi.get("typecode")),
        "nodeType": spec["nodeType"],
        "source": "amap",
    }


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
        """周边缓冲区搜索真实餐饮/酒店 POI（原始高德结构，保留向后兼容）."""
        data = await self._request(
            "/place/around",
            {"location": f"{lng:.6f},{lat:.6f}", "keywords": keywords, "radius": radius_m, "offset": limit},
        )
        return (data or {}).get("pois", [])

    async def search_nearby_kind(
        self,
        lng: float,
        lat: float,
        kind: str = "food",
        radius_m: int = 1000,
        limit: int = 8,
        meal_slot: str = "LUNCH",
    ) -> List[Dict[str, Any]]:
        """按类目检索周边设施，返回已解析 biz_ext（评分/人均/营业时间）的扁平结构.

        kind: food | hotel | transit | parking
        过早（BREAKFAST）没有独立高德类目，用「热干面」关键词命中早餐店。
        """
        spec = NEARBY_KIND_SPECS.get(kind) or NEARBY_KIND_SPECS["food"]
        keywords = spec["keywords"]
        if kind == "food" and meal_slot == "BREAKFAST":
            keywords = "热干面"
        params: Dict[str, Any] = {
            "location": f"{lng:.6f},{lat:.6f}",
            "radius": radius_m,
            "types": spec["types"],
            "offset": max(1, min(int(limit), 25)),
            "extensions": "all",
            # 餐饮/住宿按综合权重排序，交通/停车按距离排序
            "sortrule": "weight" if kind in ("food", "hotel") else "distance",
        }
        if keywords:
            params["keywords"] = keywords
        data = await self._request("/place/around", params)
        pois = (data or {}).get("pois") or []
        items = [parse_nearby_poi(poi, kind) for poi in pois]
        return [item for item in items if item]

    async def get_weather(self, adcode: str = "420100", target_date: Optional[str] = None) -> Dict[str, Any]:
        """获取武汉市（adcode=420100）预报天气，无 Key 或失败时返回安全默认结构.

        target_date（YYYY-MM-DD）用于取行程首日天气；不传则取预报第一天。
        高德 weatherInfo 免费版只给未来 3~4 天，超出范围时回落为最近一天并标注。
        """
        data = await self._request("/weather/weatherInfo", {"city": adcode, "extensions": "all"})
        casts: List[Dict[str, Any]] = []
        if isinstance(data, dict) and data.get("forecasts"):
            forecasts = data["forecasts"] or []
            if forecasts and isinstance(forecasts[0], dict):
                casts = forecasts[0].get("casts") or []

        if not casts:
            return {
                "city": "武汉",
                "adcode": adcode,
                "casts": [],
                "today": None,
                "hasRainAlert": False,
                "rainDates": [],
                "source": "fallback",
                "message": self.last_error or "AMAP_WEATHER_UNAVAILABLE",
            }

        normalized = [
            {
                "date": _clean_text(c.get("date")),
                "week": _clean_text(c.get("week")),
                "dayWeather": _clean_text(c.get("dayweather")),
                "nightWeather": _clean_text(c.get("nightweather")),
                "dayTemp": _clean_text(c.get("daytemp")),
                "nightTemp": _clean_text(c.get("nighttemp")),
                "dayWind": _clean_text(c.get("daywind")),
                "dayPower": _clean_text(c.get("daypower")),
            }
            for c in casts
            if isinstance(c, dict)
        ]
        rain_dates = [
            c["date"] for c in normalized
            if "雨" in c["dayWeather"] or "雨" in c["nightWeather"]
        ]
        today = next((c for c in normalized if target_date and c["date"] == target_date), None)
        if today is None:
            today = normalized[0]
        return {
            "city": "武汉",
            "adcode": adcode,
            "casts": normalized,
            "today": today,
            "isRainy": ("雨" in today["dayWeather"]) or ("雨" in today["nightWeather"]),
            "hasRainAlert": bool(rain_dates),
            "rainDates": rain_dates,
            "requestedDate": target_date,
            "dateMatched": bool(target_date and today["date"] == target_date),
            "source": "amap",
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
