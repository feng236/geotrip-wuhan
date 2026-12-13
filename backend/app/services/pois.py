"""读取内置点位和攻略模板，补充门票、预约与入口资料。"""
from functools import lru_cache
from datetime import date
import json
from pathlib import Path
from typing import Any

from app.spatial_engine.coord_transform import is_in_wuhan_bbox


# 本地源码位于 backend/app，容器将其复制到 /app/app。
_BACKEND = Path(__file__).resolve().parents[2]
_DB = (_BACKEND.parent if _BACKEND.name == "backend" else _BACKEND) / "db"


@lru_cache(maxsize=1)
def _read_review():
    return json.loads((_DB / "poi_review.json").read_text(encoding="utf-8"))


def resolve_review_window(fact, source, today):
    data = {**fact, "source": dict(source) if source else None}
    until = fact.get("validUntil") or (source or {}).get("validUntil")
    if until and today > date.fromisoformat(until):
        amount = data.pop("amount", None)
        if amount is not None:
            data["historicalAmount"] = amount
            data["amount"] = None
        data.update(status="unknown", revisionStatus="expired", validUntil=until,
                    note=f"资料适用期已结束（{until}），请确认现行政策。{data.get('note', '')}")
    return data


def poi_facts(poi, *, today=None):
    catalog = _read_review()
    row = catalog["pois"].get(poi.get("amap_poi_id", poi.get("poiId")), {})
    references = catalog["sources"]

    def with_source(fact):
        fact = dict(fact)
        source = references.get(fact.pop("source", None))
        return resolve_review_window(fact, source, today or date.today())

    value = poi.get("ticket_price", poi.get("ticketPrice"))
    kind = poi.get("category", poi.get("nodeType"))
    if kind in {"FOOD", "BREAKFAST", "HOTEL", "ORIGIN", "TRANSIT", "DESTINATION", "CUSTOM"}:
        ticket = {"status": "not_applicable", "amount": None}
    elif isinstance(value, (float, int)) and value > 0:
        ticket = {"status": "reference", "amount": value}
    else:
        ticket = {"status": "unknown", "amount": None}
    if poi.get("exteriorOnly"):
        row = {"ticket": {"status": "not_applicable", "amount": None, "note": "仅在外围拍照。"}}
    access = row.get("access")
    if access and is_in_wuhan_bbox(access["lng"], access["lat"]):
        access = {**access, "source": "高德地图 POI"}
    else:
        access = None
    return {
        "ticket": with_source(row.get("ticket", ticket)),
        "reservation": with_source(row.get("reservation", {"status": "unknown"})),
        "access": access,
        "referencePlatforms": list(poi.get("source_platforms") or []),
    }


def attach_poi_facts(poi):
    return {**poi, "poiFacts": poi_facts(poi)}


def with_route_access(poi, facts=None):
    verified = facts or poi.get("poiFacts") or poi_facts(poi)
    access = verified["access"]
    result = {**poi, "poiFacts": verified}
    if access:
        result.update(lng=access["lng"], lat=access["lat"])
    return result


def load_raw_pois() -> list[dict[str, Any]]:
    return json.loads((_DB / "pois.json").read_text(encoding="utf-8"))


def load_seed_pois() -> list[dict[str, Any]]:
    return [attach_poi_facts(poi) for poi in load_raw_pois()]


def load_seed_templates() -> list[dict[str, Any]]:
    return json.loads((_DB / "guide_templates.json").read_text(encoding="utf-8"))


def group_planning_pois(
    pois: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    scenic: list[dict[str, Any]] = []
    breakfasts: list[dict[str, Any]] = []
    foods: list[dict[str, Any]] = []
    hotels: list[dict[str, Any]] = []
    for p in pois:
        raw = str(p.get("nodeType") or p.get("category") or "SCENIC").upper()
        if raw == "HOTEL":
            hotels.append(p)
        elif raw == "BREAKFAST":
            breakfasts.append(p)
        elif raw == "FOOD":
            foods.append(p)
        else:
            scenic.append(p)

    if not (breakfasts and foods and hotels):
        try:
            seed = load_seed_pois()
            if not breakfasts:
                breakfasts = [p for p in seed if p.get("category") == "BREAKFAST"]
            if not foods:
                foods = [p for p in seed if p.get("category") == "FOOD"]
            if not hotels:
                hotels = [p for p in seed if p.get("category") == "HOTEL"]
        except Exception:
            pass

    return (scenic or list(pois), breakfasts, foods, hotels)


@lru_cache(maxsize=1)
def transit_hubs():
    """同一份数据用于出行设置、离线搜索和行程起终点定位。"""
    path = _DB.parent / "shared" / "transitHubs.json"
    return json.loads(path.read_text(encoding="utf-8"))
