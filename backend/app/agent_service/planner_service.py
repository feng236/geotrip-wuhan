import asyncio
import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict
from pydantic import BaseModel, Field

from app.services.pois import load_seed_pois, poi_facts
from app.spatial_engine.coord_transform import haversine_km
from app.agent_service.intent_service import TravelIntent, parse_intent, explicit_breakfast, explicit_intent, explicit_trip_constraints, china_today, validate_destination
from app.agent_service.llm_client import LlmClient, LlmUnavailableError, llm_failure_label, llm_failure_reason
from app.agent_service.travelogue_extractor import (
    _PERIOD_START, PlaceMention, extract_place_mentions, extract_travelogue, normalize_wuhan_place_name,
    mention_from_keyword, unverified_activities, excluded_place_names)
from app.agent_service.travel_tools import (
    resolve_places, prepare_route_details, resolve_trip_endpoints, append_trip_destination, return_arrival_window)
from app.services.itinerary import (
    _enrich, _leg_minutes, _money, _requested_start, _schedule_day, _lunch_position,
    assemble_formatted_days, recommend_lodging,
)
from app.core.planning_context import FirstStop, PlanningContext
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.scheduler import plan_multi_day_trip
from app.spatial_engine.metrics import build_optimization_metrics, split_naive_days
from app.spatial_engine.vector_map import render_route_svg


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


def _metrics(raw_days, algorithm):
    return build_optimization_metrics(raw_days, raw_days, algorithm_name=algorithm)


def _visit_period(before):
    """只关联紧邻地点的时段，避免把抵达时间套给后面的景点。"""
    match = re.search(r"(早上|上午|中午|下午|傍晚|晚上|晚间|夜里)\s*(?:想要?|希望|打算|计划|安排|必须|一定要)?"
                      r"\s*(?:去|到|在|逛|参观|游览|打卡|前往|看)?\s*$", before)
    return match[1] if match else None


def _assign_visit_days(days):
    """空间聚类只考虑距离。将点名地点放回指定日，优先与推荐点互换。"""
    changed = False
    for day in days:
        for node in day[:]:
            number = node.get("sourceDay")
            if not number or number > len(days) or days[number - 1] is day:
                continue
            target = days[number - 1]
            swap = next((p for p in reversed(target) if p.get("optionalCandidate")
                         and p.get("category") == node.get("category")), None)
            day.remove(node)
            if swap:
                target.remove(swap)
                day.append(swap)
            target.append(node)
            changed = True
    return changed


def _spatial(pois, intent, weights, warnings):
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
    changed |= _assign_visit_days(days)
    for day_number, day in enumerate(days, 1):
        for node in day:
            if node.get("visitPeriod") and not node.get("requestedStartTime"):
                node["requestedStartTime"] = _PERIOD_START[node["visitPeriod"]]
        before = [p["name"] for p in day]
        day.sort(key=lambda p: 0 if p.get("category", p.get("nodeType")) == "BREAKFAST" else 1)
        timed = sorted((p for p in day if _requested_start(p) is not None), key=_requested_start)
        if timed:
            flexible = [p for p in day if _requested_start(p) is None]
            day[:] = timed
            speed = {"walking": 4.5, "transit": 24.0, "driving": 32.0}[intent.mode_for_day(day_number)]
            # 尽量沿用原线路，只在不挤占约定时间时插入可移动地点。
            cursor = 0
            for node in flexible:
                while cursor < len(day):
                    trial = day[:cursor] + [node] + day[cursor:]
                    scheduled, _, _ = _schedule_day(trial, speed)
                    lunch = _lunch_position(scheduled, len(trial))
                    if lunch is not None:
                        scheduled, _, _ = _schedule_day(trial, speed, lunch)
                    if len(scheduled) == len(trial) and not any(late for *_, late in scheduled):
                        break
                    cursor += 1
                day.insert(cursor, node)
                cursor += 1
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


def _response(raw_days, intent, mode, metrics, warnings, *, origin_route=None, lodging_options=None, **extra):
    start_date = intent.start_date or china_today()
    raw_days = [[dict(node, poiFacts=poi_facts(node, today=start_date + timedelta(days=index)))
                 for node in day] for index, day in enumerate(raw_days)]
    assembled = assemble_formatted_days(raw_days, intent.transport_mode, intent.people, warnings,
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
    if lodging_options is not None:
        recommend_lodging(assembled, lodging_options, intent, warnings)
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
                **({"hotelNights": sum(bool(d.get("lodgings")) for d in assembled["days"])}
                   if any(d.get("lodgings") for d in assembled["days"]) else {}),
                "isCostComplete": not assembled["unknownCostPlaces"] and not any(d["mealBreaks"] for d in assembled["days"]),
                "unknownCostPlaces": assembled["unknownCostPlaces"]},
            "vectorMapSvg": render_route_svg(assembled["days"], title=title),
            "warnings": warnings, "parsedIntent": intent.model_dump(mode="json"),
            "unscheduledPlaces": assembled["unscheduledPlaces"], **extra}


