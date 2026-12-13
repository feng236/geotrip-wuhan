"""Combine nearby results from Amap and PostGIS and select indoor alternatives."""
from typing import Any, Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.coord_transform import haversine_km
from app.spatial_engine.zone_service import (
    detect_zone_postgis,
    find_indoor_replacement_postgis,
    find_nearby_by_category_postgis,
)

NEARBY_KIND_CATEGORIES: Dict[str, List[str]] = {
    "food": ["FOOD", "BREAKFAST"],
    "hotel": ["HOTEL"],
    "scenic": ["SCENIC"],
    "transit": [],
    "parking": [],
}

_NEARBY_NODE_TYPES = {"food": "FOOD", "hotel": "HOTEL", "transit": "TRANSIT", "parking": "PARKING", "scenic": "SCENIC"}
_NEARBY_TYPE_LABELS = {"food": "特色餐饮", "hotel": "酒店住宿", "transit": "交通站点", "parking": "停车场", "scenic": "景点"}


def to_nearby_item(row: Dict[str, Any], kind: str) -> Dict[str, Any]:
    lng = float(row.get("lng") or 0.0)
    lat = float(row.get("lat") or 0.0)
    return {
        "poiId": row.get("amap_poi_id") or f"local_{row.get('id')}",
        "name": row.get("name") or "",
        "address": row.get("address") or "武汉市",
        "location": {"lng": lng, "lat": lat},
        "distance": int(row["dist_m"]) if row.get("dist_m") is not None else None,
        "rating": float(row["rating"]) if row.get("rating") is not None else None,
        "cost": float(row["avg_cost"]) if row.get("avg_cost") is not None else None,
        "openHours": "",
        "tel": "",
        "typeLabel": _NEARBY_TYPE_LABELS.get(kind, "本地种子"),
        "typecode": "",
        "zoneCode": row.get("zone_code"),
        "nodeType": _NEARBY_NODE_TYPES.get(kind, "CUSTOM"),
        "source": "postgis",
    }


async def search_nearby(
    db: AsyncSession, amap: AmapClient, *, lng: float, lat: float, kind: str,
    meal_slot: str, radius: int, limit: int, source: str,
) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    data_source = "amap"
    fallback_reason = ""

    if source != "local" and kind != "scenic":
        items = await amap.search_nearby_kind(
            lng, lat, kind=kind, radius_m=radius, limit=limit, meal_slot=meal_slot
        )
        if not items:
            fallback_reason = amap.last_error or "AMAP_NO_RESULT"

    if not items and (source != "amap" or kind == "scenic"):
        categories = NEARBY_KIND_CATEGORIES.get(kind) or []
        if categories:
            rows = await find_nearby_by_category_postgis(
                db, lng, lat, categories, radius, limit, distance_first=kind == "scenic")
            items = [to_nearby_item(row, kind) for row in rows]
        data_source = "postgis" if items else "empty"
    elif not items:
        data_source = "empty"

    if kind in ("food", "hotel"):
        items.sort(key=lambda i: (-(i.get("rating") or 0), i.get("distance") if i.get("distance") is not None else 10**9))
    else:
        items.sort(key=lambda i: i.get("distance") if i.get("distance") is not None else 10**9)

    return {
        "kind": kind,
        "mealSlot": meal_slot if kind == "food" else None,
        "radius": radius,
        "dataSource": data_source,
        "fallbackReason": fallback_reason,
        "count": len(items),
        "items": items[:limit],
    }


async def indoor_alternatives(
    db: AsyncSession, *, lng: float, lat: float, exclude: str, zone_code: str | None, limit: int,
) -> Dict[str, Any]:
    river_bank = ""
    if not zone_code:
        zone_code, river_bank = await detect_zone_postgis(db, lng, lat)
    excluded = [part.strip() for part in exclude.split(",") if part.strip()]
    rows = await find_indoor_replacement_postgis(
        db, lng, lat, zone_code, exclude_poi_ids=excluded, limit=limit
    )
    items = []
    for row in rows:
        item_lng, item_lat = float(row["lng"]), float(row["lat"])
        items.append(
            {
                "poiId": row.get("amap_poi_id") or f"local_{row.get('name')}",
                "name": row.get("name"),
                "address": row.get("address") or "武汉市",
                "zoneCode": row.get("zone_code"),
                "location": {"lng": item_lng, "lat": item_lat},
                "distance": int(round(haversine_km(lng, lat, item_lng, item_lat) * 1000)),
                "rating": row.get("rating"),
                "cost": row.get("avg_cost"),
                "nodeType": "SCENIC",
                "isIndoor": True,
                "source": "postgis",
            }
        )
    return {
        "zoneCode": zone_code,
        "riverBank": river_bank,
        "excludedCount": len(excluded),
        "count": len(items),
        "items": items,
    }
