"""「智迹·武汉（GeoTrip-Wuhan）」零外部依赖核心模块单元测试."""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.coord_transform import gcj02_to_wgs84, haversine_km, is_in_wuhan_bbox, wgs84_to_gcj02  # noqa: E402
from db.seed_helper import load_seed_pois  # noqa: E402
from app.agent_service.travelogue_extractor import (  # noqa: E402
    extract_alias_candidates_fallback,
    normalize_wuhan_place_name,
)
from app.core.deeplink import build_amap_marker_uri, build_amap_nav_uri, build_ota_booking_links  # noqa: E402
from app.core.exporter import export_trip_to_svg, export_trip_to_text  # noqa: E402
from app.schemas.spatial import PoiNodeInput  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip, score_and_filter_pois  # noqa: E402
from app.spatial_engine.vector_map import build_wuhan_vector_geojson, render_route_svg  # noqa: E402
from app.spatial_engine.wuhan_geo import build_zone_summary, count_cross_river  # noqa: E402


class TestCoreStandalone(unittest.TestCase):
    def test_coord_transform_roundtrip_and_bbox(self) -> None:
        orig_lng, orig_lat = 114.297000, 30.547000
        g_lng, g_lat = wgs84_to_gcj02(orig_lng, orig_lat)
        self.assertNotEqual((g_lng, g_lat), (orig_lng, orig_lat))
        w_lng, w_lat = gcj02_to_wgs84(g_lng, g_lat)
        err_meters = haversine_km(orig_lng, orig_lat, w_lng, w_lat) * 1000.0
        self.assertLess(err_meters, 1.5)
        self.assertTrue(is_in_wuhan_bbox(g_lng, g_lat))
        self.assertFalse(is_in_wuhan_bbox(116.40, 39.90))

    def test_multi_objective_score_and_cross_river(self) -> None:
        mixed_pois = [
            {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639, "ticketPrice": 70, "rating": 4.8, "tags": ["历史文化"]},
            {"name": "晴川阁", "lng": 114.279800, "lat": 30.557200, "ticketPrice": 0, "rating": 4.7, "tags": ["历史文化"]},
            {"name": "古德寺", "lng": 114.294312, "lat": 30.618450, "ticketPrice": 0, "rating": 4.8, "tags": ["拍照"]},
            {"name": "湖北省博物馆", "lng": 114.365310, "lat": 30.561220, "ticketPrice": 0, "rating": 4.9, "tags": ["历史文化"]},
            {"name": "归元禅寺", "lng": 114.263800, "lat": 30.548900, "ticketPrice": 10, "rating": 4.8, "tags": ["父母友好"]},
            {"name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210, "ticketPrice": 0, "rating": 4.8, "tags": ["父母友好"]},
        ]
        scored = score_and_filter_pois(mixed_pois, preferences=["历史文化", "父母友好"], max_budget=2000)
        self.assertIn("compositeScore", scored[0])

        res = plan_multi_day_trip(mixed_pois, days=3, avoid_cross_river=True)
        metrics = res["optimizationMetrics"]
        self.assertEqual(len(res["days"]), 3)
        self.assertEqual(metrics["optimizedCrossRiverCount"], 0)
        self.assertGreater(metrics["naiveCrossRiverCount"], 0)
        self.assertLess(metrics["optimizedDistanceKm"], metrics["naiveDistanceKm"])

    def test_builtin_vector_map_and_exports(self) -> None:
        pois = load_seed_pois()
        self.assertGreaterEqual(len(pois), 50)
        categories = {p["category"] for p in pois}
        self.assertTrue({"SCENIC", "FOOD", "BREAKFAST", "HOTEL"} <= categories)
        geojson = build_wuhan_vector_geojson(pois)
        self.assertEqual(geojson["type"], "FeatureCollection")
        self.assertGreater(len(geojson["features"]), 30)

        sample_trip = {
            "title": "测试武汉行程",
            "summaryText": "Day1 黄鹤楼",
            "days": [
                {
                    "dayIndex": 1,
                    "zoneSummary": "武昌",
                    "nodes": [
                        {
                            "sortOrder": 1,
                            "name": "黄鹤楼公园",
                            "startTime": "09:00",
                            "ticketPrice": 70,
                            "visitDurationMin": 120,
                            "guideText": "西门进可乘电梯",
                            "location": {"lng": 114.302556, "lat": 30.544639},
                            "navUri": build_amap_marker_uri(114.302556, 30.544639, "黄鹤楼公园"),
                        }
                    ],
                }
            ],
        }
        svg = render_route_svg(sample_trip["days"], title=sample_trip["title"])
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("黄鹤楼公园", svg)

        txt_bytes = export_trip_to_text(sample_trip).read().decode("utf-8")
        self.assertIn("西门进可乘电梯", txt_bytes)
        svg_bytes = export_trip_to_svg(sample_trip).read().decode("utf-8")
        self.assertIn("</svg>", svg_bytes)

    def test_deeplink_encoding(self) -> None:
        marker_uri = build_amap_marker_uri(114.302556, 30.544639, "黄鹤楼公园")
        self.assertIn("position=114.302556,30.544639", marker_uri)
        nav_uri = build_amap_nav_uri(114.302556, 30.544639, "黄鹤楼公园", mode="walking")
        self.assertIn("mode=walk", nav_uri)
        hotel_links = build_ota_booking_links("楚河汉街亚朵酒店", node_type="HOTEL")
        platforms = {item["platform"] for item in hotel_links}
        self.assertIn("美团", platforms)
        self.assertIn("携程酒店", platforms)

    def test_wuhan_alias_normalization(self) -> None:
        self.assertEqual(normalize_wuhan_place_name("省博"), "湖北省博物馆")
        self.assertEqual(normalize_wuhan_place_name("【赵师傅】"), "天天红油赵师傅热干面（粮道街店）")
        text = "第一天先去粮道街吃油饼包烧麦，再去黄鹤楼，下午去省博，晚上逛江滩！"
        extracted = extract_alias_candidates_fallback(text)
        self.assertIn("湖北省博物馆", extracted)
        self.assertIn("黄鹤楼公园", extracted)
        self.assertIn("汉口江滩公园", extracted)

    def test_poi_input_alias_and_zone_summary(self) -> None:
        """vector-map 下划线结构可直接回传 /plan-route；片区摘要输出中文名与跨江次数."""
        node = PoiNodeInput(
            **{
                "name": "黄鹤楼公园",
                "lng": 114.302556,
                "lat": 30.544639,
                "category": "SCENIC",
                "ticket_price": 70.0,
                "visit_duration_min": 120,
                "avg_cost": 70.0,
                "guide_text": "西门进可乘电梯",
            }
        )
        self.assertEqual(node.ticketPrice, 70.0)
        self.assertEqual(node.visitDurationMin, 120)
        self.assertEqual(node.nodeType, "SCENIC")
        self.assertEqual(node.guideText, "西门进可乘电梯")

        hankou = {"name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210}
        wuchang = {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639}
        self.assertEqual(count_cross_river([hankou, wuchang]), 1)
        self.assertEqual(count_cross_river([wuchang, wuchang]), 0)
        self.assertEqual(build_zone_summary([hankou, wuchang]), "汉口租界江滩片区 / 武昌古城片区（1次跨江）")


if __name__ == "__main__":
    unittest.main()
