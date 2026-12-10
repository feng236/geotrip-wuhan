"""AI 一句话生成攻略（双模式）与小红书文案成图接口契约（成员 B 负责）."""

from typing import List, Literal
from datetime import date
from pydantic import BaseModel, Field

from app.schemas.spatial import RouteWeights
from app.agent_service.intent_service import StartLocation, TripDestination, DayConstraint


class GenerateGuideRequest(BaseModel):
    """AI 一句话生成游玩攻略请求."""

    prompt: str = Field(..., min_length=2, max_length=1000)
    planMode: Literal["ai_direct", "spatial_algo"] = "spatial_algo"
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    totalBudget: float | None = Field(default=None, ge=0, le=99999999.99, allow_inf_nan=False)
    people: int | None = Field(default=None, ge=1, le=30)
    avoidCrossRiver: bool = False
    startDate: date | None = None
    origin: StartLocation | None = None
    destination: TripDestination | None = None
    dayConstraints: list[DayConstraint] | None = None
    weights: RouteWeights = Field(default_factory=RouteWeights)


class XiaohongshuToMapRequest(BaseModel):
    """小红书/游记文案成图请求."""

    rawText: str = Field(..., min_length=4, max_length=8000)
    daysCount: int = Field(default=2, ge=1, le=7)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    totalBudget: float | None = Field(default=None, ge=0, le=99999999.99, allow_inf_nan=False)
    people: int | None = Field(default=None, ge=1, le=30)
    startDate: date | None = None
    origin: StartLocation | None = None
    destination: TripDestination | None = None
    dayConstraints: list[DayConstraint] | None = None


class ParsedIntent(BaseModel):
    """大模型结构化需求解析中间格式."""

    days: int = Field(default=3, ge=1, le=7)
    budget: float = Field(default=2000.0, ge=0.0)
    preferences: List[str] = Field(default_factory=list)
    avoid_cross_river: bool = False
    must_visit_keywords: List[str] = Field(default_factory=list)
    food_preferences: List[str] = Field(default_factory=list)
    transport_mode: str = "transit"
