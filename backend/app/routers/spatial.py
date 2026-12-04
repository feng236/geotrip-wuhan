"""武汉空间排程、周边缓冲区检索与专题图层路由（成员 A 负责）."""

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.spatial import OptimizeDayRequest, OptimizeTripRequest
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.recommender import DAY_COLORS
from app.spatial_engine.scheduler import plan_multi_day_trip, solve_day_tsp
from app.spatial_engine.zone_service import find_nearby_food_postgis

router = APIRouter(prefix="/api/spatial", tags=["空间排程与LBS"])


@router.post("/optimize-trip", response_model=ApiResponse[Dict[str, Any]])
async def optimize_trip(payload: OptimizeTripRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """对心愿地点池或选中 POI 执行两江三镇防跨江聚类 + 单日 TSP 排程."""
    raw_pois = [p.model_dump() for p in payload.pois]
    result = plan_multi_day_trip(
        raw_pois,
        days=payload.daysCount,
        avoid_cross_river=payload.avoidCrossRiver,
    )

    formatted_days: List[Dict[str, Any]] = []
    for day_idx, day_nodes in enumerate(result["days"], start=1):
        enriched_nodes = []
        for order, node in enumerate(day_nodes, start=1):
            lng, lat = float(node["lng"]), float(node["lat"])
            enriched_nodes.append(
                {
                    **node,
                    "sortOrder": order,
                    "location": {"lng": lng, "lat": lat},
                    "navUri": build_amap_marker_uri(lng, lat, node["name"]),
                    "bookingLinks": build_ota_booking_links(node["name"], node.get("nodeType", "SCENIC")),
                }
            )
        zones = sorted({n.get("zoneCode", "") for n in enriched_nodes if n.get("zoneCode")})
        formatted_days.append(
            {
                "dayIndex": day_idx,
                "zoneSummary": f"涵盖片区：{' / '.join(zones) or '武汉'}",
                "dayColor": DAY_COLORS[(day_idx - 1) % len(DAY_COLORS)],
                "nodes": enriched_nodes,
            }
        )

    return ApiResponse(
        data={
            "days": formatted_days,
            "optimizationMetrics": result["optimizationMetrics"],
        },
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/optimize-day", response_model=ApiResponse[Dict[str, Any]])
async def optimize_day(payload: OptimizeDayRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """重算单日节点路径折线、预计耗时或单日最优顺序."""
    from db.coord_transform import haversine_km

    nodes = [n.model_dump() for n in payload.nodes]
    n = len(nodes)
    dist_mat = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(nodes[i]["lng"], nodes[i]["lat"], nodes[j]["lng"], nodes[j]["lat"]) * 1.35
            dist_mat[i][j] = dist_mat[j][i] = d

    best_idx = solve_day_tsp(list(range(n)), dist_mat)
    speed_kmh = {"walking": 4.5, "transit": 24.0, "driving": 32.0}.get(payload.transportMode, 24.0)

    ordered = []
    for order, idx in enumerate(best_idx, start=1):
        cur = dict(nodes[idx])
        cur["sortOrder"] = order
        if order < n:
            nxt = nodes[best_idx[order]]
            dist_km = dist_mat[idx][best_idx[order]]
            cur["nextRoute"] = {
                "mode": payload.transportMode,
                "distanceMeters": int(dist_km * 1000),
                "durationMin": max(3, int(dist_km / speed_kmh * 60)),
                "polyline": f"{cur['lng']},{cur['lat']};{nxt['lng']},{nxt['lat']}",
            }
        ordered.append(cur)

    return ApiResponse(
        data={"dayIndex": payload.dayIndex, "nodes": ordered},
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
    """基于 PostGIS 1km 缓冲区查询高分餐饮/过早推荐."""
    items = await find_nearby_food_postgis(db, lng, lat, meal_slot=mealSlot, radius_m=radius, limit=5)
    return ApiResponse(
        data={"items": items},
        requestId=getattr(request.state, "request_id", ""),
    )


@router.get("/wuhan-layers", response_model=ApiResponse[Dict[str, Any]])
async def get_wuhan_layers(
    request: Request, db: AsyncSession = Depends(get_db)
) -> ApiResponse[Dict[str, Any]]:
    """返回武汉三镇边界 GeoJSON、核心地铁点位及武汉实时天气概况."""
    zone_rows = (
        await db.execute(
            text("SELECT zone_code, zone_name, river_bank, ST_AsGeoJSON(geom) AS geojson FROM wuhan_zones")
        )
    ).mappings().all()
    subway_rows = (
        await db.execute(
            text(
                "SELECT name, tags, ST_X(geom) AS lng, ST_Y(geom) AS lat "
                "FROM wuhan_pois WHERE category = 'SUBWAY'"
            )
        )
    ).mappings().all()
    weather = await AmapClient().get_weather("420100")

    return ApiResponse(
        data={
            "zones": [dict(z) for z in zone_rows],
            "subways": [dict(s) for s in subway_rows],
            "weather": weather,
        },
        requestId=getattr(request.state, "request_id", ""),
    )
