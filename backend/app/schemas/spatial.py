"""空间算法、高德路径与内置矢量地图接口契约（成员 A 负责）."""

from typing import List, Optional
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class RouteWeights(BaseModel):
    """内置路径规划四维权重配置."""

    distance: float = Field(default=0.35, ge=0.0, le=1.0)
    time: float = Field(default=0.25, ge=0.0, le=1.0)
    cost: float = Field(default=0.20, ge=0.0, le=1.0)
    preference: float = Field(default=0.20, ge=0.0, le=1.0)


class PoiNodeInput(BaseModel):
    """候选空间节点入参.

    同时兼容两种命名：接口契约的驼峰（ticketPrice）与
    `/api/spatial/vector-map` 原样返回的下划线结构（ticket_price），
    避免前端把地图点位直接回传到 /plan-route 时门票、时长、分类被静默丢弃。
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    poiId: str = Field(default="", validation_alias=AliasChoices("poiId", "poi_id", "amap_poi_id"))
    name: str
    lng: float = Field(..., ge=113.7, le=115.1)
    lat: float = Field(..., ge=29.9, le=31.4)
    nodeType: str = Field(default="SCENIC", validation_alias=AliasChoices("nodeType", "category"))
    zoneCode: Optional[str] = Field(default=None, validation_alias=AliasChoices("zoneCode", "zone_code"))
    riverBank: Optional[str] = Field(default=None, validation_alias=AliasChoices("riverBank", "river_bank"))
    ticketPrice: float = Field(default=0.0, validation_alias=AliasChoices("ticketPrice", "ticket_price"))
    visitDurationMin: int = Field(
        default=90, validation_alias=AliasChoices("visitDurationMin", "visit_duration_min")
    )
    estimatedCost: float = Field(
        default=0.0, validation_alias=AliasChoices("estimatedCost", "avg_cost")
    )
    rating: float = 4.6
    tags: List[str] = Field(default_factory=list)
    guideText: str = Field(default="", validation_alias=AliasChoices("guideText", "guide_text"))
    address: str = ""


class PlanRouteRequest(BaseModel):
    """内置多目标路径规划请求."""

    daysCount: int = Field(default=3, ge=1, le=7)
    maxBudget: float = Field(default=2000.0, ge=0.0)
    maxDailyVisitMin: int = Field(default=540, ge=180, le=720)
    preferences: List[str] = Field(default_factory=list)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    weights: RouteWeights = Field(default_factory=RouteWeights)
    pois: List[PoiNodeInput] = Field(..., min_length=1)


class ScenicLoopRequest(BaseModel):
    poiIds: List[str] = Field(min_length=2, max_length=8)
    origin: Optional[PoiNodeInput] = None
    destination: Optional[PoiNodeInput] = None


class AmapRouteRequest(BaseModel):
    """高德地图 API 自动路线规划请求（单日节点序列）."""

    dayIndex: int = Field(default=1, ge=1)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    people: int = Field(default=1, ge=1, le=30)
    nodes: List[PoiNodeInput] = Field(..., min_length=1)
