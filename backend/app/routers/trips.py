"""行程管理、节点拖拽排序、心愿地点池与计划表导出路由（成员 C 负责）."""

from typing import Any, Dict, List
from urllib.parse import quote
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.core.exporter_excel import export_trip_to_excel
from app.core.exporter_pdf import export_trip_to_pdf
from app.core.security import get_current_user
from app.database import get_db
from app.exceptions import BizException, ErrorCode
from app.models.trip import Trip, TripNode, WishPool
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.trip import CreateTripRequest, ReorderNodesRequest, TripSummaryDTO, WishPoolItemCreate
from app.spatial_engine.recommender import DAY_COLORS
from app.spatial_engine.zone_service import infer_wuhan_zone_fallback

router = APIRouter(prefix="/api/trips", tags=["行程管理与导出"])


async def _get_owned_trip(db: AsyncSession, trip_id: int, user_id: int) -> Trip:
    trip = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()
    if trip is None or trip.user_id != user_id:
        raise BizException(ErrorCode.BAD_REQUEST, f"行程 #{trip_id} 不存在或无访问权限")
    return trip


def _build_trip_payload(trip: Trip, nodes: List[TripNode]) -> Dict[str, Any]:
    day_map: Dict[int, List[Dict[str, Any]]] = {}
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    total_cost = 0.0

    for n in sorted(nodes, key=lambda x: (x.day_index, x.sort_order)):
        cost = float(n.estimated_cost)
        total_cost += cost
        key = n.node_type.lower()
        if key in breakdown:
            breakdown[key] += cost

        day_map.setdefault(n.day_index, []).append(
            {
                "nodeId": n.id,
                "sortOrder": n.sort_order,
                "nodeType": n.node_type,
                "mealSlot": n.meal_slot,
                "poiId": n.poi_id,
                "name": n.name,
                "zoneCode": n.zone_code,
                "address": n.address,
                "location": {"lng": float(n.lng), "lat": float(n.lat)},
                "startTime": n.start_time,
                "durationMin": n.duration_min,
                "estimatedCost": cost,
                "bookingStatus": n.booking_status,
                "navUri": n.nav_uri or build_amap_marker_uri(float(n.lng), float(n.lat), n.name),
                "bookingLinks": n.booking_links_json or build_ota_booking_links(n.name, n.node_type),
                "notes": n.notes,
                "nextRoute": n.next_route_json or None,
            }
        )

    days_list = []
    for day_idx in sorted(day_map.keys()):
        days_list.append(
            {
                "dayIndex": day_idx,
                "zoneSummary": f"Day {day_idx} 武汉片区游览",
                "weatherHint": "武汉多云，出行舒适",
                "dayColor": DAY_COLORS[(day_idx - 1) % len(DAY_COLORS)],
                "nodes": day_map[day_idx],
            }
        )

    total_budget = float(trip.total_budget)
    return {
        "tripId": trip.id,
        "title": trip.title,
        "city": trip.city,
        "daysCount": trip.days_count,
        "optimizationMetrics": trip.metrics_json or {},
        "budgetSummary": {
            "totalBudget": total_budget,
            "estimatedTotalCost": round(total_cost, 2),
            "isOverBudget": total_budget > 0 and total_cost > total_budget,
            "breakdown": breakdown,
        },
        "days": days_list,
    }


@router.get("", response_model=ApiResponse[List[TripSummaryDTO]])
async def list_trips(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[TripSummaryDTO]]:
    rows = (
        await db.execute(select(Trip).where(Trip.user_id == current_user.id).order_by(Trip.id.desc()))
    ).scalars().all()
    items = [
        TripSummaryDTO(
            tripId=t.id,
            title=t.title,
            city=t.city,
            daysCount=t.days_count,
            totalBudget=float(t.total_budget),
            estimatedCost=float(t.estimated_cost),
            metrics=t.metrics_json,
        )
        for t in rows
    ]
    return ApiResponse(data=items, requestId=getattr(request.state, "request_id", ""))


