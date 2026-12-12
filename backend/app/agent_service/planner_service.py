"""B模块编排：理解需求、核验实体、受约束排程、统一输出。"""

import asyncio
import json
import math
import re
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.seed_helper import load_seed_pois
from db.poi_review import poi_facts, with_route_access
from db.coord_transform import haversine_km
from app.agent_service.intent_service import TravelIntent, parse_intent, explicit_breakfast, explicit_intent, explicit_trip_constraints, china_today, validate_destination
from app.agent_service.llm_client import LlmClient, LlmUnavailableError, llm_failure_label, llm_failure_reason
from app.agent_service.travelogue_extractor import (
    PlaceMention, extract_place_mentions, extract_travelogue, normalize_wuhan_place_name,
    mention_from_keyword, unverified_activities, excluded_place_names)
from app.agent_service.travel_tools import (
    resolve_places, prepare_route_details, resolve_trip_endpoints, append_trip_destination, return_arrival_window)
from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.core.planning_context import FirstStop, PlanningContext
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.scheduler import plan_multi_day_trip
from app.spatial_engine.transport_estimate import estimate_transport_cost
from app.spatial_engine.metrics import build_optimization_metrics, split_naive_days
from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback
from app.spatial_engine.vector_map import DAY_COLORS, render_route_svg


class PlanNode(BaseModel):
    poiId: str
    startTime: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    visitDurationMin: int = Field(ge=15, le=480)
    guideText: str = Field(default="", max_length=1000)


class PlanDay(BaseModel):
    dayIndex: int = Field(ge=1, le=7)
    nodes: list[PlanNode]


class AiPlan(BaseModel):
    itineraryDraft: str = Field(default="", max_length=4000)
    days: list[PlanDay]


def _enrich(poi, *, for_date=None):
    item = with_route_access(poi, poi_facts(poi, today=for_date) if for_date else None)
    zone, bank = infer_wuhan_zone_fallback(float(item["lng"]), float(item["lat"]))
    item["zoneCode"] = item.get("zoneCode") or zone
    item["riverBank"] = item.get("riverBank") or bank
    return item


def _money(value):
    if value is None or value == "":
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError):
        return None


