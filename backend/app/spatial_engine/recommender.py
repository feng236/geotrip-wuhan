"""时段感知顺路餐饮挂载与地理重心酒店推荐器（成员 A 负责）."""

from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links
from app.spatial_engine.zone_service import find_centroid_hotels_postgis, find_nearby_food_postgis

DAY_COLORS = ["#1890FF", "#52C41A", "#FA8C16", "#722ED1", "#EB2F96", "#13C2C2", "#F5222D"]


def _format_time(minutes_from_midnight: int) -> str:
    hh = (minutes_from_midnight // 60) % 24
    mm = minutes_from_midnight % 60
    return f"{hh:02d}:{mm:02d}"


async def mount_meals_for_day(
    db: Optional[AsyncSession],
    day_nodes: List[Dict[str, Any]],
    include_breakfast: bool = True,
) -> List[Dict[str, Any]]:
    """围绕单日景点时间线，在 08:00 挂载武汉过早、在 12:00/18:00 挂载 1km 缓冲顺路餐饮."""
    if not day_nodes:
        return []

    timeline: List[Dict[str, Any]] = []
    current_min = 9 * 60  # 09:00 开始游览

    if include_breakfast and db is not None:
        first = day_nodes[0]
        breakfasts = await find_nearby_food_postgis(
            db, first["lng"], first["lat"], meal_slot="BREAKFAST", radius_m=1500, limit=1
        )
        if breakfasts:
            bf = breakfasts[0]
            timeline.append(
                {
                    "nodeType": "FOOD",
                    "mealSlot": "BREAKFAST",
                    "poiId": bf["amap_poi_id"] or "",
                    "name": bf["name"],
                    "zoneCode": bf["zone_code"],
                    "address": bf["address"],
                    "lng": float(bf["lng"]),
                    "lat": float(bf["lat"]),
                    "startTime": "08:00",
                    "durationMin": 45,
                    "estimatedCost": float(bf["avg_cost"]),
                    "notes": "武汉过早时段优先推荐",
                }
            )
            current_min = 9 * 60

    lunch_mounted = False
    for idx, node in enumerate(day_nodes):
        item = dict(node)
        item.setdefault("mealSlot", "NONE")
        item["startTime"] = _format_time(current_min)
        duration = int(item.get("durationMin") or 90)
        timeline.append(item)
        current_min += duration + 25  # 预留约 25 分钟市内通勤

        if not lunch_mounted and current_min >= 11 * 60 + 30 and db is not None:
            lunches = await find_nearby_food_postgis(
                db, item["lng"], item["lat"], meal_slot="LUNCH", radius_m=1000, limit=1
            )
            if lunches:
                ln = lunches[0]
                timeline.append(
                    {
                        "nodeType": "FOOD",
                        "mealSlot": "LUNCH",
                        "poiId": ln["amap_poi_id"] or "",
                        "name": ln["name"],
                        "zoneCode": ln["zone_code"],
                        "address": ln["address"],
                        "lng": float(ln["lng"]),
                        "lat": float(ln["lat"]),
                        "startTime": _format_time(current_min),
                        "durationMin": 60,
                        "estimatedCost": float(ln["avg_cost"]),
                        "notes": f"距上一站约 {ln['dist_m']} m（1km 缓冲区高分顺路餐厅）",
                    }
                )
                current_min += 75
            lunch_mounted = True

    # 统一补全高德 URI 与 OTA 订票深链
    for order, node in enumerate(timeline, start=1):
        node["sortOrder"] = order
        node["navUri"] = build_amap_marker_uri(float(node["lng"]), float(node["lat"]), node["name"])
        node["bookingLinks"] = build_ota_booking_links(node["name"], node.get("nodeType", "SCENIC"))

    return timeline


async def recommend_trip_hotel(
    db: AsyncSession, trip_id: int, max_hotel_price: float = 500.0
) -> Optional[Dict[str, Any]]:
    """基于 PostGIS 景点地理重心推荐距地铁 <= 600m 的住宿酒店."""
    hotels = await find_centroid_hotels_postgis(db, trip_id, max_hotel_price=max_hotel_price, limit=1)
    if not hotels:
        return None
    h = hotels[0]
    lng, lat = float(h["lng"]), float(h["lat"])
    return {
        "name": h["name"],
        "zoneCode": h["zone_code"],
        "address": h["address"],
        "location": {"lng": lng, "lat": lat},
        "nearestSubway": h["nearest_subway"],
        "subwayDistMeters": h["subway_dist_m"],
        "estimatedCostPerNight": float(h["avg_cost"]),
        "navUri": build_amap_marker_uri(lng, lat, h["name"]),
        "bookingLinks": build_ota_booking_links(h["name"], node_type="HOTEL"),
    }