def _nearby_candidates(resolved, intent, prompt, warnings, *, automatic=False):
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
    for keyword in intent.keywords + intent.nearby_anchor_names:
        if keyword in prompt and not any(m.name == normalize_wuhan_place_name(keyword) for m in mentions):
            mention = mention_from_keyword(prompt, keyword, distinguish_areas=True)
            if mention:
                mention.source_order = len(mentions) + 1
                mentions.append(mention)
    endpoint_names = {normalize_wuhan_place_name(n) for n in (intent.origin_name, intent.destination_name) if n}
    for mention in mentions:
        if mention.name in endpoint_names:
            mention.role = "transit"
    visits = {m.name for m in mentions if m.role == "visit"}
    named_visits = sorted((m for m in mentions if m.role == "visit"), key=lambda mention: mention.start)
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
        seeds = [p for p in load_seed_pois() if p["category"] == "SCENIC"]
        offset = len(mentions)
        mentions.extend(PlaceMention(raw_name=p["name"], name=p["name"], source_order=offset+i+1) for i, p in enumerate(seeds))
        warnings.append("未指定具体地点，已从本地种子数据推荐候选地点。")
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
    named_hotels = [p for p in pois if p.get("category") == "HOTEL"]
    pois = [p for p in pois if p.get("category") != "HOTEL"]
    lodging_options = None
    if intent.needs_hotel and intent.days > 1:
        lodging_options = named_hotels or [p for p in load_seed_pois() if p["category"] == "HOTEL"]
    named_scenics = sum(p.get("category") == "SCENIC" and p.get("planningRole") != "area" for p in pois)
    automatic_nearby = (1 <= named_scenics < intent.days and not unresolved
                        and "recommend_nearby" not in intent.model_fields_set)
    if automatic_nearby:
        intent = intent.model_copy(update={"recommend_nearby": True})
    pois = _nearby_candidates(pois, intent, prompt, warnings, automatic=automatic_nearby)
    pois = list({p["poiId"]: _enrich(p, for_date=intent.start_date) for p in pois}.values())
    periods = {m.source_order: _visit_period(prompt[:m.start]) for m in named_visits if not m.start_time}
    for poi in pois:
        period = periods.get(poi.get("sourceOrder"))
        if period and not poi.get("optionalCandidate"):
            poi["visitPeriod"] = period
    required_orders = {m.source_order for m in mentions if m.role == "visit" and
        re.search(r"(?:必须|务必|一定要|必去)\s*(?:去|到|逛|参观|游览|打卡|前往)?\s*$",
                  prompt[max(0, m.start - 12):m.start])}
    pois = [dict(p, optionalCandidate=True) if p.get("optionalCandidate") or generic or p["name"] in recommended_names else
            dict(p, requiredVisit=True) if p.get("sourceOrder") in required_orders or p.get("sourceDay") or p.get("visitPeriod") else p for p in pois]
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
                                "dayIndex": p.get("sourceDay"), "period": p.get("visitPeriod"),
                                "requestedStartTime": p.get("requestedStartTime"),
                                "isIndoor": p.get("is_indoor"),
                                "lng": p["lng"], "lat": p["lat"],
                                "ticketPrice": p.get("ticket_price"), "poiFacts": p.get("poiFacts"),
                                "visitDurationMin": p.get("visit_duration_min", 90), "guideText": p.get("guide_text", "")}
                               for p in pois]}, ensure_ascii=False),
                validator=lambda data: _validate_ai_plan(data, pois, intent, visit_order))
            plan = _validate_ai_plan(data, pois, intent, visit_order)
            model_plan = plan.model_dump()
            by_id = {p["poiId"]: p for p in pois}
            raw_days = [[dict(by_id[node.poiId], requestedStartTime=by_id[node.poiId].get("requestedStartTime") or
                              max(node.startTime, _PERIOD_START.get(by_id[node.poiId].get("visitPeriod"), "")),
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
    fixed_weather_orders = {m.source_order for m in named_visits if m.start_time or m.day_index or periods.get(m.source_order)}
    fixed_weather_orders.update(order for pair in visit_order for order in pair)
    reassigned = effective_mode == "ai_direct" and _assign_visit_days(raw_days)
    if _rebalance_weather_days(raw_days, intent, forecasts, fixed_weather_orders, warnings) or reassigned:
        metrics = _metrics(raw_days, metrics.get("algorithm", "A-Spatial"))
    raw_days = append_trip_destination(raw_days, intent)
    raw_days, origin_route = await prepare_route_details(raw_days, intent, warnings)
    result = _response(raw_days, intent, plan_mode, metrics, warnings, origin_route=origin_route, effectivePlanMode=effective_mode,
                     planFallbackReason=plan_fallback_reason, lodging_options=lodging_options, unresolvedPlaces=unresolved, transitHints=transit,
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
    # 游记里某一段的步行或乘车不代表整趟旅行。
    global_mode = re.search(r"(?:全程|全都|全部|每天|交通方式)[^，。；;\n]{0,12}", raw_text)
    resolved_transport = transport_override or (
        explicit_intent(global_mode[0]).get("transport_mode", transport_mode) if global_mode else transport_mode)
    if source_days and any(p.get("category") == "BREAKFAST" for p in pois):
        options["needs_breakfast"] = False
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
            day.sort(key=lambda p: 0 if p.get("category", p.get("nodeType")) == "BREAKFAST" else 1)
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
