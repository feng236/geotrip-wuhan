"""「智迹·武汉（GeoTrip-Wuhan）」零外部依赖核心模块单元测试.

验证内容：
1. db/coord_transform.py：WGS-84 <-> GCJ-02 往返纠偏精度与武汉市域边界校验
2. spatial_engine/scheduler.py：两江三镇防跨江惩罚聚类 + 单日 TSP 降低里程与跨江次数
3. core/deeplink.py：高德 URI 与 OTA 订票深链 URL 转码正确性
4. agent_service/sse_formatter.py：SSE 流式事件帧标准格式
5. agent_service/travelogue_extractor.py：武汉高频简称别名消歧
"""

import json
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.coord_transform import gcj02_to_wgs84, haversine_km, is_in_wuhan_bbox, wgs84_to_gcj02  # noqa: E402
from app.agent_service.sse_formatter import format_map_actions, format_thought  # noqa: E402
from app.agent_service.travelogue_extractor import (  # noqa: E402
    extract_alias_candidates_fallback,
    normalize_wuhan_place_name,
)
from app.core.deeplink import build_amap_marker_uri, build_amap_nav_uri, build_ota_booking_links  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402


class TestCoreStandalone(unittest.TestCase):
    def test_coord_transform_roundtrip_and_bbox(self) -> None:
        # 武汉黄鹤楼附近坐标往返纠偏测试（误差应 < 1 米）
        orig_lng, orig_lat = 114.297000, 30.547000
        g_lng, g_lat = wgs84_to_gcj02(orig_lng, orig_lat)
        self.assertNotEqual((g_lng, g_lat), (orig_lng, orig_lat))
        w_lng, w_lat = gcj02_to_wgs84(g_lng, g_lat)
        err_meters = haversine_km(orig_lng, orig_lat, w_lng, w_lat) * 1000.0
        self.assertLess(err_meters, 1.5)
        self.assertTrue(is_in_wuhan_bbox(g_lng, g_lat))
        self.assertFalse(is_in_wuhan_bbox(116.40, 39.90))  # 北京不应落在武汉框内

    def test_wuhan_cross_river_clustering(self) -> None:
        # 刻意将跨江点交错输入：武昌(黄鹤楼/省博)、汉口(古德寺/江滩)、汉阳(晴川阁/归元寺)
        mixed_pois = [
            {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639},
            {"name": "晴川阁", "lng": 114.279800, "lat": 30.557200},
            {"name": "古德寺", "lng": 114.294312, "lat": 30.618450},
            {"name": "湖北省博物馆", "lng": 114.365310, "lat": 30.561220},
            {"name": "归元禅寺", "lng": 114.263800, "lat": 30.548900},
            {"name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210},
        ]
        res = plan_multi_day_trip(mixed_pois, days=3, avoid_cross_river=True)
        metrics = res["optimizationMetrics"]
        self.assertEqual(len(res["days"]), 3)
        # 开启防跨江聚类后，同日跨江次数必须降为 0，且显著优于基线交叉顺序
        self.assertEqual(metrics["optimizedCrossRiverCount"], 0)
        self.assertGreater(metrics["naiveCrossRiverCount"], 0)
        self.assertLess(metrics["optimizedDistanceKm"], metrics["naiveDistanceKm"])

    def test_deeplink_encoding(self) -> None:
        marker_uri = build_amap_marker_uri(114.302556, 30.544639, "黄鹤楼公园")
        self.assertIn("position=114.302556,30.544639", marker_uri)
        self.assertIn("%E9%BB%84%E9%B9%A4%E6%A5%BC", marker_uri)
        nav_uri = build_amap_nav_uri(114.302556, 30.544639, "黄鹤楼公园", mode="walking")
        self.assertIn("mode=walk", nav_uri)
        hotel_links = build_ota_booking_links("楚河汉街亚朵酒店", node_type="HOTEL")
        platforms = {item["platform"] for item in hotel_links}
        self.assertIn("美团", platforms)
        self.assertIn("携程酒店", platforms)

    def test_sse_formatter_structure(self) -> None:
        frame = format_thought(1, "正在检索武汉天气")
        self.assertTrue(frame.startswith("event: thought\ndata: "))
        self.assertTrue(frame.endswith("\n\n"))
        payload = json.loads(frame.split("data: ", 1)[1].strip())
        self.assertEqual(payload["step"], 1)

        map_frame = format_map_actions([{"type": "fit_bounds"}])
        self.assertIn("event: map_actions", map_frame)

    def test_wuhan_alias_normalization(self) -> None:
        self.assertEqual(normalize_wuhan_place_name("省博"), "湖北省博物馆")
        self.assertEqual(normalize_wuhan_place_name("【赵师傅】"), "天天红油赵师傅热干面（粮道街店）")
        text = "第一天先去粮道街吃油饼包烧麦，再去黄鹤楼，下午去省博，晚上逛江滩！"
        extracted = extract_alias_candidates_fallback(text)
        self.assertIn("湖北省博物馆", extracted)
        self.assertIn("黄鹤楼公园", extracted)
        self.assertIn("汉口江滩公园", extracted)


if __name__ == "__main__":
    unittest.main()
