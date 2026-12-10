"""B 生成与 D 存档共用的规划上下文，随现有 metrics JSON 保存。"""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent_service.intent_service import StartLocation, TripDestination, DayConstraint


class FirstStop(BaseModel):
    poiId: str = ""
    name: str
    lng: float = Field(ge=113.7, le=115.1, allow_inf_nan=False)
    lat: float = Field(ge=29.9, le=31.4, allow_inf_nan=False)
    startTime: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @classmethod
    def from_node(cls, node):
        return cls(poiId=node.get("poiId", ""), name=node["name"],
                   lng=round(node["location"]["lng"], 6), lat=round(node["location"]["lat"], 6),
                   startTime=node["startTime"])


class OriginRoute(BaseModel):
    model_config = ConfigDict(extra="allow")

    mode: Literal["transit", "walking", "driving"]
    source: str
    durationMin: float = Field(ge=0, allow_inf_nan=False)
    estimatedCost: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class PlanningContext(BaseModel):
    version: Literal[1] = 1
    startDate: date
    origin: StartLocation | None = None
    transportMode: Literal["transit", "walking", "driving"]
    people: int = Field(ge=1, le=30)
    firstStop: FirstStop | None = None
    originRoute: OriginRoute | None = None
    destination: TripDestination | None = None
    dayConstraints: list[DayConstraint] = Field(default_factory=list)


def read_context(metrics: dict[str, Any]) -> PlanningContext | None:
    try:
        return PlanningContext.model_validate(metrics.get("_planningContext"))
    except ValidationError:
        # 兼容旧档及不合法的客户端元数据，不影响原有行程读取。
        return None


def read_start_date(metrics: dict[str, Any], context: PlanningContext | None) -> date | None:
    try:
        return date.fromisoformat(metrics["_startDate"])
    except (KeyError, TypeError, ValueError):
        return context.startDate if context else None
