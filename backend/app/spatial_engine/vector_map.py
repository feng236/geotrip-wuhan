"""武汉内置矢量地图生成器（GeoJSON 与可保存路线成图 SVG，成员 A 负责）.

纯 Python 标准库实现，零外部重型依赖：
1. build_wuhan_vector_geojson: 融合武汉 5 大片区边界面与景点空间节点，输出标准 GeoJSON FeatureCollection；
2. render_route_svg: 将多日路线绘制到内置武汉三镇矢量底图上，返回可直接展示与保存下载的 SVG 字符串。
"""

import html
from typing import Any, Dict, List, Tuple

DAY_COLORS = ["#1890FF", "#52C41A", "#FA8C16", "#722ED1", "#EB2F96", "#13C2C2", "#F5222D"]

# 武汉 5 大片区简化矢量多边形（GCJ-02 基准）
WUHAN_ZONE_POLYGONS: List[Dict[str, Any]] = [
    {
        "zoneCode": "WUCHANG",
        "zoneName": "武昌古城片区",
        "riverBank": "SOUTH_EAST",
        "fill": "#E6F7FF",
        "coords": [[
            [114.288, 30.505], [114.375, 30.505], [114.375, 30.585],
            [114.325, 30.585], [114.288, 30.555], [114.288, 30.505],
        ]],
    },
    {
        "zoneCode": "EAST_LAKE",
        "zoneName": "东湖生态风景区",
        "riverBank": "SOUTH_EAST",
        "fill": "#F6FFED",
        "coords": [[
            [114.376, 30.530], [114.480, 30.530], [114.480, 30.610],
            [114.376, 30.610], [114.376, 30.530],
        ]],
    },
    {
        "zoneCode": "OPTICS_VALLEY",
        "zoneName": "光谷片区",
        "riverBank": "SOUTH_EAST",
        "fill": "#FFF7E6",
        "coords": [[
            [114.376, 30.440], [114.520, 30.440], [114.520, 30.529],
            [114.376, 30.529], [114.376, 30.440],
        ]],
    },
    {
        "zoneCode": "HANKOU",
        "zoneName": "汉口租界江滩片区",
        "riverBank": "NORTH_WEST",
        "fill": "#F9F0FF",
        "coords": [[
            [114.180, 30.566], [114.295, 30.566], [114.340, 30.600],
            [114.340, 30.680], [114.180, 30.680], [114.180, 30.566],
        ]],
    },
    {
        "zoneCode": "HANYANG",
        "zoneName": "汉阳古城片区",
        "riverBank": "WEST",
        "fill": "#FFF0F6",
        "coords": [[
            [114.180, 30.500], [114.282, 30.500], [114.282, 30.565],
            [114.180, 30.565], [114.180, 30.500],
        ]],
    },
]

# 长江与汉江主干流简化矢量折线（用于内置矢量图地理参考）
YANGTZE_RIVER_COORDS = [
    [114.245, 30.490], [114.283, 30.545], [114.292, 30.562],
    [114.315, 30.585], [114.348, 30.618], [114.395, 30.648],
]
HAN_RIVER_COORDS = [
    [114.205, 30.578], [114.252, 30.567], [114.283, 30.562],
]


def build_wuhan_vector_geojson(pois: List[Dict[str, Any]]) -> Dict[str, Any]:
    """生成武汉内置矢量地图标准 GeoJSON（包含三镇多边形、水系线与景点空间节点）."""
    features: List[Dict[str, Any]] = []

    for zone in WUHAN_ZONE_POLYGONS:
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "layer": "zone",
                    "zoneCode": zone["zoneCode"],
                    "zoneName": zone["zoneName"],
                    "riverBank": zone["riverBank"],
                    "fill": zone["fill"],
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": zone["coords"],
                },
            }
        )

    for river_name, coords in (("长江", YANGTZE_RIVER_COORDS), ("汉江", HAN_RIVER_COORDS)):
        features.append(
            {
                "type": "Feature",
                "properties": {"layer": "river", "name": river_name},
                "geometry": {"type": "LineString", "coordinates": coords},
            }
        )

    for p in pois:
        lng = float(p.get("lng") or p.get("location", {}).get("lng", 0))
        lat = float(p.get("lat") or p.get("location", {}).get("lat", 0))
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "layer": "poi",
                    "poiId": p.get("amap_poi_id") or p.get("poiId", ""),
                    "name": p.get("name", ""),
                    "category": p.get("category") or p.get("nodeType", "SCENIC"),
                    "ticketPrice": float(p.get("ticket_price", p.get("ticketPrice", 0))),
                    "visitDurationMin": int(p.get("visit_duration_min", p.get("visitDurationMin", 90))),
                    "guideText": p.get("guide_text") or p.get("guideText", ""),
                    "rating": float(p.get("rating", 4.6)),
                    "tags": p.get("tags", []),
                    "poiFacts": p.get("poiFacts"),
                },
                "geometry": {"type": "Point", "coordinates": [lng, lat]},
            }
        )

    return {"type": "FeatureCollection", "name": "GeoTrip-Wuhan-VectorMap", "features": features}


def _project_point(
    lng: float,
    lat: float,
    bounds: Tuple[float, float, float, float],
    width: int,
    height: int,
    pad: int = 58,
) -> Tuple[float, float]:
    """将 GCJ-02 经纬度线性投影至 SVG 画布平面坐标."""
    min_lng, max_lng, min_lat, max_lat = bounds
    span_x = max(max_lng - min_lng, 0.02)
    span_y = max(max_lat - min_lat, 0.02)
    x = pad + (lng - min_lng) / span_x * (width - pad * 2)
    y = height - pad - (lat - min_lat) / span_y * (height - pad * 2)
    return round(x, 1), round(y, 1)


def render_route_svg(
    days_schedule: List[Dict[str, Any]],
    title: str = "智迹·武汉 矢量路线成图",
    width: int = 860,
    height: int = 580,
) -> str:
    """将多日行程路线叠加到武汉内置矢量地图（片区轮廓+两江水系）上，生成可保存 SVG."""
    all_pts: List[Tuple[float, float]] = []
    for day in days_schedule:
        for node in day.get("nodes", []):
            loc = node.get("location") or node
            all_pts.append((float(loc["lng"]), float(loc["lat"])))

    # 取景范围必须同时包含底图片区与两江水系，否则只按景点算会把底图裁到画布外
    zone_pts: List[Tuple[float, float]] = [
        (float(pt[0]), float(pt[1]))
        for zone in WUHAN_ZONE_POLYGONS
        for pt in zone["coords"][0]
    ]
    zone_pts += [(float(c[0]), float(c[1])) for c in YANGTZE_RIVER_COORDS]
    zone_pts += [(float(c[0]), float(c[1])) for c in HAN_RIVER_COORDS]

    if all_pts:
        frame_pts = all_pts + zone_pts
        lngs = [p[0] for p in frame_pts]
        lats = [p[1] for p in frame_pts]
        min_lng = min(lngs) - 0.012
        max_lng = max(lngs) + 0.012
        min_lat = min(lats) - 0.010
        max_lat = max(lats) + 0.010
    else:
        min_lng, max_lng, min_lat, max_lat = 114.24, 114.45, 30.50, 30.64

    bounds = (min_lng, max_lng, min_lat, max_lat)
    svg_parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="#F8FAFC"/>',
    ]

    # 1. 绘制武汉五片区矢量多边形底图
    for zone in WUHAN_ZONE_POLYGONS:
        ring = zone["coords"][0]
        pts_str = " ".join(
            f"{_project_point(pt[0], pt[1], bounds, width, height)[0]},"
            f"{_project_point(pt[0], pt[1], bounds, width, height)[1]}"
            for pt in ring
        )
        svg_parts.append(
            f'<polygon points="{pts_str}" fill="{zone["fill"]}" stroke="#CBD5E1" stroke-width="1.2" opacity="0.72"/>'
        )
        cx = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
        cy = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
        px, py = _project_point(cx, cy, bounds, width, height)
        svg_parts.append(
            f'<text x="{px}" y="{py}" font-size="11" fill="#64748B" text-anchor="middle" opacity="0.85">'
            f'{html.escape(zone["zoneName"])}</text>'
        )

    # 2. 绘制长江与汉江矢量示意线
    for river_coords in (YANGTZE_RIVER_COORDS, HAN_RIVER_COORDS):
        r_pts = " ".join(
            f"{_project_point(pt[0], pt[1], bounds, width, height)[0]},"
            f"{_project_point(pt[0], pt[1], bounds, width, height)[1]}"
            for pt in river_coords
        )
        svg_parts.append(
            f'<polyline points="{r_pts}" fill="none" stroke="#93C5FD" stroke-width="9" '
            'stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>'
        )

    # 3. 标题栏
    svg_parts.append(
        f'<text x="26" y="34" font-size="17" font-weight="bold" fill="#0F172A">{html.escape(title)}</text>'
    )

    # 4. 分日彩色路线与带序号景点标注
    legend_x = 26
    legend_y = height - 22
    for d_idx, day in enumerate(days_schedule):
        day_no = day.get("dayIndex", d_idx + 1)
        color = day.get("dayColor") or DAY_COLORS[d_idx % len(DAY_COLORS)]
        nodes = day.get("nodes", [])

        # 若节点带高德 polyline 则按折线点绘制，否则连直段
        route_pts: List[str] = []
        for idx, node in enumerate(nodes):
            loc = node.get("location") or node
            nx, ny = _project_point(float(loc["lng"]), float(loc["lat"]), bounds, width, height)
            route_pts.append(f"{nx},{ny}")
            poly_str = (node.get("nextRoute") or {}).get("polyline", "")
            if poly_str and idx < len(nodes) - 1:
                for seg in poly_str.split(";"):
                    parts = seg.split(",")
                    if len(parts) == 2:
                        sx, sy = _project_point(float(parts[0]), float(parts[1]), bounds, width, height)
                        route_pts.append(f"{sx},{sy}")

        if len(route_pts) >= 2:
            svg_parts.append(
                f'<polyline points="{" ".join(route_pts)}" fill="none" stroke="{color}" '
                'stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>'
            )

        for n_idx, node in enumerate(nodes, start=1):
            loc = node.get("location") or node
            nx, ny = _project_point(float(loc["lng"]), float(loc["lat"]), bounds, width, height)
            label = html.escape(f"D{day_no}-{n_idx} {node.get('name', '')}")
            svg_parts.append(
                f'<circle cx="{nx}" cy="{ny}" r="8" fill="{color}" stroke="#FFFFFF" stroke-width="2"/>'
            )
            svg_parts.append(
                f'<text x="{nx}" y="{ny + 3.5}" font-size="9.5" font-weight="bold" fill="#FFFFFF" text-anchor="middle">'
                f'{n_idx}</text>'
            )
            svg_parts.append(
                f'<text x="{nx + 11}" y="{ny + 4}" font-size="11" font-weight="bold" fill="#1E293B">{label}</text>'
            )

        svg_parts.append(
            f'<rect x="{legend_x}" y="{legend_y - 10}" width="14" height="10" rx="2" fill="{color}"/>'
        )
        svg_parts.append(
            f'<text x="{legend_x + 19}" y="{legend_y - 1}" font-size="12" fill="#334155">Day {day_no}</text>'
        )
        legend_x += 78

    svg_parts.append("</svg>")
    return "\n".join(svg_parts)
