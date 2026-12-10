"""逐字段记录 POI 核验结果。未经核实的零值不等于免费。"""

from functools import lru_cache
from datetime import date
import json
from pathlib import Path

from db.coord_transform import is_in_wuhan_bbox


@lru_cache(maxsize=1)
def _read_review():
    return json.loads(Path(__file__).with_name("poi_review.json").read_text(encoding="utf-8"))


def resolve_review_window(fact, source, today):
    """过期资料保留证据，但不继续把零价称作免费或沿用预约结论。"""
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
    """只用身份匹配的目录入口，不把任意地点名猜成景区入口。"""
    verified = facts or poi.get("poiFacts") or poi_facts(poi)
    access = verified["access"]
    result = {**poi, "poiFacts": verified}
    if access:
        result.update(lng=access["lng"], lat=access["lat"])
    return result
