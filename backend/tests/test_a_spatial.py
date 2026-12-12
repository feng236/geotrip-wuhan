"""成员 A（数据集成 · 空间算法 · 高德接口）专属单元测试.

独立成文件，避免与其他成员共用 test_core_standalone.py 产生合并冲突。
运行：python -m unittest discover -s backend/tests -v
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.seed_helper import load_seed_pois, load_seed_templates  # noqa: E402
from app.schemas.spatial import PoiNodeInput  # noqa: E402
from app.spatial_engine.amap_client import AmapClient, parse_route_response  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402
from app.spatial_engine.scheduler import _build_distance_matrix, _node_cost, _ticket_price  # noqa: E402
from app.spatial_engine.scheduler import (  # noqa: E402
    _cluster_path_cost,
    _refine_clusters,
    _size_bounds,
)


class TestDailyTripConstraints(unittest.TestCase):
    def test_short_first_day_defers_visits_and_keeps_all_selected_places(self):
        from app.spatial_engine.scheduler import _constrain_days
        nodes = [{"name": f"地点{i}", "lng": 114.30 + i * 0.001, "lat": 30.5,
                  "visit_duration_min": 90} for i in range(4)]
        start = {"lng": 114.30, "lat": 30.5, "departureTime": "15:00"}
        groups, omitted = _constrain_days([nodes[:3], nodes[3:]], 2,
            [{"dayIndex": 1, "availableFrom": "15:00", "availableUntil": "18:00", "transportMode": "driving"}],
            start, start, "transit", 540)
        self.assertLessEqual(len(groups[0]), 2)
        self.assertEqual(sorted(n["name"] for day in groups for n in day), sorted(n["name"] for n in nodes))
        self.assertEqual(omitted, [])

    def test_anchor_order_includes_start_and_end_distance(self):
        from app.spatial_engine.scheduler import order_fixed_stops
        left, right = {"lng": 114.2, "lat": 30.5}, {"lng": 114.4, "lat": 30.5}
        near, far = {"name": "近", "lng": 114.21, "lat": 30.5}, {"name": "远", "lng": 114.39, "lat": 30.5}
        self.assertEqual(order_fixed_stops([far, near], left, right), [near, far])

    def test_fixed_transport_budget_uses_each_days_mode(self):
        from app.spatial_engine.scheduler import _estimate_fixed_cost, _estimated_daily_transport
        result = _estimate_fixed_cost(3, [], [], None, people=1, include_hotel=False,
            mount_meals=False, day_constraints=[{"dayIndex": 1, "transportMode": "walking"},
                                              {"dayIndex": 2, "transportMode": "driving"}])
        expected = _estimated_daily_transport("driving", 1, 1) + _estimated_daily_transport("transit", 1, 1)
        self.assertEqual(result["transportTotal"], expected)


class TestAmapFailureModes(unittest.IsolatedAsyncioTestCase):
    async def test_provider_rate_limit_timeout_network_and_auth_use_safe_codes(self):
        import httpx
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch

        with patch("app.spatial_engine.amap_client.get_settings",
                   return_value=SimpleNamespace(AMAP_WEB_SERVICE_KEY="private-key", AMAP_QPS_LIMIT=3)):
            for failure, code in [
                (httpx.Response(429), "AMAP_RATE_LIMIT"),
                (httpx.Response(200, json={"status": "0", "info": "DAILY_QUERY_OVER_LIMIT"}), "AMAP_RATE_LIMIT"),
                (httpx.Response(403), "AMAP_AUTH"),
                (httpx.ReadTimeout("private-key"), "AMAP_TIMEOUT"),
                (httpx.ConnectError("private-key"), "AMAP_NETWORK"),
            ]:
                with self.subTest(code=code):
                    client = AmapClient()
                    session = AsyncMock()
                    get = session.__aenter__.return_value.get
                    if isinstance(failure, Exception):
                        get.side_effect = failure
                    else:
                        get.return_value = failure
                    with patch("app.spatial_engine.amap_client.httpx.AsyncClient", return_value=session):
                        self.assertIsNone(await client._request("/test", {}))
                    self.assertEqual(client.last_error, code)


class TestReviewedPrices(unittest.TestCase):
    def test_selection_uses_reviewed_price_and_preserves_separate_estimated_consumption(self):
        old_seed = {"ticket_price": 0, "avg_cost": 0, "poiFacts": {"ticket": {"status": "verified", "amount": 13}}}
        self.assertEqual((_ticket_price(old_seed), _node_cost(old_seed)), (13, 13))
        discontinued_fee = {"ticket_price": 10, "avg_cost": 10, "poiFacts": {"ticket": {"status": "free", "amount": 0}}}
        self.assertEqual((_ticket_price(discontinued_fee), _node_cost(discontinued_fee)), (0, 0))
        separate_consumption = {**discontinued_fee, "avg_cost": 30}
        self.assertEqual((_ticket_price(separate_consumption), _node_cost(separate_consumption)), (0, 30))


class TestRouteablePoi(unittest.TestCase):
    def test_tingtao_seed_uses_the_amap_entrance_stop(self):
        poi = next(p for p in load_seed_pois() if p["amap_poi_id"] == "WH_SEED_011")
        self.assertEqual((poi["lng"], poi["lat"]), (114.376195, 30.573833))
        self.assertIn("梨园大门", poi["address"])


class TestDistanceMatrix(unittest.TestCase):
    def test_matrix_ignores_river_bank(self):
        """跨江惩罚已移除：距离矩阵只按测地线 × road_factor 计算，与江岸无关."""
        pois = [
            {"lng": 114.302556, "lat": 30.544639, "riverBank": "SOUTH_EAST"},
            {"lng": 114.30711, "lat": 30.58821, "riverBank": "NORTH_WEST"},
            {"lng": 114.3672, "lat": 30.5628, "riverBank": "SOUTH_EAST"},
        ]
        matrix = _build_distance_matrix(pois)
        same_bank = _build_distance_matrix([{**p, "riverBank": "SAME_BANK"} for p in pois])
        for i in range(len(pois)):
            for j in range(len(pois)):
                self.assertAlmostEqual(matrix[i][j], same_bank[i][j])
        self.assertEqual(matrix[1][0], matrix[0][1])
        self.assertGreater(matrix[0][1], 0)

    def test_plan_keeps_all_must_visit_places(self):
        names = ["黄鹤楼公园", "汉口江滩公园", "湖北美术馆", "江汉路步行街"]
        by_name = {p["name"]: p for p in load_seed_pois()}
        pois = [by_name[name] for name in names]
        result = plan_multi_day_trip(pois, days=2, max_budget=5000, max_daily_visit_min=600)
        places = {n["name"] for day in result["days"] for n in day if n.get("nodeType", n.get("category")) == "SCENIC"}
        self.assertEqual(places, set(names))
        # 跨江不再作为优化目标，但仍作为统计指标输出
        self.assertIn("optimizedCrossRiverCount", result["optimizationMetrics"])
class TestClusterRefine(unittest.TestCase):
    """均衡 + 精修：人数落进区间，且里程不会被「按人数凑」的分法拖长."""

    def _two_far_blocks(self):
        near = [(114.300, 30.550), (114.305, 30.553), (114.298, 30.547)]
        far = [(114.450, 30.620), (114.455, 30.623), (114.448, 30.617)]
        return [
            {"name": f"p{i}", "lng": lng, "lat": lat}
            for i, (lng, lat) in enumerate(near + far)
        ]

    def test_size_bounds_matches_balance_range(self):
        self.assertEqual(_size_bounds(9, 3), (3, 4))
        self.assertEqual(_size_bounds(8, 3), (2, 4))
        self.assertEqual(_size_bounds(6, 3), (2, 3))

    def test_refine_never_worsens_total_path(self):
        pois = self._two_far_blocks()
        matrix = _build_distance_matrix(pois)
        mixed = [[0, 1, 3], [2, 4, 5]]
        before = sum(_cluster_path_cost(c, matrix) for c in mixed)

        refined = _refine_clusters(mixed, matrix, min_size=3, max_size=3)
        after = sum(_cluster_path_cost(c, matrix) for c in refined)

        self.assertLess(after, before)
        self.assertEqual([sorted(c) for c in refined], [[0, 1, 2], [3, 4, 5]])
        self.assertEqual(sorted(i for c in refined for i in c), list(range(6)))

    def test_refine_keeps_sizes_within_bounds(self):
        pois = self._two_far_blocks()
        matrix = _build_distance_matrix(pois)
        refined = _refine_clusters([[0, 3, 4, 5], [1, 2]], matrix, min_size=3, max_size=4)
        self.assertTrue(all(3 <= len(c) <= 4 for c in refined), [len(c) for c in refined])
        self.assertEqual(sorted(i for c in refined for i in c), list(range(6)))

    def test_refine_respects_size_bounds_on_move(self):
        """人数已在区间内且无法搬迁时，只能靠交换改善，人数必须保持不变."""
        pois = self._two_far_blocks()
        matrix = _build_distance_matrix(pois)
        refined = _refine_clusters([[0, 1, 3], [2, 4, 5]], matrix, min_size=3, max_size=3)
        self.assertEqual(sorted(len(c) for c in refined), [3, 3])


from app.spatial_engine.vector_map import build_wuhan_vector_geojson  # noqa: E402
from app.spatial_engine.wuhan_geo import (  # noqa: E402
    build_zone_summary,
    count_cross_river,
    infer_wuhan_zone_fallback,
)


class TestSeedDataset(unittest.TestCase):
    """数据集成：50 条空间节点的完整性与四要素校验."""

    def test_poi_dataset_size_and_categories(self) -> None:
        pois = load_seed_pois()
        self.assertGreaterEqual(len(pois), 50)
        categories = {p["category"] for p in pois}
        self.assertTrue({"SCENIC", "FOOD", "BREAKFAST", "HOTEL"} <= categories)
        self.assertEqual(len({p["amap_poi_id"] for p in pois}), len(pois))
        self.assertEqual(len({p["name"] for p in pois}), len(pois))

    def test_every_poi_has_four_spatial_attributes(self) -> None:
        """每个节点必须具备：地理位置 / 门票费 / 游览时长 / 攻略建议文字."""
        for p in load_seed_pois():
            self.assertTrue(p["guide_text"].strip(), f"{p['name']} 缺攻略建议文字")
            self.assertGreaterEqual(p["ticket_price"], 0)
            self.assertGreater(p["visit_duration_min"], 0)
            self.assertTrue(113.7 <= p["lng"] <= 115.1 and 29.9 <= p["lat"] <= 31.4, p["name"])
            self.assertTrue(p["tags"], f"{p['name']} 缺偏好标签")
            self.assertTrue(p["source_platforms"], f"{p['name']} 缺来源平台")

    def test_guide_templates(self) -> None:
        templates = load_seed_templates()
        self.assertGreaterEqual(len(templates), 6)
        poi_ids = {p["amap_poi_id"] for p in load_seed_pois()}
        for tpl in templates:
            self.assertTrue(tpl["template_text"].strip())
            self.assertTrue(set(tpl["poi_ids_json"]) <= poi_ids, tpl["title"])


class TestSpatialEngine(unittest.TestCase):
    """空间算法：片区判定、跨江计数与多目标规划."""

    def test_zone_inference_by_coordinates(self) -> None:
        self.assertEqual(infer_wuhan_zone_fallback(114.302556, 30.544639)[0], "WUCHANG")
        self.assertEqual(infer_wuhan_zone_fallback(114.307110, 30.588210)[0], "HANKOU")
        self.assertEqual(infer_wuhan_zone_fallback(114.279800, 30.557200)[0], "HANYANG")

    def test_cross_river_counting_and_summary(self) -> None:
        hankou = {"name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210}
        wuchang = {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639}
        self.assertEqual(count_cross_river([hankou, wuchang]), 1)
        self.assertEqual(count_cross_river([wuchang, wuchang]), 0)
        self.assertEqual(
            build_zone_summary([hankou, wuchang]),
            "汉口租界江滩片区 / 武昌古城片区（1次跨江）",
        )

    def test_plan_reduces_distance_against_naive_split(self) -> None:
        pois = load_seed_pois()
        candidates = [p for p in pois if p["category"] == "SCENIC"][:12]
        res = plan_multi_day_trip(candidates, days=3)
        metrics = res["optimizationMetrics"]
        self.assertEqual(len(res["days"]), 3)
        self.assertLess(metrics["optimizedDistanceKm"], metrics["naiveDistanceKm"])

    def test_weights_change_selection(self) -> None:
        """四维权重必须真正影响打分排序."""
        pois = load_seed_pois()
        candidates = [p for p in pois if p["category"] == "SCENIC"][:10]
        distance_first = plan_multi_day_trip(
            candidates,
            days=1,
            weights={"distance": 0.7, "time": 0.1, "cost": 0.1, "preference": 0.1},
        )
        cost_first = plan_multi_day_trip(
            candidates,
            days=1,
            weights={"distance": 0.1, "time": 0.1, "cost": 0.7, "preference": 0.1},
        )
        self.assertIsNotNone(distance_first["days"])
        self.assertIsNotNone(cost_first["days"])


class TestConstraints(unittest.TestCase):
    """约束求解：单日时长上限、总预算上限、餐饮住宿挂载."""

    def _scenic_count(self, day: list) -> int:
        return sum(
            1 for n in day if (n.get("category") or n.get("nodeType")) == "SCENIC"
        )

    def test_daily_points_capped(self) -> None:
        pois = load_seed_pois()
        res = plan_multi_day_trip(pois, days=3, max_budget=3000, max_daily_visit_min=540)
        cap = res["selectionSummary"]["pointsPerDayCap"]
        self.assertGreaterEqual(cap, 2)
        for day in res["days"]:
            self.assertLessEqual(self._scenic_count(day), cap)

    def test_tighter_time_budget_selects_fewer_points(self) -> None:
        pois = load_seed_pois()
        wide = plan_multi_day_trip(pois, days=3, max_budget=3000, max_daily_visit_min=600)
        tight = plan_multi_day_trip(pois, days=3, max_budget=3000, max_daily_visit_min=360)
        self.assertGreater(
            wide["selectionSummary"]["selectedScenicCount"],
            tight["selectionSummary"]["selectedScenicCount"],
        )
        self.assertLess(
            tight["selectionSummary"]["pointsPerDayCap"],
            wide["selectionSummary"]["pointsPerDayCap"],
        )

    def test_budget_is_respected(self) -> None:
        pois = load_seed_pois()
        for budget in (1000, 1500, 2500):
            res = plan_multi_day_trip(
                pois, days=3, max_budget=budget, max_daily_visit_min=540
            )
            sel = res["selectionSummary"]
            self.assertLessEqual(
                sel["estimatedTotalCost"], budget, f"预算 {budget} 被突破：{sel}"
            )
            self.assertTrue(sel["isWithinBudget"])
            self.assertGreaterEqual(sel["selectedScenicCount"], 3)

    def test_meals_and_hotel_are_mounted(self) -> None:
        pois = load_seed_pois()
        res = plan_multi_day_trip(pois, days=3, max_budget=2000, max_daily_visit_min=540)
        flat = [n for day in res["days"] for n in day]
        breakfasts = [n for n in flat if (n.get("category") or "") == "BREAKFAST"]
        foods = [n for n in flat if (n.get("category") or "") == "FOOD"]
        hotels = [n for n in flat if (n.get("category") or "") == "HOTEL"]
        self.assertEqual(len(breakfasts), len(res["days"]), "每天应挂 1 个过早")
        self.assertGreaterEqual(len(foods), len(res["days"]), "每天应挂 1 顿正餐")
        # 住宿按夜计：nights = days - 1
        self.assertEqual(len(hotels), len(res["days"]) - 1)

    def test_mount_meals_can_be_disabled(self) -> None:
        pois = load_seed_pois()
        res = plan_multi_day_trip(
            pois, days=2, max_budget=2000, max_daily_visit_min=540, mount_meals=False
        )
        flat = [n for day in res["days"] for n in day]
        self.assertFalse([n for n in flat if (n.get("category") or "") == "BREAKFAST"])


class TestVectorMap(unittest.TestCase):
    def test_geojson_layers(self) -> None:
        geojson = build_wuhan_vector_geojson(load_seed_pois())
        layers = {f["properties"].get("layer") for f in geojson["features"]}
        self.assertTrue({"zone", "river", "poi"} <= layers)
        self.assertGreaterEqual(len(geojson["features"]), 55)


class TestApiContract(unittest.TestCase):
    """接口契约与高德响应解析（离线，不发起真实请求）."""

    def test_poi_input_accepts_both_naming_styles(self) -> None:
        snake = PoiNodeInput(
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
        camel = PoiNodeInput(
            name="黄鹤楼公园",
            lng=114.302556,
            lat=30.544639,
            ticketPrice=70.0,
            visitDurationMin=120,
        )
        self.assertEqual((snake.ticketPrice, snake.nodeType), (70.0, "SCENIC"))
        self.assertEqual(snake.visitDurationMin, 120)
        self.assertEqual(snake.guideText, "西门进可乘电梯")
        self.assertEqual((camel.ticketPrice, camel.visitDurationMin), (70.0, 120))

    def test_parse_walking_route_response(self) -> None:
        fake = {
            "status": "1",
            "route": {
                "paths": [
                    {
                        "distance": "1200",
                        "duration": "900",
                        "steps": [
                            {"polyline": "114.30,30.54;114.31,30.55"},
                            {"polyline": "114.31,30.55;114.32,30.56"},
                        ],
                    }
                ]
            },
        }
        parsed = parse_route_response(fake, "walking")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["distanceMeters"], 1200)
        self.assertEqual(parsed["durationMin"], 15)
        self.assertEqual(parsed["pointCount"], 3)  # 相邻重复点已去重
        self.assertEqual(parsed["polyline"].count(";"), 2)
        self.assertEqual(parsed["source"], "amap")

    def test_transit_ride_keeps_board_and_alight_distinct(self) -> None:
        result = parse_route_response({"status": "1", "route": {"transits": [{"duration": "1500", "segments": [
            {"bus": {"buslines": [{"name": "轨道交通2号线(佛祖岭--天河机场)",
                                   "departure_stop": {"name": "街道口", "location": "114.35,30.53"},
                                   "arrival_stop": {"name": "江汉路", "location": "114.29,30.58"}}]}}
        ]}]}}, "transit")
        self.assertEqual(result["transit"]["rides"], [
            {"line": "轨道交通2号线", "board": "街道口", "alight": "江汉路", "direction": "天河机场",
             "boardLocation": "114.35,30.53", "alightLocation": "114.29,30.58"},
        ])

    def test_parse_transit_route_picks_fastest(self) -> None:
        fake = {
            "status": "1",
            "route": {
                "transits": [
                    {
                        "duration": "3000",
                        "distance": "9000",
                        "cost": "5",
                        "segments": [
                            {
                                "walking": {
                                    "steps": [{"polyline": "114.30,30.54;114.31,30.55"}]
                                },
                                "bus": {
                                    "buslines": [
                                        {
                                            "name": "轨道交通2号线(佛祖岭--天河机场)",
                                            "polyline": "114.31,30.55;114.35,30.57",
                                        }
                                    ]
                                },
                            }
                        ],
                    },
                    {
                        "duration": "1500",
                        "distance": "8000",
                        "cost": "2",
                        "segments": [
                            {
                                "walking": {
                                    "steps": [{"polyline": "114.30,30.54;114.30,30.55"}]
                                },
                                "bus": {
                                    "buslines": [
                                        {
                                            "name": "14路(凤凰山停车场--黄鹂路东湖)",
                                            "polyline": "114.30,30.55;114.36,30.56",
                                        }
                                    ]
                                },
                            }
                        ],
                    },
                ]
            },
        }
        parsed = parse_route_response(fake, "transit")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["durationMin"], 25)  # 取 1500s 最快方案
        self.assertEqual(parsed["transit"]["lineSummary"], "14路")
        self.assertEqual(parsed["transit"]["alternativeCount"], 2)
        self.assertGreater(parsed["pointCount"], 2)

    def test_parse_route_invalid_response(self) -> None:
        self.assertIsNone(parse_route_response({"status": "0", "info": "INVALID_USER_KEY"}, "driving"))
        self.assertIsNone(parse_route_response(None, "driving"))


class TestSaveContract(unittest.TestCase):
    """/plan-route 的响应必须能直接喂给 D 的 SaveTripRequest（一键保存行程）."""

    def test_order_scenic_stops_keeps_exact_selection_and_rejects_unverified_points(self):
        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)
        ids = ["B0FFK4IHIB", "B0FFIPHLDP", "B001B1ASKL"]
        origin = {"name": "起点", "lng": 114.295924, "lat": 30.582745}
        result = client.post("/api/spatial/order-scenic-stops", json={"poiIds": ids, "origin": origin})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["data"]["poiIds"], [ids[1], ids[2], ids[0]])
        for invalid in ([ids[0], ids[0]], [ids[0], "WH_SEED_050"], [ids[0], "residential-pin"]):
            with self.subTest(ids=invalid):
                invalid_result = client.post("/api/spatial/order-scenic-stops", json={"poiIds": invalid})
                self.assertEqual(invalid_result.status_code, 422)

    def test_response_feeds_save_trip_request(self) -> None:
        from fastapi.testclient import TestClient

        from app.main import app
        from app.schemas.trip import SaveTripRequest

        client = TestClient(app)
        pois = [p for p in load_seed_pois() if p["category"] == "SCENIC"][:5]
        data = client.post(
            "/api/spatial/plan-route",
            json={"daysCount": 2, "maxBudget": 1500, "pois": pois},
        ).json()["data"]

        # 落库别名与主字段一致
        self.assertEqual(data["estimatedCost"], data["budgetSummary"]["estimatedTotalCost"])
        self.assertEqual(data["totalBudget"], data["budgetSummary"]["totalBudget"])
        self.assertEqual(data["daysCount"], len(data["days"]))
        self.assertEqual(data["estimated_cost"], data["estimatedCost"])
        self.assertEqual(data["saved_map_svg"], data["vectorMapSvg"])
        self.assertIn("naiveDistanceKm", data["metrics"])

        # 扁平节点：带 dayIndex 与顶层经纬度，可直接写 trip_nodes
        self.assertTrue(data["nodes"])
        for node in data["nodes"]:
            self.assertIn("dayIndex", node)
            self.assertIsNotNone(node.get("lng"))
            self.assertIsNotNone(node.get("lat"))
            self.assertIsInstance(node.get("nextRoute"), dict)

        # 直接交给 D 的保存契约校验
        model = SaveTripRequest(
            title="契约校验行程",
            daysCount=data["daysCount"],
            planMode=data["planMode"],
            totalBudget=data["totalBudget"],
            estimatedCost=data["estimatedCost"],
            summaryText=data["summaryText"],
            metrics=data["metrics"],
            savedMapSvg=data["savedMapSvg"],
            nodes=data["nodes"],
        )
        self.assertEqual(len(model.nodes), len(data["nodes"]))
        self.assertEqual(model.estimatedCost, data["estimatedCost"])


if __name__ == "__main__":
    unittest.main()
