"""高德 URI 唤起与 OTA 多平台聚合订票深链拼接器（成员 C 负责）.

学生课程项目无法申请携程/美团商业直连支付接口，
通过 URL 转义与规范深链模板直达目标搜索/预订页面，零外部依赖可独立运行与单测。
"""

from typing import Dict, List
from urllib.parse import quote


def build_amap_marker_uri(lng: float, lat: float, name: str) -> str:
    """生成高德地图点位标记与 App 拉起 URI."""
    q_name = quote(name, safe="")
    return f"https://uri.amap.com/marker?position={lng:.6f},{lat:.6f}&name={q_name}&src=GeoTripWuhan"


def build_amap_nav_uri(lng: float, lat: float, name: str, mode: str = "transit") -> str:
    """生成高德路线导航 URI（mode 支持 walk / bus / car）."""
    mode_map = {"walking": "walk", "transit": "bus", "driving": "car"}
    amap_mode = mode_map.get(mode, "bus")
    q_name = quote(name, safe="")
    return (
        f"https://uri.amap.com/navigation?to={lng:.6f},{lat:.6f},{q_name}"
        f"&mode={amap_mode}&src=GeoTripWuhan"
    )


def build_ota_booking_links(name: str, node_type: str = "SCENIC", city: str = "武汉") -> List[Dict[str, str]]:
    """根据节点类型动态生成携程、美团、去哪儿、12306 聚合预订链接列表."""
    q_city_name = quote(f"{city} {name}", safe="")
    q_name = quote(name, safe="")
    links: List[Dict[str, str]] = [
        {"platform": "美团", "url": f"https://www.meituan.com/s/{q_city_name}"},
    ]

    if node_type == "HOTEL":
        links.append(
            {"platform": "携程酒店", "url": f"https://hotels.ctrip.com/hotels/list?keyword={q_city_name}"}
        )
        links.append(
            {"platform": "去哪儿", "url": f"https://hotel.qunar.com/city/wuhan/?fromDate=&keyword={q_name}"}
        )
    elif node_type == "TRANSPORT":
        links.append({"platform": "12306", "url": "https://www.12306.cn/index/"})
    elif node_type == "SCENIC":
        links.append(
            {"platform": "携程景点", "url": f"https://you.ctrip.com/globalsearch/?keyword={q_name}"}
        )

    return links
