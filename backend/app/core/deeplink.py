from typing import Dict, List
from urllib.parse import quote


def build_amap_marker_uri(lng: float, lat: float, name: str) -> str:
    q_name = quote(name, safe="")
    return f"https://uri.amap.com/marker?position={lng:.6f},{lat:.6f}&name={q_name}&src=GeoTripWuhan"


def build_amap_nav_uri(lng: float, lat: float, name: str, mode: str = "transit") -> str:
    mode_map = {"walking": "walk", "transit": "bus", "driving": "car"}
    amap_mode = mode_map.get(mode, "bus")
    q_name = quote(name, safe="")
    return (
        f"https://uri.amap.com/navigation?to={lng:.6f},{lat:.6f},{q_name}"
        f"&mode={amap_mode}&src=GeoTripWuhan"
    )


def build_ota_booking_links(name: str, node_type: str = "SCENIC", city: str = "武汉") -> List[Dict[str, str]]:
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
