import asyncio
import re
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.config import get_settings


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _to_int(value: Any, default: int = 0) -> int:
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
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str:
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    return str(value).strip() if value not in (None, "[]") else ""


NEARBY_KIND_SPECS: Dict[str, Dict[str, str]] = {
    "food": {"types": "050000", "keywords": "", "nodeType": "FOOD", "label": "餐饮"},
    "hotel": {"types": "100000", "keywords": "", "nodeType": "HOTEL", "label": "住宿"},
    "transit": {"types": "150500|150700", "keywords": "", "nodeType": "TRANSIT", "label": "交通站点"},
    "parking": {"types": "150900", "keywords": "", "nodeType": "PARKING", "label": "停车场"},
}


def parse_nearby_poi(poi: Dict[str, Any], kind: str) -> Optional[Dict[str, Any]]:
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
    steps = walking.get("steps") or []
    for step in steps:
        if isinstance(step, dict):
            _append_polyline(points, step.get("polyline"))
    if not steps:
        _append_polyline(points, walking.get("polyline"))


def _collect_bus_points(bus: Dict[str, Any], points: List[str]) -> None:
    lines = bus.get("buslines") or []
    if lines and isinstance(lines[0], dict):
        _append_polyline(points, lines[0].get("polyline"))


def _collect_railway_points(railway: Dict[str, Any], points: List[str]) -> None:
    for key in ("dep_station", "arr_station"):
        station = railway.get(key)
        if isinstance(station, dict):
            _append_polyline(points, station.get("location"))


def _transit_line_name(segment: Dict[str, Any]) -> str:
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

    BASE_URL = "https://restapi.amap.com/v3"

    def __init__(self, max_cache_size: int = 512) -> None:
        settings = get_settings()
        self.api_key = settings.AMAP_WEB_SERVICE_KEY
        self._limiter = _TokenBucketLimiter(settings.AMAP_QPS_LIMIT)
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self._max_cache_size = max_cache_size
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
        data = await self._request(
            "/place/text",
            {"keywords": keywords, "city": city, "citylimit": "true", "offset": limit},
        )
        return (data or {}).get("pois", [])

    async def search_around(
        self, lng: float, lat: float, keywords: str = "", radius_m: int = 1000, limit: int = 5
    ) -> List[Dict[str, Any]]:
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
            "sortrule": "weight" if kind in ("food", "hotel") else "distance",
        }
        if keywords:
            params["keywords"] = keywords
        data = await self._request("/place/around", params)
        pois = (data or {}).get("pois") or []
        items = [parse_nearby_poi(poi, kind) for poi in pois]
        return [item for item in items if item]

    async def get_weather(self, adcode: str = "420100", target_date: Optional[str] = None) -> Dict[str, Any]:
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
        raw = await self.get_route_raw(origin, destination, mode=mode)
        return parse_route_response(raw, mode)
