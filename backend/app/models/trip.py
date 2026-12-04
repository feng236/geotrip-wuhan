"""行程主表、节点表与心愿地点池 ORM 定义（成员 C 负责）."""

from datetime import datetime
from typing import Any, Dict, List
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Trip(Base):
    """行程主表 (`trips`)."""

    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[str] = mapped_column(String(32), default="武汉", nullable=False)
    days_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_budget: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    preferences_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    nodes: Mapped[List["TripNode"]] = relationship(
        back_populates="trip", cascade="all, delete-orphan"
    )
    wish_items: Mapped[List["WishPool"]] = relationship(
        back_populates="trip", cascade="all, delete-orphan"
    )


class TripNode(Base):
    """行程节点表 (`trip_nodes`)."""

    __tablename__ = "trip_nodes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    node_type: Mapped[str] = mapped_column(String(24), nullable=False)
    meal_slot: Mapped[str] = mapped_column(String(24), default="NONE", nullable=False)
    poi_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    zone_code: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    lng: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    lat: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    start_time: Mapped[str] = mapped_column(String(16), default="09:00", nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    booking_status: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    nav_uri: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    booking_links_json: Mapped[List[Dict[str, str]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    next_route_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    trip: Mapped["Trip"] = relationship(back_populates="nodes")


class WishPool(Base):
    """心愿地点池表 (`wish_pool`)."""

    __tablename__ = "wish_pool"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    poi_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    node_type: Mapped[str] = mapped_column(String(24), default="SCENIC", nullable=False)
    zone_code: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    lng: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    lat: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="MANUAL", nullable=False)
    is_scheduled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    trip: Mapped["Trip"] = relationship(back_populates="wish_items")
