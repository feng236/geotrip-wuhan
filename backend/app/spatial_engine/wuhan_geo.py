"""武汉三镇片区几何回退判定与地理常量（纯 Python 零外部依赖，成员 A 负责）."""

from typing import Tuple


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