def _clock(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def _requested_start(node):
    value = node.get("requestedStartTime")
    if isinstance(value, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        return int(value[:2]) * 60 + int(value[3:])
    return None


def _leg_minutes(first, second, speed):
    if first.get("_routeDestination") == (second["lng"], second["lat"]):
        return int(first["_nextRoute"]["durationMin"])
    distance = haversine_km(float(first["lng"]), float(first["lat"]),
                            float(second["lng"]), float(second["lat"])) * 1.35
    return max(1, math.ceil(distance / speed * 60))


def _origin_leg(origin, destination, transport_mode, people, provider_route=None):
    if provider_route is not None:
        return dict(provider_route)
    speed = {"walking": 4.5, "transit": 24.0, "driving": 32.0}[transport_mode]
    distance = haversine_km(origin.lng, origin.lat, float(destination["lng"]), float(destination["lat"])) * 1350
    same_location = distance < 1
    return {"mode": transport_mode, "source": "same_location" if same_location else "estimate", "distanceMeters": round(distance),
            "durationMin": 0 if same_location else max(1, math.ceil(distance / 1000 / speed * 60)),
            "polyline": f"{origin.lng},{origin.lat};{destination['lng']},{destination['lat']}",
            **estimate_transport_cost(transport_mode, distance, people)}


def _schedule_day(nodes, speed, lunch_before=None, not_before=None, not_after=24 * 60):
    if not nodes:
        return [], [], []
    first = nodes[0]
    first_requested = _requested_start(first)
    cursor = 8 * 60 if first.get("category", first.get("nodeType")) == "BREAKFAST" else 9 * 60
    if first_requested is not None:
        cursor = min(cursor, first_requested)
    if not_before is not None:
        cursor = max(cursor, not_before)
    timed, omitted, meal_breaks = [], [], []
    previous = None
    for index, node in enumerate(nodes):
        if index == lunch_before:
            lunch = max(cursor, 11 * 60 + 45)
            meal_breaks.append({"mealSlot": "LUNCH", "startTime": _clock(lunch),
                                "durationMin": 35, "label": "午餐自理（预留时间）"})
            cursor = lunch + 35
        leg = _leg_minutes(previous, node, speed) if previous else 0
        requested = _requested_start(node)
        earliest = cursor + leg
        start = max(earliest, requested) if requested is not None else earliest
        kind = node.get("category", node.get("nodeType"))
        duration = 0 if kind in {"ORIGIN", "TRANSIT", "DESTINATION"} else int(node.get("visitDurationMin") or node.get("visit_duration_min") or 90)
        final = nodes[-1] if nodes[-1].get("category") == "DESTINATION" else None
        return_min = _leg_minutes(node, final, speed) if final is not None and node is not final else 0
        if start + duration + return_min > not_after:
            omitted.append(node)
            continue
        timed.append((index, node, start, duration, requested is not None and requested < earliest))
        cursor, previous = start + duration, node
    if lunch_before == len(nodes):
        lunch = max(cursor, 11 * 60 + 45)
        meal_breaks.append({"mealSlot": "LUNCH", "startTime": _clock(lunch),
                            "durationMin": 35, "label": "午餐自理（预留时间）"})
    return timed, omitted, meal_breaks


def _meal_slot(node, start):
    kind = node.get("category", node.get("nodeType"))
    if kind == "BREAKFAST":
        return "BREAKFAST"
    if kind == "FOOD":
        if start < 10 * 60 + 30:
            return "BREAKFAST"
        if 11 * 60 + 15 <= start < 14 * 60:
            return "LUNCH"
        if 17 * 60 <= start < 21 * 60:
            return "DINNER"
    return "NONE"


def _lunch_position(timed, n_nodes):
    if not timed or timed[0][2] > 11 * 60 + 45 or timed[-1][2] + timed[-1][3] < 12 * 60 + 30:
        return None
    if any(_meal_slot(node, start) == "LUNCH" for _, node, start, _, _ in timed):
        return None
    candidates = []
    for index, node, start, duration, _ in timed:
        end = start + duration
        if 11 * 60 + 15 <= end <= 13 * 60 + 30:
            candidates.append((max(end, 11 * 60 + 45), index + 1))
    if candidates:
        return min(candidates, key=lambda item: abs(item[0] - 12 * 60))[1]
    # 若一场长活动直接跨过午餐窗口，把午餐放在该活动之前。
    return next((index for index, _, start, duration, _ in timed
                 if start + duration >= 12 * 60 + 30), n_nodes)


def _assemble_formatted_days(raw_days, transport_mode="transit", people=1, warnings=None, reserve_lunch=False,
                             origin=None, origin_route=None, reserve_breakfast=False, day_constraints=None,
                             destination=None):
    warnings = warnings if warnings is not None else []
    days, summary = [], []
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    unknown, unscheduled = [], []
    default_mode = transport_mode
    settings = {c["dayIndex"]: c for c in day_constraints or []}
    charged_hotels = set()
    for day_index, nodes in enumerate(raw_days, 1):
        constraint = settings.get(day_index, {})
        transport_mode = constraint.get("transportMode") or default_mode
        speed = {"walking": 4.5, "transit": 24.0, "driving": 32.0}[transport_mode]
        def as_minutes(value):
            return int(value[:2]) * 60 + int(value[3:])
        not_after = as_minutes(constraint["availableUntil"]) if constraint.get("availableUntil") else 24 * 60
        if destination and day_index == len(raw_days) and destination.arriveBy:
            not_after = min(not_after, as_minutes(destination.arriveBy))
        if nodes and nodes[-1].get("category") == "DESTINATION" and nodes[-1].get("arrivalLimit"):
            not_after = min(not_after, as_minutes(nodes[-1]["arrivalLimit"]))
        breakfast_break = reserve_breakfast and bool(nodes) and not any(
            n.get("category", n.get("nodeType")) == "BREAKFAST" for n in nodes) and (
                not constraint.get("availableFrom") or constraint["availableFrom"] < "10:30")
        initial_route = None
        not_before = as_minutes(constraint["availableFrom"]) if constraint.get("availableFrom") else None
        if origin and day_index == 1 and nodes:
            initial_route = _origin_leg(origin, nodes[0], transport_mode, people, origin_route)
            not_before = max(not_before or 0, as_minutes(origin.departureTime)) + initial_route["durationMin"]
            if breakfast_break:
                not_before += 40
        elif breakfast_break:
            not_before = max(not_before or 0, 8 * 60 + 40)
        timed, omitted, meal_breaks = _schedule_day(nodes, speed, not_before=not_before, not_after=not_after)
        if initial_route and timed and timed[0][1] is not nodes[0]:
            # 首站因容量被跳过时，不能沿用指向被跳过地点的高德路线。
            nodes = [entry[1] for entry in timed]
            initial_route = _origin_leg(origin, nodes[0], transport_mode, people)
            not_before = int(origin.departureTime[:2]) * 60 + int(origin.departureTime[3:]) + initial_route["durationMin"]
            if breakfast_break:
                not_before += 40
            timed, extra_omitted, meal_breaks = _schedule_day(nodes, speed, not_before=not_before, not_after=not_after)
            omitted += extra_omitted
        lunch_before = _lunch_position(timed, len(nodes)) if reserve_lunch else None
        if lunch_before is not None:
            timed, lunch_omitted, meal_breaks = _schedule_day(nodes, speed, lunch_before, not_before=not_before, not_after=not_after)
            omitted = list({id(n): n for n in omitted + lunch_omitted}.values())
        if breakfast_break and timed:
            breakfast_start = (int(origin.departureTime[:2]) * 60 + int(origin.departureTime[3:])
                               if origin and day_index == 1 else min(8 * 60, timed[0][2] - 40))
            meal_breaks.insert(0, {"mealSlot": "BREAKFAST", "startTime": _clock(max(0, breakfast_start)),
                                  "durationMin": 40, "label": "早餐自理（未指定店铺，预留时间）"})
        for node in omitted:
            unscheduled.append({"name": node["name"], "dayIndex": day_index, "reason": "超出当天时间容量"})
            warnings.append(f"第{day_index}天行程过满，{node['name']}未排入；请减少地点或增加天数。")
        output = []
        time_issues = []
        if initial_route and timed:
            breakdown["transport"] += initial_route["estimatedCost"]
        for index, (_, node, current, duration, delayed) in enumerate(timed):
            lng, lat = float(node["lng"]), float(node["lat"])
            ticket = _money(node.get("ticket_price", node.get("ticketPrice")))
            cost = _money(node.get("avg_cost", node.get("estimatedCost", ticket)))
            facts = node.get("poiFacts")
            if facts:
                state = facts["ticket"]["status"]
                if state in {"verified", "free", "reference"}:
                    # When the seed's average duplicates a stale ticket, use the reviewed ticket
                    # for both. A distinct consumption estimate remains separate.
                    if cost == ticket:
                        cost = facts["ticket"]["amount"]
                    ticket = facts["ticket"]["amount"]
                elif state in {"unknown", "not_applicable"}:
                    ticket = None
            kind = node.get("category", node.get("nodeType", "SCENIC"))
            kind = "FOOD" if kind == "BREAKFAST" else kind
            desired = node.get("requestedStartTime")
            if delayed:
                time_issues.append({"node": node["name"], "reason": "与前序游览、通勤或餐时冲突",
                                    "requestedStartTime": desired, "scheduledStartTime": _clock(current)})
                warnings.append(f"第{day_index}天{node['name']}原定{desired}与前序安排冲突，已顺延；原定时间保留供确认。")
            if _meal_slot(node, current) == "BREAKFAST" and current >= 10 * 60 + 30:
                time_issues.append({"node": node["name"], "reason": "早餐安排晚于过早时段，请调整出发时间或地点"})
                warnings.append(f"第{day_index}天{node['name']}早餐过晚，请调整出发时间或地点。")
            category = "food" if kind == "FOOD" else "hotel" if kind == "HOTEL" else "scenic"
            known = max(ticket or 0, cost or 0)
            if (ticket is None and (not facts or facts["ticket"]["status"] != "not_applicable")) or cost is None:
                unknown.append(node["name"])
            if kind == "HOTEL":
                # 种子房费按每间每晚计；相同酒店在行程中重复出现不重复计费。
                identifier = node.get("poiId", node["name"])
                if identifier not in charged_hotels:
                    breakdown[category] += known * math.ceil(people / 2) * max(len(raw_days) - 1, 0)
                    charged_hotels.add(identifier)
            else:
                breakdown[category] += known * people
            next_route = None
            if index + 1 < len(timed):
                nxt = timed[index + 1][1]
                distance = haversine_km(lng, lat, float(nxt["lng"]), float(nxt["lat"])) * 1.35
                minutes = max(1, math.ceil(distance / speed * 60))
                route_cost = estimate_transport_cost(transport_mode, distance * 1000, people)
                breakdown["transport"] += route_cost["estimatedCost"]
                next_route = {"mode": transport_mode, "distanceMeters": round(distance * 1000),
                              "durationMin": minutes, "source": "estimate", **route_cost,
                              "polyline": f"{lng:.6f},{lat:.6f};{float(nxt['lng']):.6f},{float(nxt['lat']):.6f}"}
                if node.get("_routeDestination") == (nxt["lng"], nxt["lat"]):
                    # 替换同一路段的估算费用；A 的公交线路与票价证据原样保留。
                    breakdown["transport"] -= route_cost["estimatedCost"]
                    next_route = dict(node["_nextRoute"])
                    breakdown["transport"] += next_route["estimatedCost"]
            guide = node.get("guideText") or node.get("guide_text") or "停留时长为规划建议，请核实开放情况。"
            if node["name"] in unknown:
                guide += " 门票或消费待核实，未按免费处理。"
            output.append({"sortOrder": len(output) + 1, "poiId": node.get("poiId") or node.get("amap_poi_id", ""),
                           "nodeType": kind, "mealSlot": _meal_slot(node, current), "name": node["name"],
                           "zoneCode": node.get("zoneCode", ""), "address": node.get("address", ""),
                           "location": {"lng": lng, "lat": lat}, "startTime": _clock(current),
                           "visitDurationMin": duration, "ticketPrice": ticket, "estimatedCost": cost,
                           "guideText": guide, "navUri": build_amap_marker_uri(lng, lat, node["name"]),
                           "bookingLinks": build_ota_booking_links(node["name"], kind), "nextRoute": next_route,
                           "source": node.get("source", "seed"), "sourceName": node.get("sourceName", node["name"]),
                           "poiFacts": facts,
                           "sourceDay": node.get("sourceDay"), "sourceOrder": node.get("sourceOrder"),
                           "requestedStartTime": desired, "costKnown": ticket is not None and cost is not None})
        zones = sorted({n["zoneCode"] for n in output if n["zoneCode"]})
        visit_minutes = sum(node["visitDurationMin"] for node in output)
        travel_minutes = sum((node["nextRoute"] or {}).get("durationMin", 0) for node in output)
        travel_minutes += (initial_route or {}).get("durationMin", 0) if output else 0
        meal_minutes = sum(meal["durationMin"] for meal in meal_breaks)
        for node in omitted:
            time_issues.append({"node": node["name"], "reason": "停留加通勤超出当日时间容量"})
        days.append({"dayIndex": day_index, "dayColor": DAY_COLORS[(day_index-1) % len(DAY_COLORS)],
                     "transportMode": transport_mode, "availableFrom": constraint.get("availableFrom"),
                     "availableUntil": constraint.get("availableUntil"),
                     "zoneSummary": "/".join(zones) or "武汉", "nodes": output, "mealBreaks": meal_breaks,
                     "originRoute": initial_route if output else None,
                     "scheduleSummary": {"visitMin": visit_minutes, "transportMin": travel_minutes,
                                         "mealBreakMin": meal_minutes, "issues": time_issues}})
        suffix = "".join(f"；{meal['startTime']} {meal['label']} {meal['durationMin']} 分钟" for meal in meal_breaks)
        summary.append(f"【Day {day_index}】" + (" → ".join(n["name"] for n in output) or "暂无已确认地点") + suffix)
    if any((n["nextRoute"] or {}).get("source") in {"estimate", "fallback"} for day in days for n in day["nodes"]) or any(
            (day.get("originRoute") or {}).get("source") == "estimate" for day in days):
        warnings.append("部分路线距离、耗时和交通费为估算；可使用高德重算取得实际道路路线。")
    if unknown:
        warnings.append("以下地点费用待核实：" + "、".join(dict.fromkeys(unknown)))
    if any(n["source"] == "seed" for day in days for n in day["nodes"]):
        warnings.append("种子价格和攻略为参考数据，当前开放时间、预约及票价仍需核实。")
    return {"days": days, "summaryText": "\n".join(summary), "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
            "estimatedTotalCost": round(sum(breakdown.values()), 2), "unknownCostPlaces": list(dict.fromkeys(unknown)),
            "unscheduledPlaces": unscheduled}


def _metrics(raw_days, algorithm):
    return build_optimization_metrics(raw_days, raw_days, algorithm_name=algorithm)


def _spatial(pois, intent, weights, warnings):
    # 算法内部用0作为未知费用的评分占位；对外仍保留None和不完整费用标志。
    prepared = [dict(p, ticketPrice=_money(p.get("ticket_price")) or 0,
                     estimatedCost=_money(p.get("avg_cost")) or 0) for p in pois]
    time_options = ({"max_daily_visit_min": intent.max_daily_visit_min}
                    if intent.max_daily_visit_min is not None else {})
    relaxed_recommendations = "轻松" in intent.preferences and any(p.get("optionalCandidate") for p in pois)
    if relaxed_recommendations and intent.max_daily_visit_min is None:
        time_options["max_daily_visit_min"] = 240
    if intent.day_constraints or intent.origin or intent.destination:
        time_options.update(day_constraints=[c.model_dump(exclude_none=True) for c in intent.day_constraints],
                            origin=intent.origin.model_dump() if intent.origin else None,
                            destination=intent.destination.model_dump() if intent.destination else None)
    result = plan_multi_day_trip(prepared, days=intent.days,
                                 weights=weights, preferences=intent.preferences, max_budget=intent.total_budget,
                                 transport_mode=intent.transport_mode, people=intent.people,
                                 include_hotel_in_budget=intent.budget_includes_hotel and any(
                                     p.get("category", p.get("nodeType")) == "HOTEL" for p in prepared
                                 ), mount_meals=any(p.get("category", p.get("nodeType")) in {"FOOD", "BREAKFAST"}
                                                   for p in prepared), **time_options)
    # A新版会额外挂载吃住。B只接受本次已经确认的候选，避免“只去X”被扩成推荐游。
    allowed = {p["name"]: p for p in pois}
    days = [[_enrich({**allowed[p["name"]], **p}) for p in day if p["name"] in allowed]
            for day in result["days"]]
    while len(days) < intent.days:
        days.append([])
    scheduled = {p["name"] for day in days for p in day}
    changed = False
    for poi in pois:
        if poi["name"] in scheduled:
            continue
        kind = poi.get("category", poi.get("nodeType", "SCENIC"))
        if poi.get("optionalCandidate"):
            continue
        # A可能按景点数缩短行程，从而不再挂住宿；B仍保留请求天数及已确认的吃住。
        if kind in {"FOOD", "BREAKFAST", "HOTEL"} or poi.get("requiredVisit"):
            if kind != "HOTEL" or intent.days > 1:
                target = min((day for day in days if day), default=days[0], key=lambda day:
                    min(haversine_km(float(poi["lng"]), float(poi["lat"]), float(n["lng"]), float(n["lat"]))
                        for n in day))
                position = 0 if kind == "BREAKFAST" else len(target) if kind == "HOTEL" else (len(target) + 1) // 2
                target.insert(position, _enrich(poi))
                scheduled.add(poi["name"])
                changed = True
                if poi.get("requiredVisit"):
                    warnings.append(f"按要求保留必去地点「{poi['name']}」，费用或时间可能超过当前设置。")
        else:
            warnings.append(f"{poi['name']}未被空间算法排入，可能受预算或时长约束；请确认。")
    for day in days:
        before = [p["name"] for p in day]
        day.sort(key=lambda p: 0 if p.get("category", p.get("nodeType")) == "BREAKFAST" else 1)
        timed_indices = [i for i, p in enumerate(day) if _requested_start(p) is not None]
        timed = sorted((day[i] for i in timed_indices), key=_requested_start)
        for i, poi in zip(timed_indices, timed):
            day[i] = poi
        changed |= before != [p["name"] for p in day]
        if relaxed_recommendations:
            scenic = [p for p in day if p.get("category", p.get("nodeType", "SCENIC")) == "SCENIC"]
            optional_scenic = sorted((p for p in scenic if p.get("optionalCandidate")),
                                     key=lambda p: p.get("compositeScore", 0), reverse=True)
            named_count = len(scenic) - len(optional_scenic)
            for extra in optional_scenic[max(0, 2 - named_count):]:
                day.remove(extra)
                changed = True
        if intent.max_daily_visit_min is not None:
            while sum(int(p.get("visitDurationMin") or p.get("visit_duration_min") or 90) for p in day) > intent.max_daily_visit_min:
                optional = [p for p in day if p.get("optionalCandidate")]
                if not optional:
                    break
                removed = min(optional, key=lambda p: p.get("compositeScore", 0))
                day.remove(removed)
                warnings.append(f"{removed['name']}因每日游览时长上限未排入推荐行程。")
                changed = True
    metrics = result["optimizationMetrics"]
    if changed:
        selected = {p["name"] for day in days for p in day}
        metrics = build_optimization_metrics(split_naive_days([_enrich(p) for p in pois if p["name"] in selected],
                                                              intent.days), days,
                                             algorithm_name=metrics.get("algorithm", "A-Spatial") + " + MealConstraints")
    return days, metrics


def _validate_ai_plan(data, pois, intent, visit_order=()):
    plan = AiPlan.model_validate(data)
    if sorted(d.dayIndex for d in plan.days) != list(range(1, intent.days + 1)):
        raise ValueError("必须返回全部且不重复的天次")
    identifiers = [node.poiId for day in plan.days for node in day.nodes]
    known = {p["poiId"]: p for p in pois}
    mandatory = {p["poiId"] for p in pois if not p.get("optionalCandidate")}
    if (len(identifiers) != len(set(identifiers)) or not set(identifiers).issubset(known)
            or not mandatory.issubset(identifiers) or (known and not identifiers)):
        raise ValueError("候选ID不得新增、重复或遗漏")
    ordered_ids = [node.poiId for day in sorted(plan.days, key=lambda day: day.dayIndex) for node in day.nodes]
    positions = {known[key].get("sourceOrder"): i for i, key in enumerate(ordered_ids)
                 if not known[key].get("optionalCandidate")}
    if any(first in positions and second in positions and positions[first] > positions[second]
           for first, second in visit_order):
        raise ValueError("模型安排反转了用户指定的游览顺序")
    for day in plan.days:
        setting = next((c for c in intent.day_constraints if c.dayIndex == day.dayIndex), None)
        earliest = setting.availableFrom if setting else None
        latest = setting.availableUntil if setting else None
        if "轻松" in intent.preferences:
            scenic = [known[node.poiId] for node in day.nodes if known[node.poiId].get("category") == "SCENIC"]
            optional_count = sum(bool(poi.get("optionalCandidate")) for poi in scenic)
            if optional_count > max(0, 2 - (len(scenic) - optional_count)):
                raise ValueError("慢游每天最多补足两处景点，保留用户明确点名的地点")
        if day.dayIndex == 1 and intent.origin:
            earliest = max(earliest or "00:00", intent.origin.departureTime)
        if day.dayIndex == intent.days and intent.destination:
            _, return_limit = return_arrival_window(intent)
            if return_limit:
                latest = min(latest or "23:59", return_limit)
        if (intent.max_daily_visit_min is not None
                and sum(n.visitDurationMin for n in day.nodes) > intent.max_daily_visit_min):
            raise ValueError("模型安排超过用户明确指定的每日游览时长")
        end, previous = 0, None
        for node in day.nodes:
            start = int(node.startTime[:2]) * 60 + int(node.startTime[3:])
            if earliest and node.startTime < earliest:
                raise ValueError("模型安排早于当天到达或可用时间")
            if known[node.poiId].get("category") == "BREAKFAST" and (start >= 10 * 60 + 30 or end):
                raise ValueError("早餐须安排在过早时段且先于当天游览")
            if start < end or start + node.visitDurationMin > 24 * 60:
                raise ValueError("时间重叠或超过当日")
            speed = {"walking": 4.5, "transit": 24.0, "driving": 32.0}[intent.mode_for_day(day.dayIndex)]
            if previous and start < end + _leg_minutes(known[previous.poiId], known[node.poiId], speed):
                raise ValueError("模型未预留地点之间的交通时间")
            end = start + node.visitDurationMin
            if latest and end > int(latest[:2]) * 60 + int(latest[3:]):
                raise ValueError("模型安排超过当天结束时刻")
            previous = node
        if previous and latest and day.dayIndex == intent.days and intent.destination:
            end += _leg_minutes(known[previous.poiId], intent.destination.model_dump(), speed)
            if end > int(latest[:2]) * 60 + int(latest[3:]):
                raise ValueError("模型安排未给返程终点留足交通时间")
    return plan


def _response(raw_days, intent, mode, metrics, warnings, *, origin_route=None, **extra):
    start_date = intent.start_date or china_today()
    # 分天后再核验票价与预约资料；跨有效期的行程不能共用最后一天的事实。
    raw_days = [[dict(node, poiFacts=poi_facts(node, today=start_date + timedelta(days=index)))
                 for node in day] for index, day in enumerate(raw_days)]
    assembled = _assemble_formatted_days(raw_days, intent.transport_mode, intent.people, warnings,
                                         reserve_lunch=True, origin=intent.origin, origin_route=origin_route,
                                         reserve_breakfast=intent.needs_breakfast,
                                         day_constraints=[c.model_dump(exclude_none=True) for c in intent.day_constraints],
                                         destination=intent.destination)
    for day in assembled["days"]:
        day["date"] = (start_date + timedelta(days=day["dayIndex"] - 1)).isoformat()
        if intent.max_daily_visit_min is not None and day["scheduleSummary"]["visitMin"] > intent.max_daily_visit_min:
            issue = {"reason": "已确认地点的游览时长超过用户每日上限，请减少地点或增加天数"}
            day["scheduleSummary"]["issues"].append(issue)
            warnings.append(f"第{day['dayIndex']}天已确认地点超过每日游览上限，需调整；未擅自删除指定地点。")
    if assembled["unscheduledPlaces"]:
        metrics = {}
    hotel_outside = 0.0
    if not intent.budget_includes_hotel:
        hotel_outside = assembled["breakdown"]["hotel"]
        assembled["breakdown"]["hotel"] = 0.0
        assembled["estimatedTotalCost"] = round(assembled["estimatedTotalCost"] - hotel_outside, 2)
    over_budget = round(max(0, assembled["estimatedTotalCost"] - intent.total_budget), 2)
    if over_budget:
        warnings.append(f"已知费用超预算 {over_budget:g} 元，可减少收费景点、缩短打车路段或提高总预算。")
    warnings = list(dict.fromkeys(warnings))
    if any(meal["mealSlot"] == "BREAKFAST" and "自理" in meal["label"]
           for day in assembled["days"] for meal in day["mealBreaks"]):
        warnings.append("已预留早餐时间但未指定店铺，早餐消费未计入已知费用。")
    note = f"人数{intent.people}；总预算{intent.total_budget:g}元"
    if intent.budget_basis == "per_person":
        note += f"（人均{intent.budget_amount:g}元）"
    note += "；费用仅为已知项目与交通估算，不含未核实项目。"
    title = f"{'游记整理 · 武汉' if mode == 'xiaohongshu' else '智迹·武汉'} {intent.days} 日行程"
    first_day = assembled["days"][0] if assembled["days"] else {}
    first_nodes = first_day.get("nodes", [])
    context = PlanningContext(startDate=intent.start_date or china_today(), origin=intent.origin,
        transportMode=intent.mode_for_day(1), people=intent.people,
        destination=intent.destination, dayConstraints=[{
            "dayIndex": d["dayIndex"], "transportMode": d["transportMode"],
            "availableFrom": d.get("availableFrom"), "availableUntil": d.get("availableUntil")}
            for d in assembled["days"]],
        firstStop=FirstStop.from_node(first_nodes[0]) if first_nodes else None,
        originRoute=first_day.get("originRoute"))
    metrics = {**metrics, "_startDate": context.startDate.isoformat(),
               "_planningContext": context.model_dump(mode="json")}
    return {"title": title, "planMode": mode, "summaryText": assembled["summaryText"] + "\n" + note +
            ("\n提示：" + "；".join(warnings) if warnings else ""),
            "startDate": context.startDate.isoformat(), "transportMode": intent.transport_mode,
            "days": assembled["days"], "optimizationMetrics": metrics,
            "budgetSummary": {"totalBudget": intent.total_budget, "people": intent.people,
                "budgetBasis": intent.budget_basis, "budgetProvided": intent.budget_provided,
                "perPersonBudget": intent.budget_amount if intent.budget_basis == "per_person" else None,
                "estimatedTotalCost": assembled["estimatedTotalCost"],
                "isOverBudget": over_budget > 0, "overBudgetAmount": over_budget,
                "breakdown": assembled["breakdown"], "hotelCostOutsideBudget": hotel_outside,
                "budgetIncludesHotel": intent.budget_includes_hotel,
                "isCostComplete": not assembled["unknownCostPlaces"] and not any(d["mealBreaks"] for d in assembled["days"]),
                "unknownCostPlaces": assembled["unknownCostPlaces"]},
            "vectorMapSvg": render_route_svg(assembled["days"], title=title),
            "warnings": warnings, "parsedIntent": intent.model_dump(mode="json"),
            "unscheduledPlaces": assembled["unscheduledPlaces"], **extra}


def _nearby_candidates(resolved, intent, prompt, warnings, *, automatic=False):
    """保留指定游览点，以已定位的中心补充可选景点，排程仍由现有引擎选择。"""
    visits = [p for p in resolved if p.get("planningRole") != "area"]
    if not intent.recommend_nearby:
        return visits
    anchors = [p for p in resolved if p.get("category") == "SCENIC" or p.get("planningRole") == "area"]
    center_names = {normalize_wuhan_place_name(n) for n in intent.nearby_anchor_names}
    specified = [p for p in anchors if p["name"] in center_names]
    if specified:
        anchors = specified
    if not anchors and intent.origin:
        anchors = [intent.origin.model_dump()]
    selected = {p["poiId"]: dict(p, requiredVisit=True) if p.get("category") == "SCENIC" else p for p in visits}
    excluded = excluded_place_names(prompt)
    selected_names = {p["name"] for p in visits}
    seeds = [p for p in load_seed_pois() if p["category"] == "SCENIC"
             and p["name"] not in excluded and p["name"] not in selected_names]
    if anchors:
        radius = intent.nearby_radius_km or (3 if intent.transport_mode == "walking" else 5)
        ranked = sorted((min(haversine_km(p["lng"], p["lat"], a["lng"], a["lat"]) for a in anchors), p["name"], p)
                        for p in seeds)
        seeds = [p for km, _, p in ranked if km <= radius]
        warnings.append(f"周边推荐以「{'、'.join(dict.fromkeys(a['name'] for a in anchors))}」为中心，"
                        f"按{'指定' if intent.nearby_radius_km else '默认'}直线{radius:g}公里筛选候选景点，"
                        "再按天数、预算和偏好排程；直线范围不代表实际交通距离。")
        missing = intent.days - len(seeds) - sum(p.get("category") == "SCENIC" for p in visits)
        if automatic and not intent.nearby_radius_km and intent.transport_mode != "walking" and missing > 0:
            extended = [(km, p) for km, _, p in ranked if radius < km <= 35][:missing]
            if extended:
                seeds.extend(p for _, p in extended)
                warnings.append(f"默认范围内的景点不足，另补入 {len(extended)} 个候选，最远约 {extended[-1][0]:.1f} 公里（直线）。"
                                "这些地点可分天游览，出发前请确认接驳和返程时间。")
    else:
        warnings.append("未指定周边中心，本次按武汉市内推荐；补充中心地点后可缩小游玩范围。")
    for poi in seeds:
        identifier = poi.get("amap_poi_id") or "local:" + poi["name"]
        if identifier not in selected and poi["name"] not in excluded:
            selected[identifier] = dict(poi, poiId=identifier, source="seed", optionalCandidate=True,
                                        sourceDay=None, sourceOrder=len(selected) + 1)
    return list(selected.values())


def _rebalance_weather_days(raw_days, intent, forecasts, fixed_orders, warnings):
    if not forecasts or not raw_days:
        return False
    first_date = intent.start_date or china_today()
    by_date = {cast["date"]: cast.get("dayWeather") for cast in forecasts}
    fixed_days = {item.dayIndex for item in intent.day_constraints
                  if item.transportMode or item.availableFrom or item.availableUntil}
    if intent.origin:
        fixed_days.add(1)
    if intent.destination:
        fixed_days.add(len(raw_days))

    def exposure(day):
        scenic = [node for node in day if node.get("category") == "SCENIC"]
        return (sum(node.get("is_indoor") is False for node in scenic),
                -sum(node.get("is_indoor") is True for node in scenic))

    movable = {}
    for index, day in enumerate(raw_days):
        date = (first_date + timedelta(days=index)).isoformat()
        forecast = by_date.get(date)
        if (not day or not forecast or index + 1 in fixed_days
                or any(p.get("sourceDay") or p.get("sourceOrder") in fixed_orders for p in day)):
            continue
        movable[index] = forecast
    dry = [index for index, weather in movable.items() if "雨" not in weather]
    changed = False
    for rainy in (index for index, weather in movable.items() if "雨" in weather):
        if not dry:
            break
        best = min(dry, key=lambda index: exposure(raw_days[index]))
        if exposure(raw_days[best]) >= exposure(raw_days[rainy]):
            continue
        raw_days[rainy], raw_days[best] = raw_days[best], raw_days[rainy]
        dry.remove(best)
        warnings.append(f"根据高德预报，将第{rainy + 1}天和第{best + 1}天的可调整行程互换，优先在雨天游览室内景点。")
        changed = True
    return changed


async def generate_guide_by_prompt(prompt: str, plan_mode="spatial_algo", transport_mode="transit",
                                   weights=None, *, total_budget=None,
                                   transport_override=None, start_date=None, origin=None, people=None,
                                   destination=None, day_constraints=None) -> Dict[str, Any]:
    llm = LlmClient()
    intent, warnings, intent_failure = await parse_intent(prompt, llm, transport_mode,
                                         total_budget=total_budget, transport_override=transport_override,
                                         start_date=start_date, origin=origin, people=people,
                                         destination=destination, day_constraints=day_constraints)
    await resolve_trip_endpoints(intent)
    mentions = extract_place_mentions(prompt, distinguish_areas=True)
    # 模型给出的关键词必须在原文出现，不能成为虚构POI的入口。
    for keyword in intent.keywords + intent.nearby_anchor_names:
        if keyword in prompt and not any(m.name == normalize_wuhan_place_name(keyword) for m in mentions):
            mention = mention_from_keyword(prompt, keyword, distinguish_areas=True)
            if mention:
                mention.source_order = len(mentions) + 1
                mentions.append(mention)
    # 端点可以是车站、酒店或其他地点，不能占用游览候选池。
    endpoint_names = {normalize_wuhan_place_name(n) for n in (intent.origin_name, intent.destination_name) if n}
    for mention in mentions:
        if mention.name in endpoint_names:
            mention.role = "transit"
    visits = {m.name for m in mentions if m.role == "visit"}
    named_visits = sorted((m for m in mentions if m.role == "visit"), key=lambda mention: mention.start)
    # The parser deduplicates a POI. A later “先去 A 再去 B” still imposes an order
    # when the same POIs were first mentioned as an unordered list.
    occurrences = sorted((match.start(), match.end(), mention.source_order)
                         for mention in named_visits if mention.raw_name
                         for match in re.finditer(re.escape(mention.raw_name), prompt))
    visit_order = list(dict.fromkeys(
        (first[2], second[2]) for first, second in zip(occurrences, occurrences[1:])
        if first[2] != second[2] and re.search(r"再去|然后|接着|随后|之后(?:再|去|逛|参观)",
                                              prompt[first[1]:second[0]])
    ))
    mentions = [m for m in mentions if m.role != "area" or m.name not in visits]
    generic = not visits
    if generic and not intent.recommend_nearby:
        # 一句话泛化规划允许推荐；攻略复制和明确但无法核验的地点绝不走此分支。
        seeds = [p for p in load_seed_pois() if p["category"] == "SCENIC"]
        offset = len(mentions)
        mentions.extend(PlaceMention(raw_name=p["name"], name=p["name"], source_order=offset+i+1) for i, p in enumerate(seeds))
        warnings.append("未指定具体地点，已从本地种子数据推荐候选地点。")
    if intent.needs_hotel:
        warnings.append("酒店不自动加入行程或预估房费，请在确定行程后使用景点周边酒店检索自行选择。")
    recommended_names = set()
    recommends_meals = re.search(r"推荐[^，,。；;]{0,20}(?:餐饮|餐馆|餐厅|小吃|美食|早餐|过早)", prompt)
    declines_meals = re.search(r"不(?:用|要|需要)?推荐[^，,。；;]{0,20}(?:餐饮|餐馆|餐厅|小吃|美食|早餐|过早)", prompt)
    if (intent.recommend_food or recommends_meals) and not declines_meals:
        breakfast_recommendation = re.search(r"推荐[^，,。；;]{0,20}(?:早餐|过早)", prompt)
        categories = {"BREAKFAST"} if breakfast_recommendation else {"FOOD"}
        if intent.breakfast_self_service or explicit_breakfast(prompt).get("needs_breakfast") is False:
            categories.discard("BREAKFAST")
        for seed in load_seed_pois():
            if seed["category"] in categories and not any(m.name == seed["name"] for m in mentions):
                recommended_names.add(seed["name"])
                mentions.append(PlaceMention(raw_name=seed["name"], name=seed["name"], source_order=len(mentions)+1))
    pois, unresolved, transit = await resolve_places(mentions)
    named_scenics = sum(p.get("category") == "SCENIC" and p.get("planningRole") != "area" for p in pois)
    automatic_nearby = (1 <= named_scenics < intent.days and not unresolved
                        and "recommend_nearby" not in intent.model_fields_set)
    if automatic_nearby:
        # 多日旅行中点名的景点是行程锚点。仅在没有要求限制范围时补充候选。
        intent = intent.model_copy(update={"recommend_nearby": True})
    pois = _nearby_candidates(pois, intent, prompt, warnings, automatic=automatic_nearby)
    # 候选阶段先提供出发日资料，最终输出按实际分配的日期重新核验。
    pois = list({p["poiId"]: _enrich(p, for_date=intent.start_date) for p in pois}.values())
    required_orders = {m.source_order for m in mentions if m.role == "visit" and
        re.search(r"(?:必须|务必|一定要|必去)\s*(?:去|到|逛|参观|游览|打卡|前往)?\s*$",
                  prompt[max(0, m.start - 12):m.start])}
    pois = [dict(p, optionalCandidate=True) if p.get("optionalCandidate") or generic or p["name"] in recommended_names else
            dict(p, requiredVisit=True) if p.get("sourceOrder") in required_orders else p for p in pois]
    if unresolved:
        warnings.append("部分地点未核验，已列入unresolvedPlaces，不用其他景点替代。")
    effective_mode = "spatial_algo"
    plan_fallback_reason = None
    model_plan = None
    forecasts = []
    if not pois:
        raw_days, metrics = [[] for _ in range(intent.days)], {}
        warnings.append("没有可确认的地点，请补充完整地名或检查高德配置。")
    elif plan_mode == "ai_direct" and intent_failure in {None, "LLM_INVALID_RESPONSE"}:
        weather_client = AmapClient()
        if weather_client.api_key:
            first_date = intent.start_date or china_today()
            trip_dates = {(first_date + timedelta(days=index)).isoformat() for index in range(intent.days)}
            try:
                weather = await asyncio.wait_for(weather_client.get_weather(), timeout=3)
            except (TimeoutError, OSError):
                weather = {}
            if weather.get("source") == "amap":
                forecasts = [cast for cast in weather.get("casts", []) if cast.get("date") in trip_dates]
        try:
            system = (Path(__file__).parent / "prompts" / "system_agent.txt").read_text("utf-8")
            data = await llm.complete_json(system, json.dumps({"userRequest": prompt, "intent": intent.model_dump(mode="json"),
                "weatherForecasts": forecasts,
                "candidates": [{"poiId": p["poiId"], "name": p["name"], "riverBank": p["riverBank"],
                                "category": p.get("category"), "optionalCandidate": bool(p.get("optionalCandidate")),
                                "isIndoor": p.get("is_indoor"),
                                "lng": p["lng"], "lat": p["lat"],
                                "ticketPrice": p.get("ticket_price"), "poiFacts": p.get("poiFacts"),
                                "visitDurationMin": p.get("visit_duration_min", 90), "guideText": p.get("guide_text", "")}
                               for p in pois]}, ensure_ascii=False),
                validator=lambda data: _validate_ai_plan(data, pois, intent, visit_order))
            plan = _validate_ai_plan(data, pois, intent, visit_order)
            model_plan = plan.model_dump()
            by_id = {p["poiId"]: p for p in pois}
            raw_days = [[dict(by_id[node.poiId], requestedStartTime=by_id[node.poiId].get("requestedStartTime") or node.startTime,
                              visitDurationMin=node.visitDurationMin, guideText=node.guideText)
                         for node in day.nodes] for day in sorted(plan.days, key=lambda d: d.dayIndex)]
            metrics = _metrics(raw_days, "AI-Direct-Validated")
            effective_mode = "ai_direct"
        except (RuntimeError, ValueError) as error:
            plan_fallback_reason = llm_failure_reason(error)
            warnings.append(f"{llm_failure_label(error)}，AI 排程已改用空间算法。")
            raw_days, metrics = _spatial(pois, intent, weights, warnings)
    else:
        raw_days, metrics = _spatial(pois, intent, weights, warnings)
        if plan_mode == "ai_direct":
            plan_fallback_reason = intent_failure
            warnings.append(f"{LlmUnavailableError(intent_failure)}，AI 排程已改用空间算法。")
    if intent.recommend_nearby and effective_mode == "ai_direct" and any(
            not any(p.get("category") == "SCENIC" for p in day) for day in raw_days):
        completed_days, completed_metrics = _spatial(pois, intent, weights, warnings)
        covered = lambda days: sum(any(p.get("category") == "SCENIC" for p in day) for day in days)
        if covered(completed_days) > covered(raw_days):
            raw_days, metrics = completed_days, completed_metrics
            effective_mode, plan_fallback_reason = "spatial_algo", "AI_EMPTY_DAY"
            warnings.append("AI排程留有空白日，已按相同周边候选和出行条件重新分配行程。")
    if visit_order and effective_mode == "spatial_algo":
        visited = {p.get("sourceOrder"): (day_index, index) for day_index, day in enumerate(raw_days)
                   for index, p in enumerate(day) if not p.get("optionalCandidate")}
        chains = []
        for first, second in visit_order:
            if chains and chains[-1][-1] == first:
                chains[-1].append(second)
            else:
                chains.append([first, second])
        for chain in chains:
            slots = [visited[order] for order in chain if order in visited]
            ordered_nodes = [raw_days[day][index] for day, index in slots]
            for (day, index), node in zip(sorted(slots), ordered_nodes):
                raw_days[day][index] = node
        metrics = _metrics(raw_days, metrics.get("algorithm", "A-Spatial"))
    fixed_weather_orders = {m.source_order for m in named_visits if m.start_time or m.day_index}
    fixed_weather_orders.update(order for pair in visit_order for order in pair)
    if _rebalance_weather_days(raw_days, intent, forecasts, fixed_weather_orders, warnings):
        metrics = _metrics(raw_days, metrics.get("algorithm", "A-Spatial"))
    raw_days = append_trip_destination(raw_days, intent)
    raw_days, origin_route = await prepare_route_details(raw_days, intent, warnings)
    result = _response(raw_days, intent, plan_mode, metrics, warnings, origin_route=origin_route, effectivePlanMode=effective_mode,
                     planFallbackReason=plan_fallback_reason, unresolvedPlaces=unresolved, transitHints=transit,
                     modelPlan=model_plan, planningWeather=forecasts)
    if intent.recommend_nearby:
        empty_days = [str(d["dayIndex"]) for d in result["days"] if not any(n["nodeType"] == "SCENIC" for n in d["nodes"])]
        if empty_days:
            warning = f"第{'、'.join(empty_days)}天没有排入游览点，当前范围、预算或可用时段不足以排满；可扩大范围或调整条件。"
            result["warnings"].append(warning)
            result["summaryText"] += "\n提示：" + warning
    return result


async def convert_xiaohongshu_to_map(raw_text: str, days_count=2, transport_mode="transit", *,
                                     total_budget=None, start_date=None, origin=None, people=None,
                                     transport_override=None, destination=None, day_constraints=None) -> Dict[str, Any]:
    validate_destination(raw_text)
    mentions, excluded, warnings = await extract_travelogue(raw_text, LlmClient())
    pois, unresolved, transit = await resolve_places(mentions)
    source_days = [m.day_index for m in mentions if m.day_index]
    days = max(source_days) if source_days else days_count
    explicit = explicit_intent(raw_text)
    options = {key: value for key, value in explicit.items() if key in {
        "people", "budget_amount", "budget_basis", "budget_provided", "needs_breakfast", "breakfast_self_service", "max_daily_visit_min"}}
    options.update(explicit_trip_constraints(raw_text, days))
    if day_constraints is not None:
        options["day_constraints"] = day_constraints
    if people is not None:
        options["people"] = people
    if total_budget is not None:
        options.update(budget_amount=total_budget, budget_basis="total", budget_provided=True)
    resolved_transport = transport_override or explicit.get("transport_mode", transport_mode)
    if transport_override is not None and day_constraints is None:
        options["day_constraints"] = [{**c, "transportMode": transport_override}
                                     for c in options.get("day_constraints", [])]
    intent = TravelIntent(days=days, transport_mode=resolved_transport,
                          start_date=start_date or explicit.get("start_date") or china_today(), origin=origin,
                          destination=destination, **options)
    await resolve_trip_endpoints(intent)
    pois = [_enrich(p, for_date=intent.start_date) for p in pois]
    if source_days:
        raw_days = [[] for _ in range(days)]
        for poi in sorted(pois, key=lambda p: p["sourceOrder"]):
            raw_days[(poi.get("sourceDay") or 1) - 1].append(poi)
        metrics = _metrics(raw_days, "Source-Day-And-Order-Preserved")
    elif pois:
        raw_days, metrics = _spatial(pois, intent, None, warnings)
        for day in raw_days:
            # 未分天的游记在地理分组后，已核验的早餐先于当天游览。
            day.sort(key=lambda p: 0 if p.get("category", p.get("nodeType")) == "BREAKFAST" else 1)
        # 仍用空间算法的原始对照基线，更新重排后的实测部分。
        after = _metrics(raw_days, metrics.get("algorithm", "MultiObjective"))
        for key in ("optimizedDistanceKm", "optimizedCrossRiverCount"):
            if key in after:
                metrics[key] = after[key]
        before = metrics.get("naiveDistanceKm", 0)
        if before:
            metrics["distanceReductionPct"] = round((before - metrics["optimizedDistanceKm"]) / before * 100, 2)
    else:
        raw_days, metrics = [[] for _ in range(days)], {}
    if unresolved:
        warnings.append("未核验地点已单列，请确认完整名称；不会替换为默认景点。")
    if not pois:
        warnings.append("未取得可落图地点，请提供包含具体地名的攻略。")
    if not intent.budget_provided:
        warnings.append("未设置预算，预算栏使用系统默认总预算2000元。")
    warnings.append("复制结果不代表已核实全部消费。")
    raw_days = append_trip_destination(raw_days, intent)
    raw_days, origin_route = await prepare_route_details(raw_days, intent, warnings)
    return _response(raw_days, intent, "xiaohongshu", metrics, warnings, origin_route=origin_route,
                     extractedNames=list(dict.fromkeys(m.name for m in mentions if m.role == "visit")),
                     unresolvedPlaces=unresolved, transitHints=transit, excludedActivities=excluded,
                     unverifiedActivities=unverified_activities(raw_text, excluded),
                     preservesSourceOrder=bool(source_days))
