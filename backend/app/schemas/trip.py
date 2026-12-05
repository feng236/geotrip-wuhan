"""行程保存、读取、删除与多格式导出契约（成员 D 负责）."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class SaveNodeInput(BaseModel):
    dayIndex: int = 1
    sortOrder: int = 1
    nodeType: str = "SCENIC"
    mealSlot: str = "NONE"
    poiId: str = ""
    name: str
    zoneCode: str = ""
    address: str = ""
    lng: float
    lat: float
    startTime: str = "09:00"
    visitDurationMin: int = 90
    ticketPrice: float = 0.0
    estimatedCost: float = 0.0
    guideText: str = ""
    navUri: str = ""
    bookingLinks: List[Dict[str, str]] = Field(default_factory=list)
    nextRoute: Dict[str, Any] = Field(default_factory=dict)


class SaveTripRequest(BaseModel):
    """一键保存当前完整行程（含节点、攻略全文与矢量图）."""

    title: str = Field(..., min_length=1, max_length=128)
    daysCount: int = Field(default=3, ge=1, le=7)
    planMode: str = "spatial_algo"
    transportMode: Literal["transit", "driving", "walking"] = "transit"
    totalBudget: float = 2000.0
    estimatedCost: float = 0.0
    summaryText: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    dayMealBreaks: Dict[int, List["MealBreakInput"]] = Field(default_factory=dict)
    savedMapSvg: str = ""
    nodes: List[SaveNodeInput] = Field(default_factory=list)


class MealBreakInput(BaseModel):
    mealSlot: str
    startTime: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    durationMin: int = Field(ge=1, le=180)
    label: str = Field(max_length=80)


class TripSummaryDTO(BaseModel):
    tripId: int
    title: str
    daysCount: int
    planMode: str
    totalBudget: float
    estimatedCost: float
    createdAt: Optional[str] = None
