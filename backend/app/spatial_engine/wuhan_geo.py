"""武汉三镇片区几何回退判定与地理常量（纯 Python 零外部依赖，成员 A 负责）."""

from typing import Any, Dict, List, Tuple

# 片区代码 → 中文片区名（与 db/02_seed_wuhan_zones.sql、vector_map 多边形保持一致）
ZONE_NAME_MAP: Dict[str, str] = {
    "WUCHANG": "武昌古城片区",
    "EAST_LAKE": "东湖生态风景区",
    "OPTICS_VALLEY": "光谷片区",
    "HANKOU": "汉口租界江滩片区",
    "HANYANG": "汉阳古城片区",
}


def zone_display_name(zone_code: str) -> str:
    """把片区代码翻成中文片区名，未知代码原样返回."""
    code = (zone_code or "").strip()
    return ZONE_NAME_MAP.get(code, code)


def infer_wuhan_zone_fallback(lng: float, lat: float) -> Tuple[str, str]:
    """当未连接 PostGIS 时（如离线单测或限流降级），基于武汉三镇地理坐标快速推断片区与江岸分组."""
    # 先分江岸：汉阳在汉江以南长江以西；汉口在北岸；武昌/东湖/光谷在长江东南岸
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
    """取节点江岸分组：优先用节点自带 riverBank，缺失时按坐标回退推断."""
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
    """取节点片区代码：优先用节点自带 zoneCode，缺失时按坐标回退推断."""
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
    """统计单日节点序列中相邻两点跨江（更换江岸分组）的次数."""
    banks = [node_river_bank(n) for n in nodes]
    return sum(
        1 for i in range(len(banks) - 1) if banks[i] and banks[i + 1] and banks[i] != banks[i + 1]
    )


def build_zone_summary(nodes: List[Dict[str, Any]]) -> str:
    """生成「武昌古城片区（0次跨江）」式中文片区摘要，供行程卡片与攻略文本展示."""
    ordered: List[str] = []
    for node in nodes:
        name = zone_display_name(node_zone_code(node))
        if name and name not in ordered:
            ordered.append(name)
    head = " / ".join(ordered) or "武汉"
    return f"{head}（{count_cross_river(nodes)}次跨江）"
