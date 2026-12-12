"""行程保存、读取、删除与多格式导出路由（成员 D 负责）."""

from math import isclose, isfinite
from datetime import timedelta
from typing import Any, Dict, List
from urllib.parse import quote
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.core.exporter import export_trip_to_svg, export_trip_to_text, export_trip_to_xlsx
from app.core.planning_context import FirstStop, read_context, read_start_date
from app.core.security import get_current_user
from app.database import get_db
from app.exceptions import BizException, ErrorCode
from app.models.trip import Trip, TripNode
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.trip import LegacyBudgetOrigin, SaveTripRequest, TripBudgetSnapshot, TripSummaryDTO
from app.spatial_engine.recommender import DAY_COLORS
from app.spatial_engine.wuhan_geo import build_zone_summary
from db.seed_helper import load_seed_pois
from db.poi_review import poi_facts
from app.agent_service.intent_service import DayConstraint

router = APIRouter(prefix="/api/trips", tags=["行程保存与多格式导出"])


async def _get_owned_trip(db: AsyncSession, trip_id: int, user_id: int) -> Trip:
    trip = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()
    if trip is None or trip.user_id != user_id:
        raise BizException(ErrorCode.BAD_REQUEST, f"行程 #{trip_id} 不存在或无访问权限")
    return trip


def _nonnegative_money(value: Any) -> float:
    try:
        amount = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return amount if isfinite(amount) and amount >= 0 else 0.0


