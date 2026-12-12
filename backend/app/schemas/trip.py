"""行程保存、读取、删除与多格式导出契约（成员 D 负责）."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from app.agent_service.intent_service import DayConstraint


class SaveNodeInput(BaseModel):
    dayIndex: int = 1
    sortOrder: int = 1
    nodeType: str = "SCENIC"
    mealSlot: str = "NONE"
    poiId: str = ""
    name: str
    zoneCode: str = ""
    address: str = ""
    lng: float = Field(ge=113.7, le=115.1)
    lat: float = Field(ge=29.9, le=31.4)
    startTime: str = "09:00"
    requestedStartTime: Optional[str] = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    visitDurationMin: int = 90
    ticketPrice: float | None = 0.0
    estimatedCost: float | None = 0.0
    rooms: int | None = Field(default=None, ge=1, le=30)
    guideText: str = ""
    navUri: str = ""
    bookingLinks: List[Dict[str, str]] = Field(default_factory=list)
    nextRoute: Dict[str, Any] = Field(default_factory=dict)


class TripBudgetBreakdown(BaseModel):
    scenic: float = Field(default=0, ge=0, allow_inf_nan=False)
    food: float = Field(default=0, ge=0, allow_inf_nan=False)
    hotel: float = Field(default=0, ge=0, allow_inf_nan=False)
    transport: float = Field(default=0, ge=0, allow_inf_nan=False)


class TripBudgetSnapshot(BaseModel):
    breakdown: TripBudgetBreakdown
    people: int = Field(default=1, ge=1)
    hotelCostOutsideBudget: float = Field(default=0, ge=0, allow_inf_nan=False)
    budgetIncludesHotel: bool | None = None
    budgetBasis: Literal["total", "per_person"] | None = None
    perPersonBudget: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    budgetProvided: bool | None = None

    @model_validator(mode="after")
    def validate_budget_basis(self):
        if self.budgetBasis == "per_person" and self.perPersonBudget is None:
            raise ValueError("人均预算口径必须同时记录人均金额")
        if self.budgetBasis == "total":
            self.perPersonBudget = None
        return self


class LegacyBudgetOrigin(BaseModel):
    recordedTotal: float = Field(ge=0, allow_inf_nan=False)
    recoveredSubtotal: float = Field(ge=0, allow_inf_nan=False)
    peopleUnknown: bool = True


class SaveTripRequest(BaseModel):
    """一键保存当前完整行程（含节点、攻略全文与矢量图）."""

    title: str = Field(..., min_length=1, max_length=128)
    daysCount: int = Field(default=3, ge=1, le=7)
    planMode: str = "spatial_algo"
    transportMode: Literal["transit", "driving", "walking"] = "transit"
    totalBudget: float = 2000.0
    estimatedCost: float = 0.0
    budgetSnapshot: Optional[TripBudgetSnapshot] = None
    legacyBudgetOrigin: Optional[LegacyBudgetOrigin] = None
    summaryText: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    dayConstraints: List[DayConstraint] = Field(default_factory=list)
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
