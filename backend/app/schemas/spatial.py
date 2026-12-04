"""空间算法、高德路径与内置矢量地图接口契约（成员 A 负责）."""

from typing import List, Optional
from pydantic import BaseModel, Field


class RouteWeights(BaseModel):
    """内置路径规划四维权重配置."""

    distance: float = Field(default=0.35, ge=0.0, le=1.0)
    time: float = Field(default=0.25, ge=0.0, le=1.0)
    cost: float = Field(default=0.20, ge=0.0, le=1.0)
    preference: float = Field(default=0.20, ge=0.0, le=1.0)


class PoiNodeInput(BaseModel):
    poiId: str = ""
    name: str
    lng: float = Field(..., ge=113.7, le=115.1)
    lat: float = Field(..., ge=29.9, le=31.4)
    nodeType: str = "SCENIC"
    zoneCode: Optional[str] = None
    riverBank: Optional[str] = None
    ticketPrice: float = 0.0
    visitDurationMin: int = 90
    estimatedCost: float = 0.0
    rating: float = 4.6
    tags: List[str] = Field(default_factory=list)
    guideText: str = ""
    address: str = ""


class PlanRouteRequest(BaseModel):
    """内置多目标路径规划请求."""

    daysCount: int = Field(default=3, ge=1, le=7)
    maxBudget: float = Field(default=2000.0, ge=0.0)
    preferences: List[str] = Field(default_factory=list)
    avoidCrossRiver: bool = True
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    weights: RouteWeights = Field(default_factory=RouteWeights)
    pois: List[PoiNodeInput] = Field(..., min_length=1)


class AmapRouteRequest(BaseModel):
    """高德地图 API 自动路线规划请求（单日节点序列）."""

    dayIndex: int = Field(default=1, ge=1)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    nodes: List[PoiNodeInput] = Field(..., min_length=1)
