"""行程保存、读取、删除与多格式导出路由（成员 D 负责）."""

from typing import Any, Dict, List
from urllib.parse import quote
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.core.exporter import export_trip_to_svg, export_trip_to_text, export_trip_to_xlsx
from app.core.security import get_current_user
from app.database import get_db
from app.exceptions import BizException, ErrorCode
from app.models.trip import Trip, TripNode
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.trip import SaveTripRequest, TripSummaryDTO
from app.spatial_engine.recommender import DAY_COLORS

router = APIRouter(prefix="/api/trips", tags=["行程保存与多格式导出"])


async def _get_owned_trip(db: AsyncSession, trip_id: int, user_id: int) -> Trip:
    trip = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()
    if trip is None or trip.user_id != user_id:
        raise BizException(ErrorCode.BAD_REQUEST, f"行程 #{trip_id} 不存在或无访问权限")
    return trip


def _build_trip_payload(trip: Trip, nodes: List[TripNode]) -> Dict[str, Any]:
    day_map: Dict[int, List[Dict[str, Any]]] = {}
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    total_cost = float(trip.estimated_cost)

    for n in sorted(nodes, key=lambda x: (x.day_index, x.sort_order)):
        cost = float(n.estimated_cost)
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
                "visitDurationMin": n.visit_duration_min,
                "ticketPrice": float(n.ticket_price),
                "estimatedCost": cost,
                "guideText": n.guide_text,
                "navUri": n.nav_uri or build_amap_marker_uri(float(n.lng), float(n.lat), n.name),
                "bookingLinks": n.booking_links_json or build_ota_booking_links(n.name, n.node_type),
                "nextRoute": n.next_route_json or None,
            }
        )

    metrics = dict(trip.metrics_json or {})
    meal_breaks = metrics.pop("_dayMealBreaks", {})
    transport_mode = metrics.pop("_transportMode", "transit")
    days_list = [
        {
            "dayIndex": day_idx,
            "zoneSummary": f"Day {day_idx} 武汉片区游览",
            "dayColor": DAY_COLORS[(day_idx - 1) % len(DAY_COLORS)],
            "nodes": day_map.get(day_idx, []),
            "mealBreaks": meal_breaks.get(str(day_idx), []),
        }
        for day_idx in range(1, trip.days_count + 1)
    ]

    total_budget = float(trip.total_budget)
    return {
        "tripId": trip.id,
        "title": trip.title,
        "city": trip.city,
        "daysCount": trip.days_count,
        "planMode": trip.plan_mode,
        "transportMode": transport_mode,
        "summaryText": trip.summary_text,
        "savedMapSvg": trip.saved_map_svg,
        "optimizationMetrics": metrics,
        "budgetSummary": {
            "totalBudget": total_budget,
            "estimatedTotalCost": round(total_cost, 2),
            "isOverBudget": total_cost > total_budget,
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
            daysCount=t.days_count,
            planMode=t.plan_mode,
            totalBudget=float(t.total_budget),
            estimatedCost=float(t.estimated_cost),
            createdAt=t.created_at.isoformat() if t.created_at else None,
        )
        for t in rows
    ]
    return ApiResponse(data=items, requestId=getattr(request.state, "request_id", ""))


@router.post("", response_model=ApiResponse[TripSummaryDTO])
async def save_trip(
    payload: SaveTripRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripSummaryDTO]:
    """一键保存当前生成的行程、节点、攻略文字与内置矢量成图到 PostgreSQL."""
    trip = Trip(
        user_id=current_user.id,
        title=payload.title,
        days_count=payload.daysCount,
        plan_mode=payload.planMode,
        total_budget=payload.totalBudget,
        estimated_cost=payload.estimatedCost,
        summary_text=payload.summaryText,
        metrics_json={**payload.metrics, "_transportMode": payload.transportMode, "_dayMealBreaks": {
            str(day): [meal.model_dump() for meal in meals]
            for day, meals in payload.dayMealBreaks.items() if 1 <= day <= payload.daysCount
        }},
        saved_map_svg=payload.savedMapSvg,
    )
    db.add(trip)
    await db.flush()

    for item in payload.nodes:
        db.add(
            TripNode(
                trip_id=trip.id,
                day_index=item.dayIndex,
                sort_order=item.sortOrder,
                node_type=item.nodeType,
                meal_slot=item.mealSlot,
                poi_id=item.poiId,
                name=item.name,
                zone_code=item.zoneCode,
                address=item.address,
                lng=item.lng,
                lat=item.lat,
                start_time=item.startTime,
                visit_duration_min=item.visitDurationMin,
                ticket_price=item.ticketPrice,
                estimated_cost=item.estimatedCost,
                guide_text=item.guideText,
                nav_uri=item.navUri or build_amap_marker_uri(item.lng, item.lat, item.name),
                booking_links_json=item.bookingLinks or build_ota_booking_links(item.name, item.nodeType),
                next_route_json=item.nextRoute,
            )
        )
    await db.flush()

    return ApiResponse(
        data=TripSummaryDTO(
            tripId=trip.id,
            title=trip.title,
            daysCount=trip.days_count,
            planMode=trip.plan_mode,
            totalBudget=float(trip.total_budget),
            estimatedCost=float(trip.estimated_cost),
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


@router.get("/{trip_id}/export")
async def export_trip_plan(
    trip_id: int,
    format: str = Query(default="xlsx", pattern="^(xlsx|txt|svg)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """导出表格 Excel (.xlsx) / 攻略文本 (.txt) / 内置矢量路线成图 (.svg)."""
    trip = await _get_owned_trip(db, trip_id, current_user.id)
    nodes = (await db.execute(select(TripNode).where(TripNode.trip_id == trip.id))).scalars().all()
    trip_data = _build_trip_payload(trip, list(nodes))

    encoded_name = quote(f"{trip.title}.{format}", safe="")
    if format == "txt":
        stream = export_trip_to_text(trip_data)
        media_type = "text/plain; charset=utf-8"
    elif format == "svg":
        stream = export_trip_to_svg(trip_data)
        media_type = "image/svg+xml"
    else:
        stream = export_trip_to_xlsx(trip_data)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    return StreamingResponse(
        stream,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )
