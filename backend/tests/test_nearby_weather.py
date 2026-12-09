"""周边检索（餐饮/住宿/交通/停车）、天气与雨天室内替补的单元测试.

独立成文件，避免与 test_a_spatial.py 产生合并冲突。
运行：python -m unittest discover -s backend/tests -v
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.routers.spatial import _to_nearby_item  # noqa: E402
from app.spatial_engine.amap_client import (  # noqa: E402
    AmapClient,
    NEARBY_KIND_SPECS,
    parse_nearby_poi,
)


def _settings():
    return SimpleNamespace(AMAP_WEB_SERVICE_KEY="test-key", AMAP_QPS_LIMIT=3)


class TestParseNearbyPoi(unittest.TestCase):
    """高德 biz_ext 字段类型不统一，解析必须逐字段容错."""

    def test_rating_cost_open_time_from_biz_ext(self):
        poi = {
            "id": "B0FFTEST01",
            "name": "赵师傅油饼包烧麦",
            "address": "粮道街139号",
            "location": "114.305100,30.547200",
            "distance": "180",
            "type": "餐饮服务;中餐厅;中餐厅",
            "typecode": "050100",
            "tel": "027-88888888",
            "biz_ext": {"rating": "4.7", "cost": "6.00", "open_time": "06:00-13:00"},
        }
        item = parse_nearby_poi(poi, "food")
        self.assertEqual(item["poiId"], "B0FFTEST01")
        self.assertEqual(item["rating"], 4.7)
        self.assertEqual(item["cost"], 6.0)
        self.assertEqual(item["openHours"], "06:00-13:00")
        self.assertEqual(item["distance"], 180)
        self.assertEqual(item["typeLabel"], "中餐厅")
        self.assertEqual(item["nodeType"], "FOOD")
        self.assertEqual(item["location"], {"lng": 114.3051, "lat": 30.5472})

    def test_empty_list_fields_become_none_not_zero(self):
        """高德用空列表表示无值；不能把「没有房价」解析成 0 元."""
        poi = {
            "id": "B0FFTEST02",
            "name": "某酒店",
            "address": [],
            "location": "114.283500,30.582000",
            "distance": [],
            "type": "住宿服务;宾馆酒店;宾馆酒店",
            "biz_ext": {"rating": "4.6", "cost": [], "open_time": []},
        }
        item = parse_nearby_poi(poi, "hotel")
        self.assertEqual(item["rating"], 4.6)
        self.assertIsNone(item["cost"])
        self.assertEqual(item["openHours"], "")
        self.assertIsNone(item["distance"])
        self.assertEqual(item["address"], "武汉市")
        self.assertEqual(item["nodeType"], "HOTEL")

    def test_invalid_location_returns_none(self):
        self.assertIsNone(parse_nearby_poi({"name": "无坐标", "location": []}, "food"))
        self.assertIsNone(parse_nearby_poi({"name": "", "location": "114.3,30.5"}, "food"))
        self.assertIsNone(parse_nearby_poi({"name": "坏坐标", "location": "abc"}, "food"))

    def test_all_kinds_have_node_type(self):
        poi = {"id": "x", "name": "n", "location": "114.3,30.5", "type": "交通设施服务;地铁站"}
        for kind, spec in NEARBY_KIND_SPECS.items():
            with self.subTest(kind=kind):
                self.assertEqual(parse_nearby_poi(poi, kind)["nodeType"], spec["nodeType"])


class TestNearbyKindQuery(unittest.IsolatedAsyncioTestCase):
    async def test_kind_maps_to_correct_typecode_and_sortrule(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            for kind, expected_types in [
                ("food", "050000"),
                ("hotel", "100000"),
                ("transit", "150500|150700"),
                ("parking", "150900"),
            ]:
                with self.subTest(kind=kind):
                    client = AmapClient()
                    captured = {}

                    async def fake_request(path, params, _c=captured):
                        _c.update(params)
                        return {"status": "1", "pois": []}

                    client._request = fake_request  # type: ignore[assignment]
                    await client.search_nearby_kind(114.3025, 30.5446, kind=kind, radius_m=1200, limit=6)
                    self.assertEqual(captured["types"], expected_types)
                    self.assertEqual(captured["radius"], 1200)
                    self.assertEqual(captured["offset"], 6)
                    self.assertEqual(captured["extensions"], "all")
                    expected_sort = "weight" if kind in ("food", "hotel") else "distance"
                    self.assertEqual(captured["sortrule"], expected_sort)

    async def test_breakfast_uses_hot_dry_noodle_keyword(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()
            captured = {}

            async def fake_request(path, params):
                captured.clear()
                captured.update(params)
                return {"status": "1", "pois": []}

            client._request = fake_request  # type: ignore[assignment]
            await client.search_nearby_kind(114.3025, 30.5446, kind="food", meal_slot="BREAKFAST")
            self.assertEqual(captured.get("keywords"), "热干面")
            await client.search_nearby_kind(114.3025, 30.5446, kind="food", meal_slot="LUNCH")
            self.assertNotIn("keywords", captured)

    async def test_failed_request_returns_empty_list(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()

            async def fake_request(path, params):
                client.last_error = "AMAP_RATE_LIMIT"
                return None

            client._request = fake_request  # type: ignore[assignment]
            self.assertEqual(await client.search_nearby_kind(114.3, 30.5, kind="food"), [])
            self.assertEqual(client.last_error, "AMAP_RATE_LIMIT")


class TestWeather(unittest.IsolatedAsyncioTestCase):
    CASTS = [
        {"date": "2026-12-09", "week": "3", "dayweather": "小雨", "nightweather": "阴",
         "daytemp": "4", "nighttemp": "1", "daywind": "北", "daypower": "1-3"},
        {"date": "2026-12-10", "week": "4", "dayweather": "晴", "nightweather": "晴",
         "daytemp": "9", "nighttemp": "2", "daywind": "南", "daypower": "1-3"},
        {"date": "2026-12-12", "week": "6", "dayweather": "中雨", "nightweather": "小雨",
         "daytemp": "7", "nighttemp": "3", "daywind": "东", "daypower": "1-3"},
    ]

    async def test_rain_detection_and_date_match(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()

            async def fake_request(path, params):
                return {"status": "1", "forecasts": [{"city": "武汉市", "casts": self.CASTS}]}

            client._request = fake_request  # type: ignore[assignment]
            data = await client.get_weather(target_date="2026-12-10")
            self.assertEqual(data["source"], "amap")
            self.assertTrue(data["dateMatched"])
            self.assertEqual(data["today"]["date"], "2026-12-10")
            self.assertFalse(data["isRainy"])
            self.assertEqual(data["rainDates"], ["2026-12-09", "2026-12-12"])
            self.assertTrue(data["hasRainAlert"])

    async def test_rainy_today(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()

            async def fake_request(path, params):
                return {"status": "1", "forecasts": [{"casts": self.CASTS}]}

            client._request = fake_request  # type: ignore[assignment]
            data = await client.get_weather(target_date="2026-12-09")
            self.assertTrue(data["isRainy"])
            self.assertEqual(data["today"]["dayWeather"], "小雨")

    async def test_date_out_of_forecast_range_falls_back_to_nearest(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()

            async def fake_request(path, params):
                return {"status": "1", "forecasts": [{"casts": self.CASTS}]}

            client._request = fake_request  # type: ignore[assignment]
            data = await client.get_weather(target_date="2026-12-20")
            self.assertFalse(data["dateMatched"])
            self.assertEqual(data["today"]["date"], "2026-12-09")
            self.assertEqual(data["requestedDate"], "2026-12-20")

    async def test_unavailable_returns_fallback_without_fake_data(self):
        with patch("app.spatial_engine.amap_client.get_settings", return_value=_settings()):
            client = AmapClient()

            async def fake_request(path, params):
                client.last_error = "AMAP_RATE_LIMIT"
                return None

            client._request = fake_request  # type: ignore[assignment]
            data = await client.get_weather()
            self.assertEqual(data["source"], "fallback")
            self.assertEqual(data["casts"], [])
            self.assertIsNone(data["today"])
            self.assertFalse(data["hasRainAlert"])


class TestNearbyPostgisRow(unittest.IsolatedAsyncioTestCase):
    def test_postgis_row_converted_to_same_shape_as_amap(self):
        row = {
            "id": 12,
            "amap_poi_id": "WH_SEED_012",
            "name": "湖锦酒楼",
            "address": "武昌区",
            "avg_cost": 88,
            "rating": 4.5,
            "zone_code": "WUCHANG",
            "dist_m": 420,
            "lng": 114.31,
            "lat": 30.55,
        }
        item = _to_nearby_item(row, "food")
        self.assertEqual(item["poiId"], "WH_SEED_012")
        self.assertEqual(item["rating"], 4.5)
        self.assertEqual(item["cost"], 88.0)
        self.assertEqual(item["distance"], 420)
        self.assertEqual(item["nodeType"], "FOOD")
        self.assertEqual(item["source"], "postgis")
        self.assertEqual(item["location"], {"lng": 114.31, "lat": 30.55})

    def test_row_without_amap_id_falls_back_to_local_id(self):
        item = _to_nearby_item({"id": 7, "name": "某酒店", "dist_m": 100, "lng": 114.3, "lat": 30.5}, "hotel")
        self.assertEqual(item["poiId"], "local_7")
        self.assertEqual(item["nodeType"], "HOTEL")
        self.assertIsNone(item["rating"])


if __name__ == "__main__":
    unittest.main()
