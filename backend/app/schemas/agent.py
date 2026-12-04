"""AI 智能体与游记抽取接口契约（成员 B 负责）."""

from typing import List, Optional
from pydantic import BaseModel, Field


class GenerateTripRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=1000)
    startDate: Optional[str] = None
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    avoidCrossRiver: bool = True


class AgentChatRequest(BaseModel):
    tripId: int
    message: str = Field(..., min_length=1, max_length=1000)
    currentDayFocus: Optional[int] = None


class ExtractPoisRequest(BaseModel):
    tripId: Optional[int] = None
    rawText: str = Field(..., min_length=5, max_length=8000)


class ParsedIntent(BaseModel):
    """AI 意图解析标准结构化输出，通过 Pydantic 强约束防字段缺失."""

    city: str = "武汉"
    days: int = Field(default=3, ge=1, le=7)
    budget: float = Field(default=2000.0, ge=0.0)
    companion: str = "general"
    pace: str = "relaxed"
    avoid_cross_river: bool = True
    prefer_indoor_on_rain: bool = True
    must_visit_keywords: List[str] = Field(default_factory=list)
    food_preferences: List[str] = Field(default_factory=list)
    hotel_level: str = "comfort"
    transport_mode: str = "transit"
