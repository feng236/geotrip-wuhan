"""坐标系纠偏与空间距离基础工具（成员 A 负责）.

全系统业务与高德底图展示统一采用 GCJ-02 坐标系；
引入 OSM 或 WGS-84 外部地理数据时，必须先通过本模块转换并做武汉市域边界校验。
"""

import math
from typing import Tuple

_PI = math.pi
_A = 6378245.0  # Krasovsky 椭球长半轴
_EE = 0.00669342162296594323  # 第一偏心率平方
_EARTH_RADIUS_KM = 6371.0088


def _out_of_china(lng: float, lat: float) -> bool:
    """判断坐标是否在中国境外（境外不做 GCJ-02 偏移）."""
    return not (72.004 <= lng <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x: float, y: float) -> float:
    ret = (
        -100.0
        + 2.0 * x
        + 3.0 * y
        + 0.2 * y * y
        + 0.1 * x * y
        + 0.2 * math.sqrt(abs(x))
    )
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * _PI) + 40.0 * math.sin(y / 3.0 * _PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * _PI) + 320 * math.sin(y * _PI / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lng(x: float, y: float) -> float:
    ret = (
        300.0
        + x
        + 2.0 * y
        + 0.1 * x * x
        + 0.1 * x * y
        + 0.1 * math.sqrt(abs(x))
    )
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * _PI) + 40.0 * math.sin(x / 3.0 * _PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * _PI) + 300.0 * math.sin(x / 30.0 * _PI)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lng: float, lat: float) -> Tuple[float, float]:
    """将 WGS-84 坐标（如 OSM / GPS 原始坐标）转换为 GCJ-02（高德火星坐标）."""
    if _out_of_china(lng, lat):
        return lng, lat
    dlat = _transform_lat(lng - 105.0, lat - 35.0)
    dlng = _transform_lng(lng - 105.0, lat - 35.0)
    radlat = lat / 180.0 * _PI
    magic = math.sin(radlat)
    magic = 1 - _EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_A * (1 - _EE)) / (magic * sqrtmagic) * _PI)
    dlng = (dlng * 180.0) / (_A / sqrtmagic * math.cos(radlat) * _PI)
    return round(lng + dlng, 6), round(lat + dlat, 6)


def gcj02_to_wgs84(lng: float, lat: float) -> Tuple[float, float]:
    """将 GCJ-02 坐标反算回 WGS-84（采用两次迭代逼近，精度达亚米级）."""
    if _out_of_china(lng, lat):
        return lng, lat
    g_lng, g_lat = wgs84_to_gcj02(lng, lat)
    w_lng = lng * 2 - g_lng
    w_lat = lat * 2 - g_lat
    # 二次迭代消除残余偏差
    g2_lng, g2_lat = wgs84_to_gcj02(w_lng, w_lat)
    w_lng += lng - g2_lng
    w_lat += lat - g2_lat
    return round(w_lng, 6), round(w_lat, 6)


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """计算两经纬度点之间的测地线球面距离（单位：km）."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_in_wuhan_bbox(lng: float, lat: float) -> bool:
    """校验坐标是否落在武汉市域外包矩形范围内."""
    return 113.7 <= lng <= 115.1 and 29.9 <= lat <= 31.4
