"""行程单、节点拖拽与心愿池接口契约（成员 C 负责）."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LocationPoint(BaseModel):
    lng: float
    lat: float


class BookingLinkItem(BaseModel):
    platform: str
    url: str


class NextRouteInfo(BaseModel):
    mode: str = "transit"
    distanceMeters: int = 0
    durationMin: int = 0
    polyline: str = ""


class TripNodeDTO(BaseModel):
    nodeId: int
    sortOrder: int
    nodeType: str
    mealSlot: str = "NONE"
    poiId: str = ""
    name: str
    zoneCode: str = ""
    address: str = ""
    location: LocationPoint
    startTime: str = "09:00"
    durationMin: int = 90
    estimatedCost: float = 0.0
    bookingStatus: int = 0
    navUri: str = ""
    bookingLinks: List[BookingLinkItem] = Field(default_factory=list)
    notes: str = ""
    nextRoute: Optional[NextRouteInfo] = None


class DayScheduleDTO(BaseModel):
    dayIndex: int
    zoneSummary: str = ""
    weatherHint: str = ""
    dayColor: str = "#1890FF"
    nodes: List[TripNodeDTO] = Field(default_factory=list)


class ReorderNodeItem(BaseModel):
    nodeId: int
    sortOrder: int
    startTime: str = "09:00"
    durationMin: int = 90
    bookingStatus: int = 0
    notes: str = ""


class ReorderNodesRequest(BaseModel):
    dayIndex: int = Field(..., ge=1)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    nodes: List[ReorderNodeItem]


class CreateTripRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    daysCount: int = Field(default=3, ge=1, le=7)
    totalBudget: float = Field(default=2000.0, ge=0.0)


class WishPoolItemCreate(BaseModel):
    poiId: str = ""
    name: str
    nodeType: str = "SCENIC"
    zoneCode: str = ""
    lng: float
    lat: float
    source: str = "MANUAL"


class TripSummaryDTO(BaseModel):
    tripId: int
    title: str
    city: str = "武汉"
    daysCount: int
    totalBudget: float
    estimatedCost: float
    metrics: Dict[str, Any] = Field(default_factory=dict)
