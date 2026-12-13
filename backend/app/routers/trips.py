from typing import Any, Dict, List
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exporter import export_trip_to_svg, export_trip_to_text, export_trip_to_xlsx
from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.trip import SaveTripRequest, TripSummaryDTO
from app.services import trips
from app.services.trip_payload import build_trip_payload as _build_trip_payload

router = APIRouter(prefix="/api/trips", tags=["行程保存与多格式导出"])


@router.get("", response_model=ApiResponse[List[TripSummaryDTO]])
async def list_trips(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[TripSummaryDTO]]:
    items = await trips.list_trips(db, current_user.id)
    return ApiResponse(data=items, requestId=getattr(request.state, "request_id", ""))


@router.post("", response_model=ApiResponse[TripSummaryDTO])
async def save_trip(
    payload: SaveTripRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripSummaryDTO]:
    item = await trips.save_trip(db, current_user.id, payload)
    return ApiResponse(data=item, requestId=getattr(request.state, "request_id", ""))


@router.get("/{trip_id}", response_model=ApiResponse[Dict[str, Any]])
async def get_trip_detail(
    trip_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, Any]]:
    data = await trips.load_trip(db, trip_id, current_user.id)
    return ApiResponse(data=data, requestId=getattr(request.state, "request_id", ""))


@router.delete("/{trip_id}", response_model=ApiResponse[Dict[str, bool]])
async def delete_trip(
    trip_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, bool]]:
    await trips.delete_trip(db, trip_id, current_user.id)
    return ApiResponse(data={"deleted": True}, requestId=getattr(request.state, "request_id", ""))


@router.get("/{trip_id}/export")
async def export_trip_plan(
    trip_id: int,
    format: str = Query(default="xlsx", pattern="^(xlsx|txt|svg)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    trip_data = await trips.load_trip(db, trip_id, current_user.id)

    encoded_name = quote(f"{trip_data['title']}.{format}", safe="")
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
