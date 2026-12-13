import sys
from pathlib import Path
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.spatial_engine.coord_transform import haversine_km
from app.services.pois import load_seed_pois, load_seed_templates
from app.services.itinerary import assemble_formatted_days
from app.services.routing import calculate_route, use_catalog_entrances as _use_catalog_entrances
from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.spatial import AmapRouteRequest, PlanRouteRequest, ScenicLoopRequest
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.scheduler import order_fixed_stops, plan_multi_day_trip
from app.spatial_engine.vector_map import build_wuhan_vector_geojson, render_route_svg
from app.spatial_engine.wuhan_geo import build_zone_summary, count_cross_river
from app.spatial_engine.zone_service import (
    detect_zone_postgis,
    find_indoor_replacement_postgis,
    find_nearby_by_category_postgis,
    find_nearby_food_postgis,
)

router = APIRouter(prefix="/api/spatial", tags=["数据集成·内置规划·高德路线"])

NEARBY_KIND_CATEGORIES: Dict[str, List[str]] = {
    "food": ["FOOD", "BREAKFAST"],
    "hotel": ["HOTEL"],
    "scenic": ["SCENIC"],
    "transit": [],
    "parking": [],
}

_NEARBY_NODE_TYPES = {"food": "FOOD", "hotel": "HOTEL", "transit": "TRANSIT", "parking": "PARKING", "scenic": "SCENIC"}
_NEARBY_TYPE_LABELS = {"food": "特色餐饮", "hotel": "酒店住宿", "transit": "交通站点", "parking": "停车场", "scenic": "景点"}


