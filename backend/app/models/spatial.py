"""武汉三镇边界面、景点空间节点与攻略模板 ORM 定义（成员 A 负责）."""

from datetime import datetime
from typing import Any, List
from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, Boolean, DateTime, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class WuhanZone(Base):
    """武汉三镇与功能片区边界表 (`wuhan_zones`)."""

    __tablename__ = "wuhan_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    zone_name: Mapped[str] = mapped_column(String(64), nullable=False)
    river_bank: Mapped[str] = mapped_column(String(16), nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False
    )


class WuhanPoi(Base):
    """武汉景点/餐饮/酒店空间节点表 (`wuhan_pois`)."""

    __tablename__ = "wuhan_pois"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    amap_poi_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    zone_code: Mapped[str] = mapped_column(String(32), index=True, default="", nullable=False)
    tags: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    source_platforms: Mapped[List[str]] = mapped_column(JSONB, default=lambda: ["高德"], nullable=False)
    ticket_price: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    visit_duration_min: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    guide_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    avg_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    rating: Mapped[float] = mapped_column(Numeric(3, 1), default=4.5, nullable=False)
    is_indoor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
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


class GuideTemplate(Base):
    """武汉攻略模板表 (`guide_templates`)."""

    __tablename__ = "guide_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    days_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    target_audience: Mapped[str] = mapped_column(String(64), default="通用", nullable=False)
    template_text: Mapped[str] = mapped_column(Text, nullable=False)
    poi_ids_json: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
