"""内置矢量地图、多目标路径规划与高德行动路线路由（成员 A 负责）."""

import sys
from pathlib import Path
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.coord_transform import haversine_km  # noqa: E402
from db.seed_helper import load_seed_pois, load_seed_templates  # noqa: E402
from db.poi_review import with_route_access  # noqa: E402
from app.agent_service.planner_service import _assemble_formatted_days  # noqa: E402
from app.core.deeplink import build_amap_marker_uri  # noqa: E402
from app.database import get_db  # noqa: E402
from app.schemas.common import ApiResponse  # noqa: E402
from app.schemas.spatial import AmapRouteRequest, PlanRouteRequest  # noqa: E402
from app.spatial_engine.amap_client import AmapClient  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402
from app.spatial_engine.transport_estimate import estimate_transport_cost  # noqa: E402
from app.spatial_engine.vector_map import build_wuhan_vector_geojson, render_route_svg  # noqa: E402
from app.spatial_engine.wuhan_geo import build_zone_summary, count_cross_river  # noqa: E402
from app.spatial_engine.zone_service import find_nearby_food_postgis  # noqa: E402

router = APIRouter(prefix="/api/spatial", tags=["数据集成·内置规划·高德路线"])


def _use_catalog_entrances(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    catalog = {p["amap_poi_id"]: p["poiFacts"] for p in load_seed_pois()}
    return [with_route_access(node, catalog[node["poiId"]]) if node.get("poiId") in catalog else node
            for node in nodes]


def _apply_zone_summary(assembled: Dict[str, Any]) -> None:
    """把分天结果里的片区摘要改写为中文片区名 + 当日跨江次数（收口在 A 侧，不改 B 的组装模块）."""
    summary_lines: List[str] = []
    for day in assembled.get("days", []):
        nodes = day.get("nodes", [])
        day["zoneSummary"] = build_zone_summary(nodes)
        day["crossRiverCount"] = count_cross_river(nodes)
        names = " → ".join(n.get("name", "") for n in nodes)
        summary_lines.append(f"【Day {day['dayIndex']} {day['zoneSummary']}】{names}")
    assembled["summaryText"] = "\n".join(summary_lines)


@router.get("/vector-map", response_model=ApiResponse[Dict[str, Any]])
async def get_vector_map(request: Request) -> ApiResponse[Dict[str, Any]]:
    """获取武汉内置矢量地图 GeoJSON、景点空间节点与攻略模板."""
    pois = load_seed_pois()
    templates = load_seed_templates()
    geojson = build_wuhan_vector_geojson(pois)
    return ApiResponse(
        data={
            "geojson": geojson,
            "pois": pois,
            "guideTemplates": templates,
        },
        requestId=getattr(request.state, "request_id", ""),
    )


def _with_save_aliases(data: Dict[str, Any]) -> Dict[str, Any]:
    """补齐与 trips / trip_nodes 落库契约同名的别名字段，供 D 的保存接口直接取用.

    - 驼峰别名对齐 schemas.trip.SaveTripRequest：estimatedCost / totalBudget / metrics /
      savedMapSvg / daysCount / planMode / nodes
    - 下划线别名对齐建表字段：estimated_cost / total_budget / metrics_json / saved_map_svg
    """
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
            # SaveNodeInput 要求顶层 lng/lat，这里从 location 里摊平
            item["lng"] = item.get("lng", loc.get("lng"))
            item["lat"] = item.get("lat", loc.get("lat"))
            # 末站 nextRoute 为 None，落库 schema 要求 dict，统一成空对象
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


@router.post("/plan-route", response_model=ApiResponse[Dict[str, Any]])
async def plan_route(payload: PlanRouteRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """内置多目标路径规划：综合距离、时间、成本与个人偏好权重 + 防跨江聚类 TSP."""
    raw_pois = _use_catalog_entrances([p.model_dump() for p in payload.pois])
    planned = plan_multi_day_trip(
        raw_pois,
        days=payload.daysCount,
        avoid_cross_river=payload.avoidCrossRiver,
        weights=payload.weights.model_dump(),
        preferences=payload.preferences,
        max_budget=payload.maxBudget,
        max_daily_visit_min=payload.maxDailyVisitMin,
        transport_mode=payload.transportMode,
    )
    assembled = _assemble_formatted_days(planned["days"], transport_mode=payload.transportMode, reserve_lunch=True)
    _apply_zone_summary(assembled)
    svg_str = render_route_svg(assembled["days"], title=f"内置多目标优化 · 武汉 {len(assembled['days'])} 日游")
    data = _with_save_aliases(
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
    return ApiResponse(
        data=data,
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/amap-route", response_model=ApiResponse[Dict[str, Any]])
async def amap_auto_route(payload: AmapRouteRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """接入高德地图 API 自动规划行动路线，返回真实道路 polyline 折线与耗时距离."""
    amap = AmapClient()
    nodes = _use_catalog_entrances([n.model_dump() for n in payload.nodes])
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
            # 真实高德路径规划：拿到道路折线、距离与耗时；失败时无缝降级为测地线估算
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

    return ApiResponse(
        data={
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
        },
        requestId=getattr(request.state, "request_id", ""),
    )


@router.get("/nearby", response_model=ApiResponse[Dict[str, Any]])
async def search_nearby(
    request: Request,
    lng: float = Query(..., ge=113.7, le=115.1),
    lat: float = Query(..., ge=29.9, le=31.4),
    mealSlot: str = Query(default="LUNCH", pattern="^(BREAKFAST|LUNCH|DINNER)$"),
    radius: int = Query(default=1000, ge=200, le=5000),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    """辅助接口：基于 PostGIS 1km 缓冲区检索周边高分过早或正餐."""
    items = await find_nearby_food_postgis(db, lng, lat, meal_slot=mealSlot, radius_m=radius, limit=5)
    return ApiResponse(
        data={"items": items},
        requestId=getattr(request.state, "request_id", ""),
    )