@router.post("/order-scenic-stops", response_model=ApiResponse[Dict[str, Any]])
async def order_scenic_stops(payload: ScenicLoopRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    catalog = {p["amap_poi_id"]: p for p in load_seed_pois() if p["category"] == "SCENIC"}
    ids = payload.poiIds
    if len(set(ids)) != len(ids) or any(identifier not in catalog for identifier in ids):
        raise HTTPException(status_code=422, detail="请选择不同的已核验景点")
    route = order_fixed_stops([catalog[identifier] for identifier in ids],
                              payload.origin.model_dump() if payload.origin else None,
                              payload.destination.model_dump() if payload.destination else None)
    return ApiResponse(data={"poiIds": [p["amap_poi_id"] for p in route]},
                       requestId=getattr(request.state, "request_id", ""))


def _to_nearby_item(row: Dict[str, Any], kind: str) -> Dict[str, Any]:
    lng = float(row.get("lng") or 0.0)
    lat = float(row.get("lat") or 0.0)
    return {
        "poiId": row.get("amap_poi_id") or f"local_{row.get('id')}",
        "name": row.get("name") or "",
        "address": row.get("address") or "武汉市",
        "location": {"lng": lng, "lat": lat},
        "distance": int(row["dist_m"]) if row.get("dist_m") is not None else None,
        "rating": float(row["rating"]) if row.get("rating") is not None else None,
        "cost": float(row["avg_cost"]) if row.get("avg_cost") is not None else None,
        "openHours": "",
        "tel": "",
        "typeLabel": _NEARBY_TYPE_LABELS.get(kind, "本地种子"),
        "typecode": "",
        "zoneCode": row.get("zone_code"),
        "nodeType": _NEARBY_NODE_TYPES.get(kind, "CUSTOM"),
        "source": "postgis",
    }


def _apply_zone_summary(assembled: Dict[str, Any]) -> None:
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


@router.post("/plan-route", response_model=ApiResponse[Dict[str, Any]])
async def plan_route(payload: PlanRouteRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    raw_pois = _use_catalog_entrances([p.model_dump() for p in payload.pois])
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
    data = await calculate_route(payload, AmapClient())
    return ApiResponse(data=data, requestId=getattr(request.state, "request_id", ""))


@router.get("/nearby", response_model=ApiResponse[Dict[str, Any]])
async def search_nearby(
    request: Request,
    lng: float = Query(..., ge=113.7, le=115.1),
    lat: float = Query(..., ge=29.9, le=31.4),
    kind: str = Query(default="food", pattern="^(food|hotel|transit|parking|scenic)$"),
    mealSlot: str = Query(default="LUNCH", pattern="^(BREAKFAST|LUNCH|DINNER)$"),
    radius: int = Query(default=1000, ge=200, le=5000),
    limit: int = Query(default=8, ge=1, le=20),
    source: str = Query(default="auto", pattern="^(auto|amap|local)$"),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    amap = AmapClient()
    items: List[Dict[str, Any]] = []
    data_source = "amap"
    fallback_reason = ""

    if source != "local" and kind != "scenic":
        items = await amap.search_nearby_kind(
            lng, lat, kind=kind, radius_m=radius, limit=limit, meal_slot=mealSlot
        )
        if not items:
            fallback_reason = amap.last_error or "AMAP_NO_RESULT"

    if not items and (source != "amap" or kind == "scenic"):
        categories = NEARBY_KIND_CATEGORIES.get(kind) or []
        if categories:
            rows = await find_nearby_by_category_postgis(
                db, lng, lat, categories, radius, limit, distance_first=kind == "scenic")
            items = [_to_nearby_item(row, kind) for row in rows]
        data_source = "postgis" if items else "empty"
    elif not items:
        data_source = "empty"

    if kind in ("food", "hotel"):
        items.sort(key=lambda i: (-(i.get("rating") or 0), i.get("distance") if i.get("distance") is not None else 10**9))
    else:
        items.sort(key=lambda i: i.get("distance") if i.get("distance") is not None else 10**9)

    return ApiResponse(
        data={
            "kind": kind,
            "mealSlot": mealSlot if kind == "food" else None,
            "radius": radius,
            "dataSource": data_source,
            "fallbackReason": fallback_reason,
            "count": len(items),
            "items": items[:limit],
        },
        requestId=getattr(request.state, "request_id", ""),
    )


@router.get("/weather", response_model=ApiResponse[Dict[str, Any]])
async def get_weather(
    request: Request,
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    adcode: str = Query(default="420100", pattern=r"^\d{6}$"),
) -> ApiResponse[Dict[str, Any]]:
    amap = AmapClient()
    data = await amap.get_weather(adcode=adcode, target_date=date)
    return ApiResponse(data=data, requestId=getattr(request.state, "request_id", ""))


@router.get("/indoor-alternatives", response_model=ApiResponse[Dict[str, Any]])
async def indoor_alternatives(
    request: Request,
    lng: float = Query(..., ge=113.7, le=115.1),
    lat: float = Query(..., ge=29.9, le=31.4),
    exclude: str = Query(default="", max_length=600, description="逗号分隔的 poiId 排除列表"),
    zoneCode: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=3, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    zone_code = zoneCode
    river_bank = ""
    if not zone_code:
        zone_code, river_bank = await detect_zone_postgis(db, lng, lat)
    excluded = [part.strip() for part in exclude.split(",") if part.strip()]
    rows = await find_indoor_replacement_postgis(
        db, lng, lat, zone_code, exclude_poi_ids=excluded, limit=limit
    )
    items = []
    for row in rows:
        item_lng, item_lat = float(row["lng"]), float(row["lat"])
        items.append(
            {
                "poiId": row.get("amap_poi_id") or f"local_{row.get('name')}",
                "name": row.get("name"),
                "address": row.get("address") or "武汉市",
                "zoneCode": row.get("zone_code"),
                "location": {"lng": item_lng, "lat": item_lat},
                "distance": int(round(haversine_km(lng, lat, item_lng, item_lat) * 1000)),
                "rating": row.get("rating"),
                "cost": row.get("avg_cost"),
                "nodeType": "SCENIC",
                "isIndoor": True,
                "source": "postgis",
            }
        )
    return ApiResponse(
        data={
            "zoneCode": zone_code,
            "riverBank": river_bank,
            "excludedCount": len(excluded),
            "count": len(items),
            "items": items,
        },
        requestId=getattr(request.state, "request_id", ""),
    )