def _build_trip_payload(trip: Trip, nodes: List[TripNode]) -> Dict[str, Any]:
    day_map: Dict[int, List[Dict[str, Any]]] = {}
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    total_cost = float(trip.estimated_cost)
    metrics = dict(trip.metrics_json or {})
    context = read_context(metrics)
    start_date = read_start_date(metrics, context)
    metrics.pop("_planningContext", None)
    metrics.pop("_startDate", None)
    if start_date:
        metrics["_startDate"] = start_date.isoformat()
    unknown_costs = metrics.pop("_unknownNodeCosts", {}) or {}
    requested_times = metrics.pop("_requestedNodeTimes", {}) or {}
    lodging_rooms = metrics.pop("_lodgingRooms", {}) or {}
    poi_catalog = {p["amap_poi_id"]: p for p in load_seed_pois()}
    raw_budget = metrics.pop("_budgetSnapshot", None)
    raw_legacy = metrics.pop("_legacyBudgetOrigin", None)
    budget_context = {}
    recorded_breakdown = None
    recorded_people = None
    try:
        if raw_budget is not None:
            budget = TripBudgetSnapshot.model_validate(raw_budget).model_dump(exclude_none=True)
            # 用户另改总预算或人数后，不能恢复与当前金额矛盾的旧人均标签。
            if budget.get("budgetBasis") == "per_person" and not isclose(
                    budget["perPersonBudget"] * budget["people"], float(trip.total_budget),
                    rel_tol=0, abs_tol=0.02):
                budget["budgetBasis"] = "total"
                budget.pop("perPersonBudget", None)
            proposed = budget.pop("breakdown")
            if isclose(sum(proposed.values()), total_cost, rel_tol=0, abs_tol=0.02):
                recorded_breakdown = proposed
                budget_context = budget
            if isinstance(raw_budget, dict) and "people" in raw_budget:
                recorded_people = budget["people"]
    except ValidationError:
        pass
    historical = recorded_breakdown is None
    missing_routes = 0
    unknown_places = []
    ordered_nodes = sorted(nodes, key=lambda x: (x.day_index, x.sort_order))

    for i, n in enumerate(ordered_nodes):
        cost = float(n.estimated_cost)
        rooms = lodging_rooms.get(f"{n.day_index}:{n.sort_order}") if n.node_type.upper() == "HOTEL" else None
        key = "food" if n.node_type.upper() in {"FOOD", "BREAKFAST"} else n.node_type.lower()
        if key in breakdown:
            breakdown[key] += max(_nonnegative_money(cost), _nonnegative_money(n.ticket_price)) * (rooms or 1)
        route = dict(n.next_route_json) if isinstance(n.next_route_json, dict) else {}
        breakdown["transport"] += _nonnegative_money(route.get("estimatedCost"))
        if i + 1 < len(ordered_nodes) and ordered_nodes[i+1].day_index == n.day_index:
            if route.get("estimatedCost") is None or (historical and not route.get("costStatus")
                                                      and not _nonnegative_money(route.get("estimatedCost"))
                                                      and route.get("mode") != "walking"):
                missing_routes += 1
                if route:
                    route.update(estimatedCost=None, costStatus="unknown", costNote="本路段费用未记录，重算后可得到新估算")
            elif route:
                route.setdefault("costStatus", "free" if route.get("mode") == "walking" and route.get("estimatedCost") == 0
                                 else "recorded")
        missing = set(unknown_costs.get(f"{n.day_index}:{n.sort_order}", []))
        if historical:
            if key == "scenic" and not _nonnegative_money(n.ticket_price):
                missing.add("ticket")
            if not _nonnegative_money(cost):
                missing.add("cost")
        if n.node_type.upper() == "DESTINATION":
            missing.clear()
        if missing:
            unknown_places.append(n.name)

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
                "requestedStartTime": requested_times.get(f"{n.day_index}:{n.sort_order}"),
                "visitDurationMin": n.visit_duration_min,
                "ticketPrice": None if "ticket" in missing else float(n.ticket_price),
                "ticketCostStatus": "unknown" if "ticket" in missing else "recorded" if historical else None,
                "estimatedCost": None if "cost" in missing else cost,
                **({"rooms": rooms} if n.node_type.upper() == "HOTEL" else {}),
                "poiFacts": poi_facts(poi_catalog[n.poi_id], today=start_date + timedelta(days=n.day_index - 1)
                                      if start_date else None) if n.poi_id in poi_catalog else
                            poi_facts({"nodeType": n.node_type}) if n.node_type.upper() == "DESTINATION" else None,
                "guideText": n.guide_text,
                "navUri": n.nav_uri or build_amap_marker_uri(float(n.lng), float(n.lat), n.name),
                "bookingLinks": n.booking_links_json or build_ota_booking_links(n.name, n.node_type),
                "nextRoute": route or None,
            }
        )

    meal_breaks = metrics.pop("_dayMealBreaks", {})
    transport_mode = metrics.pop("_transportMode", "transit")
    saved_settings = metrics.pop("_dayConstraints", None)
    constraints = [DayConstraint.model_validate(c) for c in saved_settings] if saved_settings is not None else context.dayConstraints if context else []
    day_settings = {c.dayIndex: c.model_dump(exclude_none=True) for c in constraints}
    first_mode = day_settings.get(1, {}).get("transportMode", transport_mode)
    origin_route = None
    warnings = []
    if context:
        context.dayConstraints = constraints
        first_nodes = day_map.get(1, [])
        if context.origin and first_nodes:
            try:
                first_stop = FirstStop.from_node(first_nodes[0])
            except ValidationError:
                first_stop = None
            unchanged = (first_stop is not None and context.firstStop == first_stop
                         and context.transportMode == first_mode
                         and context.people == (recorded_people or context.people)
                         and context.startDate == start_date)
            if unchanged and context.originRoute and context.originRoute.mode == first_mode:
                origin_route = context.originRoute.model_dump(mode="json")
                breakdown["transport"] += _nonnegative_money(origin_route.get("estimatedCost"))
                if origin_route.get("estimatedCost") is None:
                    missing_routes += 1
            else:
                context.originRoute = None
                missing_routes += 1
                warnings.append("起点接驳未记录或首站、时间、人数、交通方式已变化，请重算；原存档费用保留供核对。")
        elif context.origin:
            context.originRoute = None
        metrics["_planningContext"] = context.model_dump(mode="json")
    if recorded_breakdown is not None:
        breakdown = recorded_breakdown
    legacy = None
    if raw_legacy:
        try:
            legacy = LegacyBudgetOrigin.model_validate(raw_legacy).model_dump()
        except ValidationError:
            pass
    if historical and legacy is None:
        legacy = {"recordedTotal": round(total_cost, 2),
                  "recoveredSubtotal": round(sum(breakdown.values()), 2),
                  "peopleUnknown": recorded_people is None}
    if legacy is not None:
        legacy["unmatchedAmount"] = round(legacy["recordedTotal"] - legacy["recoveredSubtotal"], 2)
    days_list = [
        {
            "dayIndex": day_idx,
            "date": (start_date + timedelta(days=day_idx - 1)).isoformat() if start_date else None,
            "transportMode": day_settings.get(day_idx, {}).get("transportMode", transport_mode),
            "availableFrom": day_settings.get(day_idx, {}).get("availableFrom"),
            "availableUntil": day_settings.get(day_idx, {}).get("availableUntil"),
            "originRoute": origin_route if day_idx == 1 else None,
            "zoneSummary": build_zone_summary(day_map[day_idx]) if day_map.get(day_idx) else "暂无已确认地点",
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
        "startDate": start_date.isoformat() if start_date else None,
        "parsedIntent": {"start_date": start_date.isoformat() if start_date else None,
                         "origin": context.origin.model_dump() if context and context.origin else None,
                         "destination": context.destination.model_dump() if context and context.destination else None,
                         "day_constraints": list(day_settings.values()),
                         "people": recorded_people or (context.people if context else None),
                         "transport_mode": transport_mode},
        "warnings": warnings,
        "summaryText": trip.summary_text,
        "savedMapSvg": trip.saved_map_svg,
        "optimizationMetrics": metrics,
        "budgetSummary": {
            **budget_context,
            "totalBudget": total_budget,
            "estimatedTotalCost": round(total_cost, 2),
            "isOverBudget": total_cost > total_budget,
            "breakdown": {key: round(amount, 2) for key, amount in breakdown.items()},
            "legacyBudgetOrigin": legacy,
            "budgetSource": "legacy_nodes" if historical else "saved_snapshot",
            "unknownCostPlaces": list(dict.fromkeys(unknown_places)),
            "missingTransportLegs": missing_routes,
            "isCostComplete": not unknown_places and not missing_routes and not any(meal_breaks.values())
                              and not (legacy and legacy["unmatchedAmount"]),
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
                ticket_price=item.ticketPrice if item.ticketPrice is not None else 0,
                estimated_cost=item.estimatedCost if item.estimatedCost is not None else 0,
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
