"""空间排程与高德 LBS 模块接口契约（成员 A 负责）."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PoiInputItem(BaseModel):
    poiId: str = ""
    name: str
    lng: float = Field(..., ge=113.7, le=115.1, description="武汉市域 GCJ-02 经度")
    lat: float = Field(..., ge=29.9, le=31.4, description="武汉市域 GCJ-02 纬度")
    nodeType: str = "SCENIC"
    zoneCode: Optional[str] = None
    riverBank: Optional[str] = None
    estimatedCost: float = 0.0
    durationMin: int = 90
    notes: str = ""


class OptimizeTripRequest(BaseModel):
    tripId: Optional[int] = None
    daysCount: int = Field(..., ge=1, le=7)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    avoidCrossRiver: bool = True
    autoMountFoodAndHotel: bool = True
    pois: List[PoiInputItem] = Field(..., min_length=1)


class OptimizeDayRequest(BaseModel):
    dayIndex: int = Field(..., ge=1)
    transportMode: str = Field(default="transit", pattern="^(transit|driving|walking)$")
    nodes: List[PoiInputItem] = Field(..., min_length=1)


class OptimizationMetrics(BaseModel):
    naiveDistanceKm: float
    optimizedDistanceKm: float
    distanceReductionPct: float
    naiveCrossRiverCount: int
    optimizedCrossRiverCount: int
    algorithm: str = "ZoneConstrainedClustering + 2Opt-TSP"


class NearbySearchResponse(BaseModel):
    items: List[Dict[str, Any]]
