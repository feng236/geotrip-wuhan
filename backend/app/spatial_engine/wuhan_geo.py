from typing import Any, Dict, List, Tuple

ZONE_NAME_MAP: Dict[str, str] = {
    "WUCHANG": "武昌古城片区",
    "EAST_LAKE": "东湖生态风景区",
    "OPTICS_VALLEY": "光谷片区",
    "HANKOU": "汉口租界江滩片区",
    "HANYANG": "汉阳古城片区",
}


def zone_display_name(zone_code: str) -> str:
    code = (zone_code or "").strip()
    return ZONE_NAME_MAP.get(code, code)


def infer_wuhan_zone_fallback(lng: float, lat: float) -> Tuple[str, str]:
    if lng < 114.285 and lat < 30.566:
        return "HANYANG", "WEST"
    if (lng < 114.295 and lat >= 30.566) or (
        lng <= 114.340 and lat >= 30.566 + (lng - 114.295) * 0.75
    ):
        return "HANKOU", "NORTH_WEST"
    if lng >= 114.376 and lat >= 30.530:
        return "EAST_LAKE", "SOUTH_EAST"
    if lng >= 114.376 and lat < 30.530:
        return "OPTICS_VALLEY", "SOUTH_EAST"
    return "WUCHANG", "SOUTH_EAST"


def node_river_bank(node: Dict[str, Any]) -> str:
    bank = (node.get("riverBank") or node.get("river_bank") or "").strip()
    if bank:
        return bank
    lng, lat = node.get("lng"), node.get("lat")
    if lng is None or lat is None:
        loc = node.get("location") or {}
        lng, lat = loc.get("lng"), loc.get("lat")
    if lng is None or lat is None:
        return ""
    return infer_wuhan_zone_fallback(float(lng), float(lat))[1]


def node_zone_code(node: Dict[str, Any]) -> str:
    code = (node.get("zoneCode") or node.get("zone_code") or "").strip()
    if code:
        return code
    lng, lat = node.get("lng"), node.get("lat")
    if lng is None or lat is None:
        loc = node.get("location") or {}
        lng, lat = loc.get("lng"), loc.get("lat")
    if lng is None or lat is None:
        return ""
    return infer_wuhan_zone_fallback(float(lng), float(lat))[0]


def count_cross_river(nodes: List[Dict[str, Any]]) -> int:
    banks = [node_river_bank(n) for n in nodes]
    return sum(
        1 for i in range(len(banks) - 1) if banks[i] and banks[i + 1] and banks[i] != banks[i + 1]
    )


def build_zone_summary(nodes: List[Dict[str, Any]]) -> str:
    ordered: List[str] = []
    for node in nodes:
        name = zone_display_name(node_zone_code(node))
        if name and name not in ordered:
            ordered.append(name)
    head = " / ".join(ordered) or "武汉"
    return f"{head}（{count_cross_river(nodes)}次跨江）"
