"""B模块编排：理解需求、核验实体、受约束排程、统一输出。"""

import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.seed_helper import load_seed_pois
from db.coord_transform import haversine_km
from app.agent_service.intent_service import TravelIntent, parse_intent
from app.agent_service.llm_client import LlmClient
from app.agent_service.travelogue_extractor import (
    PlaceMention, extract_place_mentions, extract_travelogue, normalize_wuhan_place_name, mention_from_keyword)
from app.agent_service.travel_tools import resolve_places
from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.spatial_engine.scheduler import plan_multi_day_trip
from app.spatial_engine.metrics import build_optimization_metrics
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
    days: list[PlanDay]


def _enrich(poi):
    item = dict(poi)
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


def _assemble_formatted_days(raw_days, transport_mode="transit", people=1, warnings=None):
    warnings = warnings if warnings is not None else []
    days, summary = [], []
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    unknown, unscheduled = [], []
    speed = {"walking": 4.5, "transit": 24.0, "driving": 32.0}[transport_mode]
    charged_hotels = set()
    for day_index, nodes in enumerate(raw_days, 1):
        # 先筛出能放入当天的节点，再计算相邻路线，避免指向未安排地点的折线。
        feasible, cursor, previous = [], 9 * 60, None
        for node in nodes:
            leg = 0
            if previous:
                distance = haversine_km(previous["lng"], previous["lat"], node["lng"], node["lat"]) * 1.35
                leg = max(1, math.ceil(distance / speed * 60))
            start = cursor + leg
            desired = node.get("requestedStartTime")
            if desired and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", desired):
                start = max(start, int(desired[:2]) * 60 + int(desired[3:]))
            duration = int(node.get("visitDurationMin") or node.get("visit_duration_min") or 90)
            if start + duration > 24 * 60:
                unscheduled.append({"name": node["name"], "dayIndex": day_index, "reason": "超出当天时间容量"})
                warnings.append(f"第{day_index}天行程过满，{node['name']}未排入；请减少地点或增加天数。")
                continue
            feasible.append(node)
            cursor, previous = start + duration, node
        nodes = feasible
        output, current = [], 9 * 60
        for index, node in enumerate(nodes):
            lng, lat = float(node["lng"]), float(node["lat"])
            ticket = _money(node.get("ticket_price", node.get("ticketPrice")))
            cost = _money(node.get("avg_cost", node.get("estimatedCost", ticket)))
            kind = node.get("category", node.get("nodeType", "SCENIC"))
            kind = "FOOD" if kind == "BREAKFAST" else kind
            duration = int(node.get("visitDurationMin") or node.get("visit_duration_min") or 90)
            desired = node.get("requestedStartTime")
            if desired and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", desired):
                requested = int(desired[:2]) * 60 + int(desired[3:])
                if requested < current:
                    warnings.append(f"第{day_index}天{node['name']}原定{desired}与前序游览/交通冲突，已顺延；原定时间保留供确认。")
                current = max(current, requested)
            category = "food" if kind == "FOOD" else "hotel" if kind == "HOTEL" else "scenic"
            known = max(ticket or 0, cost or 0)
            if ticket is None or cost is None:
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
            if index + 1 < len(nodes):
                nxt = nodes[index + 1]
                distance = haversine_km(lng, lat, float(nxt["lng"]), float(nxt["lat"])) * 1.35
                minutes = max(1, math.ceil(distance / speed * 60))
                route_cost = 0.0 if transport_mode == "walking" else round(distance * 1.2 * people, 2)
                breakdown["transport"] += route_cost
                next_route = {"mode": transport_mode, "distanceMeters": round(distance * 1000),
                              "durationMin": minutes, "source": "estimate", "estimatedCost": route_cost,
                              "polyline": f"{lng:.6f},{lat:.6f};{float(nxt['lng']):.6f},{float(nxt['lat']):.6f}"}
            guide = node.get("guideText") or node.get("guide_text") or "停留时长为规划建议，请核实开放情况。"
            if node["name"] in unknown:
                guide += " 门票或消费待核实，未按免费处理。"
            output.append({"sortOrder": len(output) + 1, "poiId": node.get("poiId") or node.get("amap_poi_id", ""),
                           "nodeType": kind, "mealSlot": "NONE", "name": node["name"],
                           "zoneCode": node.get("zoneCode", ""), "address": node.get("address", ""),
                           "location": {"lng": lng, "lat": lat}, "startTime": f"{current//60:02d}:{current%60:02d}",
                           "visitDurationMin": duration, "ticketPrice": ticket, "estimatedCost": cost,
                           "guideText": guide, "navUri": build_amap_marker_uri(lng, lat, node["name"]),
                           "bookingLinks": build_ota_booking_links(node["name"], kind), "nextRoute": next_route,
                           "source": node.get("source", "seed"), "sourceName": node.get("sourceName", node["name"]),
                           "sourceDay": node.get("sourceDay"), "sourceOrder": node.get("sourceOrder"),
                           "requestedStartTime": desired, "costKnown": ticket is not None and cost is not None})
            current += duration + (next_route["durationMin"] if next_route else 0)
        zones = sorted({n["zoneCode"] for n in output if n["zoneCode"]})
        days.append({"dayIndex": day_index, "dayColor": DAY_COLORS[(day_index-1) % len(DAY_COLORS)],
                     "zoneSummary": "/".join(zones) or "武汉", "nodes": output})
        summary.append(f"【Day {day_index}】" + (" → ".join(n["name"] for n in output) or "暂无已确认地点"))
    if any(n["nextRoute"] for day in days for n in day["nodes"]):
        warnings.append("当前路线距离、耗时和交通费为估算；可使用高德重算取得实际道路路线。")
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
    result = plan_multi_day_trip(prepared, days=intent.days, avoid_cross_river=intent.avoid_cross_river,
                                 weights=weights, preferences=intent.preferences, max_budget=intent.total_budget)
    # A新版会额外挂载吃住。B只接受本次已经确认的候选，避免“只去X”被扩成推荐游。
    allowed = {p["name"]: p for p in pois}
    days = [[_enrich({**allowed[p["name"]], **p}) for p in day if p["name"] in allowed]
            for day in result["days"]]
    while len(days) < intent.days:
        days.append([])
    scheduled = {p["name"] for day in days for p in day}
    for poi in pois:
        if poi["name"] in scheduled:
            continue
        kind = poi.get("category", poi.get("nodeType", "SCENIC"))
        # A可能按景点数缩短行程，从而不再挂住宿；B仍保留请求天数及已确认的吃住。
        if kind in {"FOOD", "BREAKFAST", "HOTEL"}:
            if kind != "HOTEL" or intent.days > 1:
                days[0].append(_enrich(poi))
                scheduled.add(poi["name"])
        else:
            warnings.append(f"{poi['name']}未被空间算法排入，可能受预算或时长约束；请确认。")
    if intent.avoid_cross_river and any(len({p["riverBank"] for p in day}) > 1 for day in days):
        warnings.append("必去地点与当前天数下仍存在跨江，无法保证每日不跨江，请调整地点或天数。")
    return days, result["optimizationMetrics"]


def _validate_ai_plan(data, pois, intent):
    plan = AiPlan.model_validate(data)
    if sorted(d.dayIndex for d in plan.days) != list(range(1, intent.days + 1)):
        raise ValueError("必须返回全部且不重复的天次")
    identifiers = [node.poiId for day in plan.days for node in day.nodes]
    known = {p["poiId"]: p for p in pois}
    if len(identifiers) != len(known) or set(identifiers) != set(known):
        raise ValueError("候选ID不得新增、重复或遗漏")
    for day in plan.days:
        end = 0
        for node in day.nodes:
            start = int(node.startTime[:2]) * 60 + int(node.startTime[3:])
            if start < end or start + node.visitDurationMin > 24 * 60:
                raise ValueError("时间重叠或超过当日")
            end = start + node.visitDurationMin
        if intent.avoid_cross_river and len({known[n.poiId]["riverBank"] for n in day.nodes}) > 1:
            raise ValueError("模型安排违反避免跨江约束")
    return plan


def _response(raw_days, intent, mode, metrics, warnings, **extra):
    assembled = _assemble_formatted_days(raw_days, intent.transport_mode, intent.people, warnings)
    if assembled["unscheduledPlaces"]:
        metrics = {}
    hotel_outside = 0.0
    if not intent.budget_includes_hotel:
        hotel_outside = assembled["breakdown"]["hotel"]
        assembled["breakdown"]["hotel"] = 0.0
        assembled["estimatedTotalCost"] = round(assembled["estimatedTotalCost"] - hotel_outside, 2)
    warnings = list(dict.fromkeys(warnings))
    note = f"人数{intent.people}；总预算{intent.total_budget:g}元"
    if intent.budget_basis == "per_person":
        note += f"（人均{intent.budget_amount:g}元）"
    note += "；费用仅为已知项目与交通估算，不含未核实项目。"
    title = f"{'小红书提取' if mode == 'xiaohongshu' else '智迹·武汉'} {intent.days}日攻略"
    return {"title": title, "planMode": mode, "summaryText": assembled["summaryText"] + "\n" + note +
            ("\n提示：" + "；".join(warnings) if warnings else ""),
            "days": assembled["days"], "optimizationMetrics": metrics,
            "budgetSummary": {"totalBudget": intent.total_budget, "people": intent.people,
                "budgetBasis": intent.budget_basis, "budgetProvided": intent.budget_provided,
                "perPersonBudget": intent.budget_amount if intent.budget_basis == "per_person" else None,
                "estimatedTotalCost": assembled["estimatedTotalCost"],
                "isOverBudget": assembled["estimatedTotalCost"] > intent.total_budget,
                "breakdown": assembled["breakdown"], "hotelCostOutsideBudget": hotel_outside,
                "isCostComplete": not assembled["unknownCostPlaces"],
                "unknownCostPlaces": assembled["unknownCostPlaces"]},
            "vectorMapSvg": render_route_svg(assembled["days"], title=title),
            "warnings": warnings, "parsedIntent": intent.model_dump(mode="json"),
            "unscheduledPlaces": assembled["unscheduledPlaces"], **extra}


async def generate_guide_by_prompt(prompt: str, plan_mode="spatial_algo", transport_mode="transit",
                                   avoid_cross_river=True, weights=None) -> Dict[str, Any]:
    llm = LlmClient()
    intent, warnings = await parse_intent(prompt, llm, transport_mode, avoid_cross_river)
    mentions = extract_place_mentions(prompt)
    # 模型给出的关键词必须在原文出现，不能成为虚构POI的入口。
    for keyword in intent.keywords:
        if keyword in prompt and not any(m.name == normalize_wuhan_place_name(keyword) for m in mentions):
            mention = mention_from_keyword(prompt, keyword)
            if mention:
                mention.source_order = len(mentions) + 1
                mentions.append(mention)
    if not mentions:
        # 一句话泛化规划允许推荐；攻略复制和明确但无法核验的地点绝不走此分支。
        seeds = [p for p in load_seed_pois() if p["category"] == "SCENIC"][:min(8, intent.days * 3)]
        if intent.needs_hotel:
            seeds += [p for p in load_seed_pois() if p["category"] == "HOTEL"][:1]
        mentions = [PlaceMention(raw_name=p["name"], name=p["name"], source_order=i+1) for i, p in enumerate(seeds)]
        warnings.append("未指定具体地点，已从本地种子数据推荐候选地点。")
    elif intent.needs_hotel and intent.days > 1 and not any(m.category == "HOTEL" for m in mentions):
        hotels = [p for p in load_seed_pois() if p["category"] == "HOTEL"]
        if hotels:
            mentions.append(PlaceMention(raw_name=hotels[0]["name"], name=hotels[0]["name"],
                                          category="HOTEL", source_order=len(mentions)+1))
            warnings.append("按住宿需求增加本地种子酒店候选，房价需以实际预订为准。")
    pois, unresolved, transit = await resolve_places(mentions)
    pois = list({p["poiId"]: _enrich(p) for p in pois}.values())
    if unresolved:
        warnings.append("部分地点未核验，已列入unresolvedPlaces，不用其他景点替代。")
    effective_mode = "spatial_algo"
    if not pois:
        raw_days, metrics = [[] for _ in range(intent.days)], {}
        warnings.append("没有可确认的地点，请补充完整地名或检查高德配置。")
    elif plan_mode == "ai_direct" and llm.is_configured():
        try:
            system = (Path(__file__).parent / "prompts" / "system_agent.txt").read_text("utf-8")
            data = await llm.complete_json(system, json.dumps({"intent": intent.model_dump(mode="json"),
                "candidates": [{"poiId": p["poiId"], "name": p["name"], "riverBank": p["riverBank"],
                                "visitDurationMin": p.get("visit_duration_min", 90), "guideText": p.get("guide_text", "")}
                               for p in pois]}, ensure_ascii=False),
                validator=lambda data: _validate_ai_plan(data, pois, intent))
            plan = _validate_ai_plan(data, pois, intent)
            by_id = {p["poiId"]: p for p in pois}
            raw_days = [[dict(by_id[node.poiId], requestedStartTime=node.startTime,
                              visitDurationMin=node.visitDurationMin, guideText=node.guideText)
                         for node in day.nodes] for day in sorted(plan.days, key=lambda d: d.dayIndex)]
            metrics = _metrics(raw_days, "AI-Direct-Validated")
            effective_mode = "ai_direct"
        except (RuntimeError, ValueError):
            warnings.append("AI排程未通过校验或超时，已降级为空间算法。")
            raw_days, metrics = _spatial(pois, intent, weights, warnings)
    else:
        raw_days, metrics = _spatial(pois, intent, weights, warnings)
        if plan_mode == "ai_direct":
            warnings.append("AI直接排程不可用，已降级为空间算法。")
    return _response(raw_days, intent, plan_mode, metrics, warnings, effectivePlanMode=effective_mode,
                     unresolvedPlaces=unresolved, transitHints=transit)


async def convert_xiaohongshu_to_map(raw_text: str, days_count=2, transport_mode="transit") -> Dict[str, Any]:
    mentions, excluded, warnings = await extract_travelogue(raw_text, LlmClient())
    pois, unresolved, transit = await resolve_places(mentions)
    pois = [_enrich(p) for p in pois]
    source_days = [m.day_index for m in mentions if m.day_index]
    days = max(source_days) if source_days else days_count
    intent = TravelIntent(days=days, transport_mode=transport_mode)
    if source_days:
        raw_days = [[] for _ in range(days)]
        for poi in sorted(pois, key=lambda p: p["sourceOrder"]):
            raw_days[(poi.get("sourceDay") or 1) - 1].append(poi)
        metrics = _metrics(raw_days, "Source-Day-And-Order-Preserved")
        if any(len({p["riverBank"] for p in day}) > 1 for day in raw_days):
            warnings.append("原文同日包含跨江地点，已保留原安排；如需避跨江，请另行优化路线。")
    elif pois:
        raw_days, metrics = _spatial(pois, intent, None, warnings)
    else:
        raw_days, metrics = [[] for _ in range(days)], {}
    if unresolved:
        warnings.append("未核验地点已单列，请确认完整名称；不会替换为默认景点。")
    if not pois:
        warnings.append("未取得可落图地点，请提供包含具体地名的攻略。")
    warnings.append("未设置预算，预算栏使用系统默认总预算2000元；复制结果不代表已核实全部消费。")
    return _response(raw_days, intent, "xiaohongshu", metrics, warnings,
                     extractedNames=list(dict.fromkeys(m.name for m in mentions if m.role == "visit")),
                     unresolvedPlaces=unresolved, transitHints=transit, excludedActivities=excluded,
                     preservesSourceOrder=bool(source_days))
