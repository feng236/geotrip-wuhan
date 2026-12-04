"""高德 Web 服务 API 异步代理客户端（含令牌桶限流与二级 LRU 缓存，成员 A 负责）."""

import asyncio
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.config import get_settings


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
            return None
        cache_key = f"{path}:{sorted(params.items())}"
        cached = self._get_cache(cache_key)
        if cached is not None:
            return cached

        await self._limiter.acquire()
        query = {**params, "key": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{self.BASE_URL}{path}", params=query)
                data = resp.json()
            if data.get("status") == "1":
                self._set_cache(cache_key, data)
                return data
        except Exception:
            return None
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

    async def get_route(
        self, origin: Tuple[float, float], destination: Tuple[float, float], mode: str = "transit"
    ) -> Optional[Dict[str, Any]]:
        """调用高德路径规划 API 获取真实距离、耗时与折线（无 Key 或限流时返回 None 交由上层估算）."""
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
