"""Authorize operations and map API data to persisted trip records."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.exceptions import BizException, ErrorCode
from app.models.trip import Trip, TripNode
from app.repositories import trips as repository
from app.schemas.trip import SaveTripRequest, TripSummaryDTO
from app.services.trip_payload import build_trip_payload


async def _get_owned_trip(db: AsyncSession, trip_id: int, user_id: int) -> Trip:
    trip = await repository.find_by_id(db, trip_id)
    if trip is None or trip.user_id != user_id:
        raise BizException(ErrorCode.BAD_REQUEST, f"行程 #{trip_id} 不存在或无访问权限")
    return trip


async def list_trips(db: AsyncSession, user_id: int) -> list[TripSummaryDTO]:
    rows = await repository.list_by_user(db, user_id)
    return [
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


async def save_trip(db: AsyncSession, user_id: int, payload: SaveTripRequest) -> TripSummaryDTO:
    trip = Trip(
        user_id=user_id,
        title=payload.title,
        days_count=payload.daysCount,
        plan_mode=payload.planMode,
        total_budget=payload.totalBudget,
        estimated_cost=payload.estimatedCost,
        summary_text=payload.summaryText,
        metrics_json={
            **payload.metrics,
            "_transportMode": payload.transportMode,
            "_dayConstraints": [c.model_dump(exclude_none=True) for c in payload.dayConstraints]
                               if payload.dayConstraints else (payload.metrics.get("_planningContext") or {}).get("dayConstraints", []),
            "_budgetSnapshot": payload.budgetSnapshot.model_dump(exclude_none=True) if payload.budgetSnapshot else None,
            "_legacyBudgetOrigin": payload.legacyBudgetOrigin.model_dump() if payload.legacyBudgetOrigin else None,
            "_unknownNodeCosts": {
                f"{node.dayIndex}:{node.sortOrder}": [
                    name for name, value in (("ticket", node.ticketPrice), ("cost", node.estimatedCost))
                    if value is None
                ]
                for node in payload.nodes if node.ticketPrice is None or node.estimatedCost is None
            },
            "_requestedNodeTimes": {
                f"{node.dayIndex}:{node.sortOrder}": node.requestedStartTime
                for node in payload.nodes if node.requestedStartTime
            },
            "_lodgingRooms": {
                f"{node.dayIndex}:{node.sortOrder}": node.rooms
                for node in payload.nodes if node.nodeType.upper() == "HOTEL" and node.rooms is not None
            },
            "_dayMealBreaks": {
                str(day): [meal.model_dump() for meal in meals]
                for day, meals in payload.dayMealBreaks.items() if 1 <= day <= payload.daysCount
            },
        },
        saved_map_svg=payload.savedMapSvg,
    )
    nodes = [
        TripNode(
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
            ticket_price=item.ticketPrice if item.ticketPrice is not None else 0,
            estimated_cost=item.estimatedCost if item.estimatedCost is not None else 0,
            guide_text=item.guideText,
            nav_uri=item.navUri or build_amap_marker_uri(item.lng, item.lat, item.name),
            booking_links_json=item.bookingLinks or build_ota_booking_links(item.name, item.nodeType),
            next_route_json=item.nextRoute,
        )
        for item in payload.nodes
    ]
    await repository.insert(db, trip, nodes)
    return TripSummaryDTO(
        tripId=trip.id,
        title=trip.title,
        daysCount=trip.days_count,
        planMode=trip.plan_mode,
        totalBudget=float(trip.total_budget),
        estimatedCost=float(trip.estimated_cost),
    )


async def load_trip(db: AsyncSession, trip_id: int, user_id: int) -> dict:
    trip = await _get_owned_trip(db, trip_id, user_id)
    nodes = await repository.list_nodes(db, trip.id)
    return build_trip_payload(trip, nodes)


async def delete_trip(db: AsyncSession, trip_id: int, user_id: int) -> None:
    trip = await _get_owned_trip(db, trip_id, user_id)
    await repository.delete(db, trip)
