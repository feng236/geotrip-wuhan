"""Build timed day plans shared by the AI and spatial planning entry points."""
import math
import re

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.spatial_engine.transport_estimate import estimate_transport_cost
from app.spatial_engine.vector_map import DAY_COLORS
from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback
from app.spatial_engine.coord_transform import haversine_km
from app.services.pois import poi_facts, with_route_access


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
        if floor := node.get("visitNotBefore"):
            earliest = max(earliest, int(floor[:2]) * 60 + int(floor[3:]))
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
    return next((index for index, _, start, duration, _ in timed
                 if start + duration >= 12 * 60 + 30), n_nodes)


def assemble_formatted_days(raw_days, transport_mode="transit", people=1, warnings=None, reserve_lunch=False,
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
                    breakdown["transport"] -= route_cost["estimatedCost"]
                    next_route = dict(node["_nextRoute"])
                    breakdown["transport"] += next_route["estimatedCost"]
            guide = node.get("guideText") or node.get("guide_text") or "停留时长为规划建议，请核实开放情况。"
            if node["name"] in unknown and kind == "SCENIC":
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


def recommend_lodging(assembled, hotels, intent, warnings):
    """Choose one base for the stay without adding a stop or changing travel times."""
    days = assembled["days"]
    nights = min(len(days) - 1, intent.hotel_nights if intent.hotel_nights is not None else len(days) - 1)
    if not intent.needs_hotel or nights <= 0:
        return
    anchors = []
    for index in range(nights):
        for day, edge in ((days[index], -1), (days[index + 1], 0)):
            stops = day["nodes"]
            if stops:
                anchors.append(stops[edge]["location"])
    if not anchors or not hotels:
        warnings.append("没有合适的住宿候选，可从景点附近自行选择酒店。")
        return

    rooms = math.ceil(intent.people / 2)
    remaining = intent.total_budget - assembled["estimatedTotalCost"]

    def rank(hotel):
        rate = _money(hotel.get("avg_cost"))
        cost = rate * rooms * nights if rate is not None else math.inf
        excess = max(0, cost - remaining) if intent.budget_includes_hotel else 0
        distance = sum(haversine_km(point["lng"], point["lat"], hotel["lng"], hotel["lat"])
                       for point in anchors)
        return excess, distance, cost

    hotel = min(hotels, key=rank)
    name = hotel["name"]
    rate = _money(hotel.get("avg_cost"))
    for day in days[:nights]:
        day["lodgings"] = [{
            "nodeType": "HOTEL", "poiId": hotel.get("poiId") or hotel.get("amap_poi_id"),
            "name": name, "address": hotel.get("address", ""), "zoneCode": hotel.get("zone_code", ""),
            "location": {"lng": hotel["lng"], "lat": hotel["lat"]},
            "estimatedCost": rate, "ticketPrice": None, "rooms": None, "recommended": True,
            "visitDurationMin": 0, "guideText": hotel.get("guide_text", ""),
            "navUri": build_amap_marker_uri(hotel["lng"], hotel["lat"], name),
            "bookingLinks": build_ota_booking_links(name, "HOTEL"),
        }]
    if rate is None:
        assembled["unknownCostPlaces"].append(name)
    else:
        cost = round(rate * rooms * nights, 2)
        assembled["breakdown"]["hotel"] = cost
        assembled["estimatedTotalCost"] = round(assembled["estimatedTotalCost"] + cost, 2)
    warnings.append(f"住宿建议已放入住宿页，共{nights}晚。房价仅供参考，尚未预订。")
