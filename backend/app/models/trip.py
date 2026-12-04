"""行程主表与行程节点表 ORM 定义（成员 D 负责）."""

from datetime import datetime
from typing import Any, Dict, List
from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, Numeric, String, Text, func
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
    plan_mode: Mapped[str] = mapped_column(String(32), default="spatial_algo", nullable=False)
    total_budget: Mapped[float] = mapped_column(Numeric(10, 2), default=2000.0, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    saved_map_svg: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    nodes: Mapped[List["TripNode"]] = relationship(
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
    visit_duration_min: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    ticket_price: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    guide_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    nav_uri: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    booking_links_json: Mapped[List[Dict[str, str]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    next_route_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    trip: Mapped["Trip"] = relationship(back_populates="nodes")
