"""全系统接口契约 Pydantic Schemas（成员 D 牵头冻结）."""

from app.schemas.ai import GenerateGuideRequest, ParsedIntent, XiaohongshuToMapRequest
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.common import ApiResponse
from app.schemas.spatial import AmapRouteRequest, PlanRouteRequest, PoiNodeInput, RouteWeights
from app.schemas.trip import SaveNodeInput, SaveTripRequest, TripSummaryDTO

__all__ = [
    "ApiResponse",
    "RegisterRequest",
    "LoginRequest",
    "TokenResponse",
    "RouteWeights",
    "PoiNodeInput",
    "PlanRouteRequest",
    "AmapRouteRequest",
    "GenerateGuideRequest",
    "XiaohongshuToMapRequest",
    "ParsedIntent",
    "SaveNodeInput",
    "SaveTripRequest",
    "TripSummaryDTO",
]
