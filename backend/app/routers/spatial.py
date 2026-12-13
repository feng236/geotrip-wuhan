from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.spatial import AmapRouteRequest, PlanRouteRequest, ScenicLoopRequest
from app.services import nearby, routing
from app.services.pois import load_seed_pois, load_seed_templates
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.vector_map import build_wuhan_vector_geojson

router = APIRouter(prefix="/api/spatial", tags=["数据集成·内置规划·高德路线"])


@router.post("/order-scenic-stops", response_model=ApiResponse[Dict[str, Any]])
async def order_scenic_stops(payload: ScenicLoopRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    try:
        ids = routing.order_scenic_stops(payload)
    except routing.InvalidScenicSelection as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ApiResponse(data={"poiIds": ids}, requestId=getattr(request.state, "request_id", ""))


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


@router.post("/plan-route", response_model=ApiResponse[Dict[str, Any]])
async def plan_route(payload: PlanRouteRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    return ApiResponse(data=routing.plan_route(payload), requestId=getattr(request.state, "request_id", ""))


@router.post("/amap-route", response_model=ApiResponse[Dict[str, Any]])
async def amap_auto_route(payload: AmapRouteRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    data = await routing.calculate_route(payload, AmapClient())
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
    data = await nearby.search_nearby(
        db, AmapClient(), lng=lng, lat=lat, kind=kind, meal_slot=mealSlot,
        radius=radius, limit=limit, source=source,
    )
    return ApiResponse(data=data, requestId=getattr(request.state, "request_id", ""))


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
    data = await nearby.indoor_alternatives(
        db, lng=lng, lat=lat, exclude=exclude, zone_code=zoneCode, limit=limit,
    )
    return ApiResponse(data=data, requestId=getattr(request.state, "request_id", ""))
