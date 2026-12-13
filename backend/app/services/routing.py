"""Plan local itineraries and compute travel between stops."""
from typing import Any, Dict, List

from app.core.deeplink import build_amap_marker_uri
from app.schemas.spatial import AmapRouteRequest, PlanRouteRequest, ScenicLoopRequest
from app.services.itinerary import assemble_formatted_days
from app.spatial_engine.scheduler import order_fixed_stops, plan_multi_day_trip
from app.spatial_engine.vector_map import render_route_svg
from app.spatial_engine.wuhan_geo import build_zone_summary, count_cross_river
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.transport_estimate import estimate_transport_cost
from app.spatial_engine.coord_transform import haversine_km
from app.services.pois import load_seed_pois, with_route_access


def use_catalog_entrances(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    catalog = {p["amap_poi_id"]: p["poiFacts"] for p in load_seed_pois()}
    return [with_route_access(node, catalog[node["poiId"]]) if node.get("poiId") in catalog else node
            for node in nodes]


async def calculate_route(payload: AmapRouteRequest, amap: AmapClient) -> dict:
    nodes = use_catalog_entrances([n.model_dump() for n in payload.nodes])
    speed_kmh = {"walking": 4.5, "transit": 24.0, "driving": 32.0}.get(payload.transportMode, 24.0)

    out_nodes: List[Dict[str, Any]] = []
    total_distance_m = 0
    total_duration_min = 0
    amap_legs = 0
    fallback_legs = 0
    fallback_reasons: List[str] = []

    for i, node in enumerate(nodes):
        cur = dict(node)
        cur["sortOrder"] = i + 1
        cur["location"] = {"lng": node["lng"], "lat": node["lat"]}
        access = (cur.get("poiFacts") or {}).get("access")
        if access:
            cur["navUri"] = build_amap_marker_uri(node["lng"], node["lat"], access["label"])
        if i < len(nodes) - 1:
            nxt = nodes[i + 1]
            route = await amap.get_route(
                (node["lng"], node["lat"]),
                (nxt["lng"], nxt["lat"]),
                mode=payload.transportMode,
            )
            if route and route.get("polyline"):
                amap_legs += 1
                cur["nextRoute"] = {
                    "mode": payload.transportMode,
                    "distanceMeters": route["distanceMeters"],
                    "durationMin": route["durationMin"],
                    "durationSec": route["durationSec"],
                    "polyline": route["polyline"],
                    "pointCount": route.get("pointCount", 0),
                    "source": "amap",
                }
                if route.get("transit"):
                    cur["nextRoute"]["transit"] = route["transit"]
            else:
                fallback_legs += 1
                reason = amap.last_error or "AMAP_NO_ROUTE"
                if reason not in fallback_reasons:
                    fallback_reasons.append(reason)
                dist_km = haversine_km(node["lng"], node["lat"], nxt["lng"], nxt["lat"]) * 1.35
                cur["nextRoute"] = {
                    "mode": payload.transportMode,
                    "distanceMeters": int(dist_km * 1000),
                    "durationMin": max(3, int(dist_km / speed_kmh * 60)),
                    "durationSec": max(3, int(dist_km / speed_kmh * 60)) * 60,
                    "polyline": f"{node['lng']:.6f},{node['lat']:.6f};{nxt['lng']:.6f},{nxt['lat']:.6f}",
                    "pointCount": 2,
                    "source": "fallback",
                }
            total_distance_m += cur["nextRoute"]["distanceMeters"]
            total_duration_min += cur["nextRoute"]["durationMin"]
            transit = cur["nextRoute"].get("transit") or {}
            cur["nextRoute"].update(estimate_transport_cost(
                payload.transportMode, cur["nextRoute"]["distanceMeters"], payload.people, transit.get("cost")
            ))
            cur["nextRoute"]["costPeople"] = payload.people
        out_nodes.append(cur)

    return {
        "dayIndex": payload.dayIndex,
        "transportMode": payload.transportMode,
        "nodes": out_nodes,
        "routeSummary": {
            "totalDistanceMeters": total_distance_m,
            "totalDistanceKm": round(total_distance_m / 1000.0, 2),
            "totalDurationMin": total_duration_min,
            "legCount": amap_legs + fallback_legs,
            "amapLegCount": amap_legs,
            "fallbackLegCount": fallback_legs,
            "dataSource": "amap" if fallback_legs == 0 else ("fallback" if amap_legs == 0 else "mixed"),
            "fallbackReasons": fallback_reasons,
        },
    }


class InvalidScenicSelection(ValueError):
    """The selected IDs must be distinct and present in the scenic catalog."""


def order_scenic_stops(payload: ScenicLoopRequest) -> List[str]:
    catalog = {p["amap_poi_id"]: p for p in load_seed_pois() if p["category"] == "SCENIC"}
    ids = payload.poiIds
    if len(set(ids)) != len(ids) or any(identifier not in catalog for identifier in ids):
        raise InvalidScenicSelection("请选择不同的已核验景点")
    route = order_fixed_stops([catalog[identifier] for identifier in ids],
                              payload.origin.model_dump() if payload.origin else None,
                              payload.destination.model_dump() if payload.destination else None)
    return [p["amap_poi_id"] for p in route]


def _apply_zone_summary(assembled: Dict[str, Any]) -> None:
    summary_lines: List[str] = []
    for day in assembled.get("days", []):
        nodes = day.get("nodes", [])
        day["zoneSummary"] = build_zone_summary(nodes)
        day["crossRiverCount"] = count_cross_river(nodes)
        names = " → ".join(n.get("name", "") for n in nodes)
        summary_lines.append(f"【Day {day['dayIndex']} {day['zoneSummary']}】{names}")
    assembled["summaryText"] = "\n".join(summary_lines)


def _with_save_aliases(data: Dict[str, Any]) -> Dict[str, Any]:
    days = data.get("days", [])
    budget = data.get("budgetSummary") or {}
    metrics = data.get("optimizationMetrics", {})
    svg = data.get("vectorMapSvg", "")

    total_budget = budget.get("totalBudget")
    estimated = budget.get("estimatedTotalCost")
    budget["total_budget"] = total_budget
    budget["estimated_cost"] = estimated

    flat_nodes: List[Dict[str, Any]] = []
    for day in days:
        for node in day.get("nodes", []):
            item = dict(node)
            loc = item.get("location") or {}
            item["lng"] = item.get("lng", loc.get("lng"))
            item["lat"] = item.get("lat", loc.get("lat"))
            item["nextRoute"] = item.get("nextRoute") or {}
            item["bookingLinks"] = item.get("bookingLinks") or []
            item["dayIndex"] = day.get("dayIndex", 1)
            flat_nodes.append(item)

    data.update(
        {
            "daysCount": len(days),
            "days_count": len(days),
            "planMode": "spatial_algo",
            "plan_mode": "spatial_algo",
            "totalBudget": total_budget,
            "total_budget": total_budget,
            "estimatedCost": estimated,
            "estimated_cost": estimated,
            "metrics": metrics,
            "metrics_json": metrics,
            "savedMapSvg": svg,
            "saved_map_svg": svg,
            "nodes": flat_nodes,
        }
    )
    return data


def plan_route(payload: PlanRouteRequest) -> Dict[str, Any]:
    raw_pois = use_catalog_entrances([p.model_dump() for p in payload.pois])
    planned = plan_multi_day_trip(
        raw_pois,
        days=payload.daysCount,
        weights=payload.weights.model_dump(),
        preferences=payload.preferences,
        max_budget=payload.maxBudget,
        max_daily_visit_min=payload.maxDailyVisitMin,
        transport_mode=payload.transportMode,
    )
    assembled = assemble_formatted_days(planned["days"], transport_mode=payload.transportMode, reserve_lunch=True)
    _apply_zone_summary(assembled)
    svg_str = render_route_svg(assembled["days"], title=f"内置多目标优化 · 武汉 {len(assembled['days'])} 日游")
    return _with_save_aliases(
        {
            "days": assembled["days"],
            "summaryText": assembled["summaryText"],
            "optimizationMetrics": planned["optimizationMetrics"],
            "selectionSummary": planned.get("selectionSummary", {}),
            "budgetSummary": {
                "totalBudget": payload.maxBudget,
                "estimatedTotalCost": assembled["estimatedTotalCost"],
                "isOverBudget": assembled["estimatedTotalCost"] > payload.maxBudget,
                "overBudgetAmount": round(max(0, assembled["estimatedTotalCost"] - payload.maxBudget), 2),
                "breakdown": assembled["breakdown"],
            },
            "unscheduledPlaces": assembled["unscheduledPlaces"],
            "vectorMapSvg": svg_str,
        }
    )
