"""武汉空间基础表与 POI 底账 ORM 定义（成员 A 负责）."""

from datetime import datetime
from typing import Any, List
from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, Boolean, DateTime, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class WuhanZone(Base):
    """武汉三镇与功能片区边界多边形表 (`wuhan_zones`)."""

    __tablename__ = "wuhan_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    zone_name: Mapped[str] = mapped_column(String(64), nullable=False)
    river_bank: Mapped[str] = mapped_column(String(16), nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False
    )


class WuhanPoi(Base):
    """武汉本地 POI 空间底账与高德缓存表 (`wuhan_pois`)."""

    __tablename__ = "wuhan_pois"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    amap_poi_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    zone_code: Mapped[str] = mapped_column(String(32), index=True, default="", nullable=False)
    tags: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    is_indoor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    avg_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    rating: Mapped[float] = mapped_column(Numeric(3, 1), default=4.5, nullable=False)
    open_hours: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    nearest_subway: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    subway_dist_m: Mapped[int] = mapped_column(Integer, default=9999, nullable=False)
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