@router.post("", response_model=ApiResponse[TripSummaryDTO])
async def create_trip(
    payload: CreateTripRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripSummaryDTO]:
    trip = Trip(
        user_id=current_user.id,
        title=payload.title,
        days_count=payload.daysCount,
        total_budget=payload.totalBudget,
    )
    db.add(trip)
    await db.flush()
    return ApiResponse(
        data=TripSummaryDTO(
            tripId=trip.id,
            title=trip.title,
            city=trip.city,
            daysCount=trip.days_count,
            totalBudget=float(trip.total_budget),
            estimatedCost=0.0,
            metrics={},
        ),
        requestId=getattr(request.state, "request_id", ""),
    )


@router.get("/{trip_id}", response_model=ApiResponse[Dict[str, Any]])
async def get_trip_detail(
    trip_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    trip = await _get_owned_trip(db, trip_id, current_user.id)
    nodes = (await db.execute(select(TripNode).where(TripNode.trip_id == trip.id))).scalars().all()
    return ApiResponse(
        data=_build_trip_payload(trip, list(nodes)),
        requestId=getattr(request.state, "request_id", ""),
    )


@router.delete("/{trip_id}", response_model=ApiResponse[Dict[str, bool]])
async def delete_trip(
    trip_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, bool]]:
    trip = await _get_owned_trip(db, trip_id, current_user.id)
    await db.delete(trip)
    return ApiResponse(data={"deleted": True}, requestId=getattr(request.state, "request_id", ""))


@router.put("/{trip_id}/nodes/reorder", response_model=ApiResponse[Dict[str, Any]])
async def reorder_nodes(
    trip_id: int,
    payload: ReorderNodesRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    trip = await _get_owned_trip(db, trip_id, current_user.id)
    nodes = (
        await db.execute(
            select(TripNode).where(TripNode.trip_id == trip.id, TripNode.day_index == payload.dayIndex)
        )
    ).scalars().all()
    node_map = {n.id: n for n in nodes}

    for item in payload.nodes:
        node = node_map.get(item.nodeId)
        if node:
            node.sort_order = item.sortOrder
            node.start_time = item.startTime
            node.duration_min = item.durationMin
            node.booking_status = item.bookingStatus
            node.notes = item.notes

    # TODO(成员 A/C 联调): 调用 spatial_engine 重算该日相邻节点 next_route_json
    all_nodes = (await db.execute(select(TripNode).where(TripNode.trip_id == trip.id))).scalars().all()
    return ApiResponse(
        data=_build_trip_payload(trip, list(all_nodes)),
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/{trip_id}/wish-pool", response_model=ApiResponse[Dict[str, Any]])
async def add_wish_pool_item(
    trip_id: int,
    payload: WishPoolItemCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    await _get_owned_trip(db, trip_id, current_user.id)
    zone_code = payload.zoneCode or infer_wuhan_zone_fallback(payload.lng, payload.lat)[0]
    item = WishPool(
        trip_id=trip_id,
        poi_id=payload.poiId,
        name=payload.name,
        node_type=payload.nodeType,
        zone_code=zone_code,
        lng=payload.lng,
        lat=payload.lat,
        source=payload.source,
    )
    db.add(item)
    await db.flush()
    return ApiResponse(
        data={"wishId": item.id, "zoneCode": zone_code},
        requestId=getattr(request.state, "request_id", ""),
    )


@router.delete("/{trip_id}/wish-pool/{wish_id}", response_model=ApiResponse[Dict[str, bool]])
async def remove_wish_pool_item(
    trip_id: int,
    wish_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, bool]]:
    await _get_owned_trip(db, trip_id, current_user.id)
    await db.execute(delete(WishPool).where(WishPool.id == wish_id, WishPool.trip_id == trip_id))
    return ApiResponse(data={"deleted": True}, requestId=getattr(request.state, "request_id", ""))


@router.get("/{trip_id}/export")
async def export_trip_plan(
    trip_id: int,
    format: str = Query(default="xlsx", pattern="^(pdf|xlsx)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    trip = await _get_owned_trip(db, trip_id, current_user.id)
    nodes = (await db.execute(select(TripNode).where(TripNode.trip_id == trip.id))).scalars().all()
    trip_data = _build_trip_payload(trip, list(nodes))

    encoded_name = quote(f"{trip.title}.{format}", safe="")
    if format == "pdf":
        stream = export_trip_to_pdf(trip_data)
        media_type = "application/pdf"
    else:
        stream = export_trip_to_excel(trip_data)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    return StreamingResponse(
        stream,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )
