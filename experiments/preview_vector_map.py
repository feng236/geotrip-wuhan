"""成员 A 可视化预览：把内置矢量地图 GeoJSON 与多目标规划路线渲染成可直接打开的 SVG 图.

用法（仓库根目录）：
    backend\\.venv\\Scripts\\python.exe experiments/preview_vector_map.py

产物（experiments/output/）：
    wuhan_vector_map_preview.svg   武汉内置矢量底图（5 片区 + 两江水系 + 50 个空间节点）
    sample_route_preview.svg       多目标防跨江规划的三日路线示例图（可直接放进报告/PPT）

说明：vector-map 接口返回的是 GeoJSON 数据，不是图片；本脚本负责「数据 → 图」这一步，
渲染逻辑与接口内 vectorMapSvg 一致，离线即可运行，不依赖数据库与外网。
"""

import html
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.seed_helper import load_seed_pois  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402
from app.spatial_engine.vector_map import (  # noqa: E402
    build_wuhan_vector_geojson,
    render_route_svg,
)

OUTPUT_DIR = ROOT_DIR / "experiments" / "output"

# 分类配色（与前端图例保持一致）
CATEGORY_STYLE: Dict[str, Tuple[str, str]] = {
    "SCENIC": ("#1890FF", "景点"),
    "BREAKFAST": ("#52C41A", "过早"),
    "FOOD": ("#FA8C16", "餐饮"),
    "HOTEL": ("#722ED1", "住宿"),
}


def _project(lng: float, lat: float, bounds: Tuple[float, float, float, float],
             width: int, height: int, pad: int = 56) -> Tuple[float, float]:
    """GCJ-02 经纬度 → SVG 平面坐标（等距线性投影，与接口出图一致）."""
    min_lng, max_lng, min_lat, max_lat = bounds
    span_x = max(max_lng - min_lng, 0.02)
    span_y = max(max_lat - min_lat, 0.02)
    x = pad + (lng - min_lng) / span_x * (width - pad * 2)
    y = height - pad - (lat - min_lat) / span_y * (height - pad * 2)
    return round(x, 1), round(y, 1)


def _all_coords(geojson: Dict[str, Any]) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for feature in geojson["features"]:
        geom = feature["geometry"]
        if geom["type"] == "Polygon":
            for ring in geom["coordinates"]:
                pts.extend((float(c[0]), float(c[1])) for c in ring)
        elif geom["type"] == "LineString":
            pts.extend((float(c[0]), float(c[1])) for c in geom["coordinates"])
        elif geom["type"] == "Point":
            pts.append((float(geom["coordinates"][0]), float(geom["coordinates"][1])))
    return pts


def render_base_map(
    geojson: Dict[str, Any],
    title: str = "智迹·武汉 内置矢量地图",
    width: int = 1100,
    height: int = 760,
    show_labels: bool = True,
) -> str:
    """把 GeoJSON 渲染成带图例的矢量底图 SVG（片区面 / 江面线 / 节点点）."""
    pts = _all_coords(geojson)
    lngs = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    bounds = (min(lngs) - 0.01, max(lngs) + 0.01, min(lats) - 0.01, max(lats) + 0.01)

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="Microsoft YaHei, PingFang SC, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#F8FAFC"/>',
    ]

    # 1. 片区面
    for f in geojson["features"]:
        if f["properties"].get("layer") != "zone":
            continue
        ring = f["geometry"]["coordinates"][0]
        pts_str = " ".join(
            "%s,%s" % _project(c[0], c[1], bounds, width, height) for c in ring
        )
        parts.append(
            f'<polygon points="{pts_str}" fill="{f["properties"].get("fill", "#E6F7FF")}" '
            'stroke="#94A3B8" stroke-width="1.4" opacity="0.85"/>'
        )
        cx = sum(c[0] for c in ring[:-1]) / max(len(ring) - 1, 1)
        cy = sum(c[1] for c in ring[:-1]) / max(len(ring) - 1, 1)
        px, py = _project(cx, cy, bounds, width, height)
        parts.append(
            f'<text x="{px}" y="{py}" font-size="13" fill="#475569" text-anchor="middle" '
            f'opacity="0.9">{html.escape(f["properties"].get("zoneName", ""))}</text>'
        )

    # 2. 两江水系
    for f in geojson["features"]:
        if f["properties"].get("layer") != "river":
            continue
        line = " ".join(
            "%s,%s" % _project(c[0], c[1], bounds, width, height) for c in f["geometry"]["coordinates"]
        )
        parts.append(
            f'<polyline points="{line}" fill="none" stroke="#60A5FA" stroke-width="10" '
            'stroke-linecap="round" stroke-linejoin="round" opacity="0.75"/>'
        )
        mid = f["geometry"]["coordinates"][len(f["geometry"]["coordinates"]) // 2]
        mx, my = _project(mid[0], mid[1], bounds, width, height)
        parts.append(
            f'<text x="{mx + 8}" y="{my - 8}" font-size="12" fill="#2563EB" '
            f'opacity="0.9">{html.escape(f["properties"].get("name", ""))}</text>'
        )

    # 3. 空间节点
    for f in geojson["features"]:
        props = f["properties"]
        if props.get("layer") != "poi":
            continue
        lng, lat = f["geometry"]["coordinates"]
        x, y = _project(lng, lat, bounds, width, height)
        color = CATEGORY_STYLE.get(props.get("category", ""), ("#64748B", ""))[0]
        parts.append(
            f'<circle cx="{x}" cy="{y}" r="5" fill="{color}" stroke="#FFFFFF" stroke-width="1.6"/>'
        )
        # 住宿点只用色块表示，避免 50 个标签把图压乱
        if show_labels and props.get("category") != "HOTEL":
            parts.append(
                f'<text x="{x + 7}" y="{y + 3.5}" font-size="9.5" fill="#0F172A" '
                'stroke="#FFFFFF" stroke-width="2.6" paint-order="stroke">'
                f'{html.escape(props.get("name", ""))}</text>'
            )

    # 4. 标题与图例
    parts.append(
        f'<text x="26" y="36" font-size="20" font-weight="bold" fill="#0F172A">{html.escape(title)}</text>'
    )
    parts.append(
        f'<text x="26" y="58" font-size="12" fill="#64748B">'
        f'坐标系统一 GCJ-02 · 空间节点 {sum(1 for f in geojson["features"] if f["properties"].get("layer") == "poi")} 个'
        "</text>"
    )
    legend_x, legend_y = 26, height - 26
    for idx, (code, (color, label)) in enumerate(CATEGORY_STYLE.items()):
        lx = legend_x + idx * 108
        parts.append(f'<circle cx="{lx}" cy="{legend_y - 4}" r="6" fill="{color}"/>')
        parts.append(
            f'<text x="{lx + 12}" y="{legend_y}" font-size="12" fill="#334155">'
            f'{label}（{code}）</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pois = load_seed_pois()

    # ① 底图
    geojson = build_wuhan_vector_geojson(pois)
    base_svg = render_base_map(geojson)
    base_path = OUTPUT_DIR / "wuhan_vector_map_preview.svg"
    base_path.write_text(base_svg, encoding="utf-8")

    # ② 三日路线示例图（直接复用 A 的规划引擎与成图函数）
    candidates = [p for p in pois if p["category"] == "SCENIC"][:14]
    planned = plan_multi_day_trip(candidates, days=3, avoid_cross_river=True)
    days = [
        {
            "dayIndex": i + 1,
            "dayColor": ["#1890FF", "#52C41A", "#FA8C16"][i % 3],
            "nodes": nodes,
        }
        for i, nodes in enumerate(planned["days"])
    ]
    route_svg = render_route_svg(days, title="智迹·武汉 多目标防跨江三日路线示例")
    route_path = OUTPUT_DIR / "sample_route_preview.svg"
    route_path.write_text(route_svg, encoding="utf-8")

    metrics = planned["optimizationMetrics"]
    print(f"[OK] 底图：{base_path}")
    print(f"[OK] 路线图：{route_path}")
    print(
        f"     路线对比：{metrics['naiveDistanceKm']} km → {metrics['optimizedDistanceKm']} km"
        f"（降 {metrics['distanceReductionPct']}%），跨江 {metrics['naiveCrossRiverCount']} → "
        f"{metrics['optimizedCrossRiverCount']} 次"
    )
    print("     直接用浏览器打开这两个 .svg 文件即可看到图。")


if __name__ == "__main__":
    main()
