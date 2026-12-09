"""B模块地点核验适配器；复用A的客户端，不改动空间引擎。"""

import asyncio
import math
import re
from db.seed_helper import load_seed_pois
from app.agent_service.travelogue_extractor import compact, normalize_wuhan_place_name
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.transport_estimate import estimate_transport_cost

MAP_LOOKUP_TIMEOUT_SECONDS = 4.0
ROUTE_LOOKUP_TIMEOUT_SECONDS = 6.0


def base_name(name):
    return compact(re.sub(r"[（(].*?[）)]", "", name))


def _seed_match(name, seeds):
    key = compact(normalize_wuhan_place_name(name))
    exact = [poi for poi in seeds if key == compact(poi["name"])]
    matches = exact or [poi for poi in seeds if key == base_name(poi["name"])]
    return dict(matches[0]) if len(matches) == 1 else None


def _external_match(name, candidates):
    matches = []
    query = base_name(name)
    for poi in candidates:
        candidate = base_name(poi.get("name", ""))
        if not candidate or not (candidate == query or
                (candidate.startswith(query) and len(candidate) - len(query) <= 6) or
                (candidate.endswith(query) and len(candidate) - len(query) <= 3)):
            continue
        # 一条街不能因为店名的地址后缀命中就变成一家餐馆。
        if name.endswith(("街", "路")) and str(poi.get("typecode", "")).startswith(("05", "10")):
            continue
        if poi.get("cityname") and "武汉" not in poi["cityname"]:
            continue
        try:
            lng, lat = map(float, poi["location"].split(","))
            if not (math.isfinite(lng) and math.isfinite(lat) and 113.7 <= lng <= 115.1 and 29.9 <= lat <= 31.4):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        matches.append((2 if candidate == query else 1, poi, lng, lat))
    if not matches:
        return None
    matches.sort(key=lambda item: -item[0])
    best = matches[0]
    if any(score == best[0] and abs(best[2] - lng) + abs(best[3] - lat) > 0.005
           for score, _, lng, lat in matches[1:]):
        # 地图接口可能先返回同一馆的相邻重复点，再返回另一处同名地点。
        return None
    _, poi, lng, lat = best
    return {"name": poi["name"], "amap_poi_id": poi.get("id", ""), "lng": lng, "lat": lat,
            "address": poi.get("address", ""), "ticket_price": None, "avg_cost": None,
            "visit_duration_min": 90, "rating": 0, "tags": [], "source": "amap",
            "guide_text": "地点坐标已核验；门票、消费和开放情况待核实，停留时长为规划建议。"}


async def resolve_places(mentions):
    seeds = load_seed_pois()
    client = AmapClient()
    resolved, unresolved, transit = [], [], []
    seen = set()
    # 限制一次请求的外部核验总耗时，不逐地点叠加8秒。
    cache = {}
    unknown = list(dict.fromkeys(m.name for m in mentions if m.role == "visit" and not _seed_match(m.name, seeds)))

    async def lookup(name):
        if not client.api_key:
            return name, None
        try:
            poi = _external_match(name, await client.search_poi(name))
            cache[name] = poi
            return name, poi
        except (ValueError, TypeError, RuntimeError):
            return name, None

    async def fetch_unknown():
        return await asyncio.gather(*(lookup(name) for name in unknown[:20]))

    if unknown and client.api_key:
        try:
            for name, poi in await asyncio.wait_for(fetch_unknown(), timeout=MAP_LOOKUP_TIMEOUT_SECONDS):
                cache[name] = poi
        except TimeoutError:
            pass
    for mention in mentions:
        if mention.role == "transit":
            transit.append({"name": mention.raw_name, "dayIndex": mention.day_index, "role": "transit"})
            continue
        poi = _seed_match(mention.name, seeds)
        if poi:
            poi["source"] = "seed"
        else:
            found = cache.get(mention.name)
            poi = dict(found) if found else None
        if not poi:
            unresolved.append({"rawName": mention.raw_name, "name": mention.name,
                               "dayIndex": mention.day_index,
                               "reason": "未取得唯一、有效的武汉地点坐标，可补充分馆、区名或街道地址"})
            continue
        identifier = poi.get("amap_poi_id") or "local:" + poi["name"]
        key = (identifier, mention.day_index)
        if key in seen:
            continue
        seen.add(key)
        poi.update(poiId=identifier, sourceDay=mention.day_index, sourceOrder=mention.source_order,
                   sourceName=mention.raw_name, requestedStartTime=mention.start_time)
        if poi["source"] == "amap":
            poi["category"] = mention.category
        resolved.append(poi)
    return resolved, unresolved, transit


async def prepare_route_details(raw_days, intent, warnings):
    """复用 A 的限流/缓存/公交解析，保留部分成功路段，剩余由组装层估算。"""
    days = [[dict(node) for node in day] for day in raw_days]
    client = AmapClient()
    if not client.api_key:
        return days, None
    jobs = []
    origin_route = None
    if intent.origin and days and days[0]:
        jobs.append((None, intent.origin.model_dump(), days[0][0]))
    for day in days:
        jobs.extend((first, first, second) for first, second in zip(day, day[1:]))
    if not jobs:
        return days, None
    completed = 0

    async def lookup(target, first, second):
        nonlocal origin_route, completed
        try:
            same_location = abs(float(first["lng"]) - float(second["lng"])) < 1e-8 and abs(
                float(first["lat"]) - float(second["lat"])) < 1e-8
            if same_location:
                route = {"mode": intent.transport_mode, "source": "same_location", "distanceMeters": 0,
                         "durationMin": 0, "polyline": f"{first['lng']},{first['lat']};{second['lng']},{second['lat']}"}
            else:
                route = await client.get_route((float(first["lng"]), float(first["lat"])),
                                           (float(second["lng"]), float(second["lat"])),
                                           mode=intent.transport_mode)
            if not route or not route.get("polyline") or route.get("durationMin") is None:
                return
            route = {**route, **estimate_transport_cost(intent.transport_mode, route["distanceMeters"],
                     intent.people, provider_fare=(route.get("transit") or {}).get("cost"))}
            if target is None:
                origin_route = route
            else:
                target["_nextRoute"] = route
                target["_routeDestination"] = (second["lng"], second["lat"])
            completed += 1
        except (ValueError, TypeError, RuntimeError):
            return

    try:
        await asyncio.wait_for(asyncio.gather(*(lookup(*job) for job in jobs)), ROUTE_LOOKUP_TIMEOUT_SECONDS)
    except TimeoutError:
        pass
    if completed < len(jobs):
        warnings.append("部分高德路段未取得或查询超时，已保留成功结果，其余路段使用估算。")
    return days, origin_route
