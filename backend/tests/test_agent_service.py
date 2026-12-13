import asyncio
import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.agent_service.intent_service import explicit_intent, TravelIntent, UnsupportedDestinationError
from app.agent_service.travelogue_extractor import (
    extract_alias_candidates_fallback, extract_place_mentions, expired_activities, extract_travelogue)
from app.agent_service.travel_tools import resolve_places
from app.agent_service import planner_service as service
from app.services.itinerary import assemble_formatted_days
from app.agent_service.llm_client import LlmClient, LlmUnavailableError

REAL_NOTE = """本人在武汉招待朋友已有SOP（秋天P人版）
Day 1：湖北省博物馆+东湖（听涛景区）+八一路
上午 睡到自然醒 11:00前进入省博 看展品：越王勾践剑、曾侯乙编钟。
现在湖北省博物馆有新开的展<克里姆林宫的瑰宝>80r
展期：2026.7.20-10.25
129件沙俄皇室珍宝，以彼得一世、叶卡捷琳娜二世为主线。
中午12:30 从省博出来后 直接到东湖听涛景区，骑行10分钟，骑车环湖。
下午17:30 去八一路东湖新村，尝尝武汉大学生吃的！
晚上20:00 附近找家小酒馆。
Day 2：黄鹤楼+昙华林+黎黄陂路
在武汉过早随机挑选居民楼楼下人多的小店，热干面+面窝+豆腐脑。
上午9:30从西门入园。中午11:00沿着昙华林旁边的胭脂路逛到粮道街。
下午14:00坐地铁2号线过江到江汉路站，先去黎黄陂路、巴公房子。
然后去武汉快活里剧场看沉浸式喜剧《风声鹤立》。晚上在江汉二路吃大排档，逛黎黄陂路创业集市。
tips：省博建议提前预约；克里姆林宫的瑰宝票与省博互通；看《风声鹤立》要提前买票。
"""


class FakeLlm:
    def __init__(self, replies=(), configured=False):
        self.replies = iter(replies)
        self.configured = configured

    def is_configured(self):
        return self.configured

    async def complete_json(self, *args, validator=None, schema=None):
        data = next(self.replies)
        if isinstance(data, Exception):
            raise data
        if validator:
            validator(data)
        return data


class TestIntent(unittest.TestCase):
    def test_breakfast_rules_only_apply_to_clear_clause(self):
        for text in ("别安排早餐", "不要安排早餐", "不用再安排早餐", "早饭不吃", "不想吃早餐"):
            self.assertIs(explicit_intent(text).get("needs_breakfast"), False, text)
        self.assertIs(explicit_intent("别安排太早，早餐还是要吃").get("needs_breakfast"), True)
        self.assertIs(explicit_intent("早餐自理").get("breakfast_self_service"), True)
        self.assertNotIn("needs_breakfast", explicit_intent("黄鹤楼附近早点多吗？"))

    def test_nearby_sightseeing_and_explicit_restrictions(self):
        for text in ("在武大和附近玩三天", "在武大周围逛三天", "推荐黄鹤楼周边景点", "不只去武大，还想在附近玩三天",
                     "只去武大附近玩三天", "不仅仅去武大，还想在附近逛三天"):
            self.assertTrue(explicit_intent(text).get("recommend_nearby"), text)
        for text in ("只去武大，附近玩三天", "武大附近玩三天，不推荐其他景点", "去黄鹤楼，推荐附近早餐", "住武大附近，武汉玩三天"):
            self.assertFalse(explicit_intent(text).get("recommend_nearby", False), text)
        self.assertEqual(explicit_intent("武大附近玩三天，半径500米")["nearby_radius_km"], .5)

    def test_checklist_arrival_return_and_remaining_days(self):
        cases = [
            ("我下午3点到武汉站，玩4天，一个人，第一天打车后面坐地铁，最后回武汉站", "武汉站", 4),
            ("从武汉站出发玩四天，第一天打车，之后都坐公交，最后返回武汉站，两个人", "武汉站", 4),
            ("12月20日从武昌站出发，玩三天，一个人，全程地铁，最后回武昌站", "武昌站", 3),
            ("武汉站出发，玩4天，第一天打车，其余地铁，最后回武汉站", "武汉站", 4),
        ]
        for prompt, station, count in cases:
            with self.subTest(prompt=prompt):
                intent = TravelIntent.model_validate(explicit_intent(prompt))
                self.assertEqual((intent.origin_name, intent.destination_name, intent.days), (station, station, count))
                if count == 4:
                    self.assertEqual([intent.mode_for_day(i) for i in range(1, 5)], ["driving", "transit", "transit", "transit"])
        intent = TravelIntent.model_validate(explicit_intent("玩四天，第一天打车，第二天步行，之后都坐地铁"))
        self.assertEqual([intent.mode_for_day(i) for i in range(1, 5)], ["driving", "walking", "transit", "transit"])
        self.assertNotIn("destination_name", explicit_intent("武汉一天，去回民街"))

    def test_station_round_trip_arrival_and_daily_transport_are_explicit(self):
        result = explicit_intent("我从武汉站出发，最后回到武汉站，玩四天，一个人，第一天打车，后面公交地铁，第一天下午三点左右到武汉。")
        intent = TravelIntent.model_validate(result)
        self.assertEqual((intent.days, intent.people, intent.origin_name, intent.destination_name),
                         (4, 1, "武汉站", "武汉站"))
        self.assertEqual([intent.mode_for_day(i) for i in range(1, 5)], ["driving", "transit", "transit", "transit"])
        self.assertEqual(intent.day_constraints[0].availableFrom, "15:00")

    def test_daily_modes_do_not_shorten_trip_and_support_all_three_modes(self):
        intent = TravelIntent.model_validate(explicit_intent("第一天步行，第二天打车，第三天公交地铁，玩三天"))
        self.assertEqual(intent.days, 3)
        self.assertEqual([intent.mode_for_day(i) for i in range(1, 4)], ["walking", "driving", "transit"])
        self.assertNotIn("origin_name", explicit_intent("从北京出发来武汉玩两天"))
    def test_destination_distinguishes_arrival_departure_and_street_names(self):
        from app.agent_service.intent_service import validate_destination
        for text in ("去北京玩三天", "上海", "从武汉去成都旅游", "去黄冈市玩两天", "武汉一天，第二天去长沙", "去张家界玩三天"):
            with self.subTest(text=text), self.assertRaises(UnsupportedDestinationError):
                validate_destination(text)
        for text in ("从北京到武汉玩三天", "上海出发来武汉", "我想去武汉市玩5天", "不去北京，只去武汉",
                     "在武汉逛北京路", "去南京大排档吃饭", "从张家界到武汉玩三天", "去黄鹤楼玩", "去不存在的公园玩"):
            with self.subTest(text=text):
                validate_destination(text)

    def test_relative_dates_use_china_date_and_cross_year(self):
        with patch("app.agent_service.intent_service.china_today", return_value=date(2026, 12, 31)):
            self.assertEqual(explicit_intent("明天武汉两日游")["start_date"], date(2027, 1, 1))
            self.assertEqual(explicit_intent("后天武汉一天")["start_date"], date(2027, 1, 2))

    def test_explicit_daily_limit_supports_hours_and_minutes(self):
        for text, minutes in [("每天最多玩4小时", 240), ("每日游览时间不超过4.5小时", 270),
                              ("单日最多240分钟", 240), ("每天最多四小时", 240)]:
            with self.subTest(text=text):
                self.assertEqual(TravelIntent.model_validate(explicit_intent(text)).max_daily_visit_min, minutes)

    def test_party_and_vague_pace_do_not_create_a_daily_limit(self):
        for text in ("带老人小孩，安排轻松一点", "两个人，武汉五天游", "不想太累"):
            with self.subTest(text=text):
                self.assertIsNone(TravelIntent.model_validate(explicit_intent(text)).max_daily_visit_min)

    def test_daily_limit_respects_spatial_interface_range(self):
        for minutes in (120, 800):
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                TravelIntent.model_validate(explicit_intent(f"每天最多{minutes}分钟"))

    def test_per_person_budget_and_transport(self):
        intent = TravelIntent.model_validate(explicit_intent("武汉两日游，两个人，人均预算800元，全程步行，住宿另算"))
        self.assertEqual((intent.days, intent.people, intent.total_budget), (2, 2, 1600))
        self.assertEqual(intent.transport_mode, "walking")
        self.assertFalse(intent.budget_includes_hotel)

    def test_total_budget_is_not_multiplied(self):
        intent = TravelIntent.model_validate(explicit_intent("三个人，3天，总预算1500元，公共交通"))
        self.assertEqual(intent.total_budget, 1500)

    def test_dates_and_transport(self):
        intent = TravelIntent.model_validate(explicit_intent("2026年12月12日和13日游玩，乘地铁过江"))
        self.assertEqual(intent.days, 2)
        self.assertEqual(intent.start_date, date(2026, 12, 12))

    def test_invalid_days_rejected(self):
        with self.assertRaises(ValueError):
            TravelIntent.model_validate(explicit_intent("武汉100天游"))

    def test_full_date_range_and_budget_suffix(self):
        intent = TravelIntent.model_validate(explicit_intent("2026-12-12至2026-12-13，2个人，预算800元/人"))
        self.assertEqual((intent.days, intent.total_budget), (2, 1600))

    def test_chinese_budget_is_computed(self):
        intent = TravelIntent.model_validate(explicit_intent("两个人，两天，人均八百元"))
        self.assertEqual(intent.total_budget, 1600)


class TestSpatialAdapter(unittest.TestCase):
    def test_explicit_daily_limit_reaches_a_and_unspecified_keeps_default(self):
        scenic = dict(service.load_seed_pois()[0])
        for limit in (None, 240):
            with self.subTest(limit=limit), patch.object(service, "plan_multi_day_trip",
                    return_value={"days": [[scenic]], "optimizationMetrics": {}}) as planner:
                service._spatial([scenic], TravelIntent(max_daily_visit_min=limit), None, [])
                if limit is None:
                    self.assertNotIn("max_daily_visit_min", planner.call_args.kwargs)
                else:
                    self.assertEqual(planner.call_args.kwargs["max_daily_visit_min"], limit)

    def test_enriches_nodes_mounted_by_a_without_mutating_result(self):
        added = {"name": "挂载餐饮", "lng": 114.31, "lat": 30.55, "category": "FOOD"}
        original = {"days": [[added]], "optimizationMetrics": {"algorithm": "A"}}
        with patch.object(service, "plan_multi_day_trip", return_value=original):
            days, metrics = service._spatial([added], TravelIntent(days=2), None, [])
        self.assertTrue(days[0][0]["riverBank"])
        self.assertTrue(days[0][0]["zoneCode"])
        self.assertEqual(len(days), 2)
        self.assertEqual(metrics, original["optimizationMetrics"])
        self.assertNotIn("riverBank", added)

    def test_unrequested_meals_are_not_added_and_requested_hotel_survives_shortening(self):
        scenic = dict(service.load_seed_pois()[0])
        hotel = next(dict(p) for p in service.load_seed_pois() if p["category"] == "HOTEL")
        extra = {"name": "未请求餐馆", "category": "FOOD", "lng": 114.31, "lat": 30.55}
        with patch.object(service, "plan_multi_day_trip", return_value={"days": [[scenic, extra]], "optimizationMetrics": {}}):
            days, _ = service._spatial([scenic, hotel], TravelIntent(days=3, needs_hotel=True), None, [])
        self.assertEqual(len(days), 3)
        self.assertEqual([p["name"] for d in days for p in d], [scenic["name"], hotel["name"]])
        self.assertTrue(all(p["riverBank"] for d in days for p in d))


class TestExtraction(unittest.TestCase):
    def test_short_day_marker_and_chinese_clocks_do_not_leak(self):
        mentions = extract_place_mentions("D1 上午九点半去黄鹤楼，再去昙华林；下午2：15到鄂省博。第2日 早上8点去东湖听涛")
        self.assertEqual([(m.day_index, m.start_time) for m in mentions],
                         [(1, "09:30"), (1, None), (1, "14:15"), (2, "08:00")])

    def test_longest_name_and_source_order(self):
        names = extract_alias_candidates_fallback("先看武大樱花，再去省博，最后黄鹤楼")
        self.assertEqual(names, ["武汉大学（樱花大道）", "湖北省博物馆", "黄鹤楼公园"])

    def test_street_not_replaced_by_restaurant(self):
        names = extract_alias_candidates_fallback("去粮道街随便吃点，再去黄鹤楼")
        self.assertIn("粮道街", names)
        self.assertFalse(any("赵师傅" in name for name in names))

    def test_station_and_negative_place(self):
        mentions = extract_place_mentions("坐地铁到江汉路站，去黎黄陂路，不去省博")
        self.assertEqual(mentions[0].role, "transit")
        self.assertNotIn("江汉路步行街", [m.name for m in mentions])
        self.assertNotIn("湖北省博物馆", [m.name for m in mentions])

    def test_real_note_keeps_days_and_does_not_invent_food_shop(self):
        mentions = extract_place_mentions(REAL_NOTE)
        museum = [m for m in mentions if m.name == "湖北省博物馆"]
        self.assertEqual(len(museum), 1)
        self.assertEqual(museum[0].day_index, 1)
        self.assertEqual(museum[0].start_time, "11:00")
        self.assertFalse(any("赵师傅" in m.name for m in mentions))
        self.assertFalse(any("樱花大道" in m.name for m in mentions))
        self.assertEqual([m for m in mentions if m.name == "黎黄陂路历史风貌街"][0].day_index, 2)

    def test_activity_expiry_and_invalid_date(self):
        expired = expired_activities(REAL_NOTE, date(2026, 12, 5))
        self.assertEqual(expired[0]["name"], "克里姆林宫的瑰宝")
        self.assertEqual(expired_activities(REAL_NOTE, date(2026, 9, 1)), [])
        self.assertEqual(expired_activities("《测试》展期：2026.2.30-2.31", date(2026, 12, 5)), [])

    def test_play_title_is_not_a_park(self):
        self.assertEqual(extract_alias_candidates_fallback("今天看喜剧《黄鹤楼》，没有安排景点"), [])


class AsyncServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_wuda_nearby_three_days_include_named_stop_and_local_recommendations(self):
        for configured in (False, True):
            with self.subTest(model=configured), \
                 patch.object(service, "LlmClient", return_value=FakeLlm([{"keywords": ["武大"]}], configured)):
                result = await service.generate_guide_by_prompt("我住武大附近，想在武大和附近玩三天，一个人，全程地铁")
            days = result["days"]
            self.assertTrue(all(any(n["nodeType"] == "SCENIC" for n in d["nodes"]) for d in days))
            nodes = [n for d in days for n in d["nodes"]]
            self.assertEqual(sum(n["name"] == "武汉大学（樱花大道）" for n in nodes), 1)
            self.assertGreater(len(nodes), 3)
            wuda = next(p for p in service.load_seed_pois() if p["name"] == "武汉大学（樱花大道）")
            self.assertTrue(all(service.haversine_km(wuda["lng"], wuda["lat"], n["location"]["lng"], n["location"]["lat"]) <= 5 for n in nodes))

    async def test_model_can_interpret_nearby_without_matching_a_fixed_phrase(self):
        reply = {"recommend_nearby": True, "nearby_anchor_names": ["武大"], "keywords": ["武大"]}
        with patch.object(service, "LlmClient", return_value=FakeLlm([reply], True)):
            result = await service.generate_guide_by_prompt("以武大为中心，别跑太远，给我安排三天")
        self.assertTrue(result["parsedIntent"]["recommend_nearby"])
        self.assertTrue(all(d["nodes"] for d in result["days"]))

    async def test_explicit_only_overrides_model_nearby_and_food_is_not_sightseeing(self):
        for text in ("只去武大，玩三天", "去武大，玩三天，不推荐其他景点"):
            with self.subTest(text=text), patch.object(service, "LlmClient", return_value=FakeLlm([
                    {"recommend_nearby": True, "keywords": ["武大"]}], True)):
                result = await service.generate_guide_by_prompt(text)
            self.assertFalse(result["parsedIntent"]["recommend_nearby"])
            self.assertEqual([n["name"] for d in result["days"] for n in d["nodes"]], ["武汉大学（樱花大道）"])
        result = await service.generate_guide_by_prompt("去黄鹤楼，武汉一天，推荐附近早餐")
        self.assertEqual([n["name"] for n in result["days"][0]["nodes"] if n["nodeType"] == "SCENIC"], ["黄鹤楼公园"])

    async def test_lodging_area_is_an_anchor_not_a_mandatory_visit(self):
        with patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as planner:
            await service.generate_guide_by_prompt("我住武大附近，在附近玩三天")
        wuda = next(p for p in planner.call_args.args[0] if p["name"] == "武汉大学（樱花大道）")
        self.assertTrue(wuda["optionalCandidate"])
        self.assertFalse(wuda.get("requiredVisit", False))

    async def test_nearby_radius_and_exclusions_do_not_expand_to_fill_empty_days(self):
        result = await service.generate_guide_by_prompt("武大附近玩三天，半径500米")
        self.assertEqual([n["name"] for d in result["days"] for n in d["nodes"]], ["武汉大学（樱花大道）"])
        self.assertTrue(any("当前范围" in w for w in result["warnings"]))
        result = await service.generate_guide_by_prompt("武大附近玩三天，不去省博")
        self.assertNotIn("湖北省博物馆", [n["name"] for d in result["days"] for n in d["nodes"]])

    async def test_ai_direct_gets_nearby_candidates_and_keeps_explicit_visit(self):
        wuda = next(p for p in service.load_seed_pois() if p["name"] == "武汉大学（樱花大道）")
        museum = next(p for p in service.load_seed_pois() if p["name"] == "湖北省博物馆")
        plan = {"days": [{"dayIndex": 1, "nodes": [{"poiId": wuda["amap_poi_id"], "startTime": "09:00", "visitDurationMin": 120}]},
                         {"dayIndex": 2, "nodes": [{"poiId": museum["amap_poi_id"], "startTime": "09:00", "visitDurationMin": 150}]}]}
        with patch.object(service, "LlmClient", return_value=FakeLlm([{}, plan], True)):
            result = await service.generate_guide_by_prompt("武大和附近玩两天", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "ai_direct")
        self.assertEqual(result["days"][1]["nodes"][0]["name"], "湖北省博物馆")

    async def test_ai_nearby_empty_day_is_completed_with_the_same_candidates(self):
        wuda = next(p for p in service.load_seed_pois() if p["name"] == "武汉大学（樱花大道）")
        plan = {"days": [{"dayIndex": i, "nodes": [{"poiId": wuda["amap_poi_id"], "startTime": "09:00", "visitDurationMin": 120}] if i == 1 else []}
                         for i in range(1, 4)]}
        with patch.object(service, "LlmClient", return_value=FakeLlm([{}, plan], True)):
            result = await service.generate_guide_by_prompt("武大和附近玩三天", plan_mode="ai_direct")
        self.assertTrue(all(d["nodes"] for d in result["days"]))
        self.assertEqual(result["planFallbackReason"], "AI_EMPTY_DAY")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")

    async def test_model_semantics_survive_missing_rule_and_form_remains_authoritative(self):
        from app.agent_service.intent_service import parse_intent
        prompt = "落地天河机场，玩四天，头一天叫车，余下公共交通，末日回汉口站"
        parsed = {"days": 4, "origin_name": "天河机场", "return_location_name": "汉口站",
                  "day_constraints": [{"dayIndex": i, "transportMode": "driving" if i == 1 else "transit"}
                                      for i in range(1, 5)]}
        intent, _, _ = await parse_intent(prompt, FakeLlm([parsed], True))
        self.assertEqual((intent.origin_name, intent.destination_name), ("天河机场", "汉口站"))
        self.assertEqual([intent.mode_for_day(i) for i in range(1, 5)], ["driving", "transit", "transit", "transit"])
        intent, _, _ = await parse_intent(prompt, FakeLlm([parsed], True), transport_override="walking")
        self.assertTrue(all(intent.mode_for_day(i) == "walking" for i in range(1, 5)))

    async def test_breakfast_override_matches_explicit_preference_only(self):
        from app.agent_service.intent_service import parse_intent

        for text, model_value, expected in (
            ("武汉一天，别安排早餐", True, False),
            ("武汉一天，不要安排早餐", True, False),
            ("武汉一天，别安排太早，早餐还是要吃", False, True),
            ("武汉一天，体验武汉清晨风味", True, True),
        ):
            with self.subTest(text=text):
                intent, _, _ = await parse_intent(text, FakeLlm([{"needs_breakfast": model_value}], True))
                self.assertEqual(intent.needs_breakfast, expected)

    async def test_skip_breakfast_does_not_reserve_or_add_it(self):
        result = await service.generate_guide_by_prompt("武汉一天，上午去黄鹤楼，别安排早餐，想找餐馆推荐。")
        self.assertFalse(result["parsedIntent"]["needs_breakfast"])
        self.assertTrue(result["days"][0]["nodes"])
        for day in result["days"]:
            self.assertFalse(any(meal["mealSlot"] == "BREAKFAST" for meal in day["mealBreaks"]))
            self.assertFalse(any(node["nodeType"] == "BREAKFAST" for node in day["nodes"]))

    async def test_lodging_area_is_not_promoted_to_an_exact_departure_point(self):
        from app.agent_service.intent_service import parse_intent
        intent, _, _ = await parse_intent("我住武大附近，在附近玩三天", FakeLlm([
            {"origin_name": "武大附近", "keywords": ["武大"]}], True))
        self.assertIsNone(intent.origin_name)
        self.assertEqual(intent.keywords, ["武大"])

    async def test_station_checklist_produces_sights_on_every_day_with_or_without_model_keyword(self):
        client = SimpleNamespace(api_key="mock", get_route=AsyncMock(return_value=None),
            search_poi=AsyncMock(side_effect=lambda name: [{"name": name, "cityname": "武汉市", "location": "114.4243,30.6069"}]))
        cases = [
            "我下午3点到武汉站，玩4天，一个人，第一天打车后面坐地铁，最后回武汉站",
            "从武汉站出发玩四天，第一天打车，之后都坐公交，最后返回武汉站，两个人",
            "12月20日从武昌站出发，玩三天，一个人，全程地铁，最后回武昌站",
        ]
        for prompt in cases:
            for configured in (False, True):
                keyword = "武昌站" if "武昌站" in prompt else "武汉站"
                with self.subTest(prompt=prompt, model=configured), \
                     patch.object(service, "LlmClient", return_value=FakeLlm([{"keywords": [keyword]}], configured)), \
                     patch("app.agent_service.travel_tools.AmapClient", return_value=client):
                    result = await service.generate_guide_by_prompt(prompt)
                self.assertTrue(all(any(n["nodeType"] == "SCENIC" for n in d["nodes"]) for d in result["days"]))
                self.assertFalse(any(n["name"] == keyword and n["nodeType"] == "SCENIC" for d in result["days"] for n in d["nodes"]))
                self.assertEqual(result["days"][-1]["nodes"][-1]["nodeType"], "DESTINATION")
                if "下午3点" in prompt:
                    self.assertEqual(result["parsedIntent"]["origin"]["departureTime"], "15:00")
                    self.assertTrue(all(n["startTime"] >= "15:00" for n in result["days"][0]["nodes"]))

    def setUp(self):
        no_map = patch("app.agent_service.travel_tools.AmapClient", return_value=SimpleNamespace(api_key=""))
        no_weather = patch.object(service, "AmapClient", return_value=SimpleNamespace(api_key=""))
        no_llm = patch.object(service, "LlmClient", return_value=FakeLlm())
        no_map.start()
        no_weather.start()
        no_llm.start()
        self.addCleanup(no_map.stop)
        self.addCleanup(no_weather.stop)
        self.addCleanup(no_llm.stop)

    async def test_four_day_station_scenario_uses_arrival_daily_modes_and_return_route(self):
        async def get_route(first, second, mode):
            return {"mode": mode, "source": "amap", "durationMin": 20, "distanceMeters": 5000,
                    "polyline": f"{first[0]},{first[1]};{second[0]},{second[1]}",
                    "transit": {"cost": 3, "lineNames": ["测试地铁"]} if mode == "transit" else {}}
        client = SimpleNamespace(api_key="mock", get_route=AsyncMock(side_effect=get_route),
            search_poi=AsyncMock(return_value=[{"id": "station", "name": "武汉站", "cityname": "武汉市",
                                               "location": "114.4243,30.6069"}]))
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client), \
             patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as planner:
            result = await service.generate_guide_by_prompt(
                "我从武汉站出发，最后回到武汉站，玩四天，一个人，第一天打车，后面公交地铁，第一天下午三点左右到武汉。")
        self.assertEqual(len(result["days"]), 4)
        self.assertEqual(result["parsedIntent"]["origin"]["departureTime"], "15:00")
        self.assertTrue(all(n["startTime"] >= "15:00" for n in result["days"][0]["nodes"]))
        self.assertEqual([d["transportMode"] for d in result["days"]], ["driving", "transit", "transit", "transit"])
        self.assertEqual(result["days"][0]["originRoute"]["mode"], "driving")
        self.assertEqual(planner.call_args.kwargs["origin"]["name"], "武汉站")
        self.assertEqual(planner.call_args.kwargs["destination"]["name"], "武汉站")
        for day in result["days"]:
            for node in day["nodes"]:
                if node["nextRoute"]:
                    self.assertEqual(node["nextRoute"]["mode"], day["transportMode"])
        last = result["days"][-1]["nodes"][-1]
        self.assertEqual((last["name"], last["nodeType"], last["visitDurationMin"]), ("武汉站", "DESTINATION", 0))
        self.assertEqual(last["ticketPrice"], None)
        self.assertEqual(last["poiFacts"]["ticket"]["status"], "not_applicable")
        self.assertNotIn("武汉站", result["budgetSummary"]["unknownCostPlaces"])
        client.search_poi.assert_awaited_once_with("武汉站")

    async def test_form_origin_is_kept_but_cannot_start_before_stated_arrival(self):
        result = await service.generate_guide_by_prompt("武汉一天，第一天下午三点到武汉，去黄鹤楼",
            origin={"name": "地图起点", "lng": 114.3, "lat": 30.5, "departureTime": "08:00"},
            destination={"name": "返程站", "lng": 114.31, "lat": 30.51, "arriveBy": "19:00"})
        self.assertEqual(result["parsedIntent"]["origin"]["departureTime"], "15:00")
        self.assertGreaterEqual(result["days"][0]["nodes"][0]["startTime"], "15:00")
        self.assertLessEqual(result["days"][0]["nodes"][-1]["startTime"], "19:00")

    async def test_late_arrival_without_origin_does_not_create_morning_breakfast(self):
        result = await service.generate_guide_by_prompt("武汉一天，第一天下午三点到武汉，想过早，去黄鹤楼")
        self.assertGreaterEqual(result["days"][0]["nodes"][0]["startTime"], "15:00")
        self.assertFalse(any(m["mealSlot"] == "BREAKFAST" for m in result["days"][0]["mealBreaks"]))

    async def test_ai_morning_plan_cannot_override_afternoon_arrival(self):
        plan = {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "WH_SEED_001", "startTime": "09:00", "visitDurationMin": 120}]}]}
        with patch.object(service, "LlmClient", return_value=FakeLlm([{}, plan], True)):
            result = await service.generate_guide_by_prompt("武汉一天，第一天下午三点到武汉，去黄鹤楼", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertGreaterEqual(result["days"][0]["nodes"][0]["startTime"], "15:00")

    async def test_trip_endpoints_need_a_confirmed_location_instead_of_being_ignored(self):
        from app.agent_service.intent_service import TravelConstraintError
        with self.assertRaises(TravelConstraintError):
            await service.generate_guide_by_prompt("从不明酒店出发，武汉一天，去黄鹤楼")

    async def test_hub_aliases_resolve_offline_without_stealing_scenic_names(self):
        from app.agent_service.travel_tools import _hub_location, resolve_trip_endpoints
        from app.services.pois import transit_hubs

        with patch("app.agent_service.travel_tools.AmapClient", side_effect=AssertionError("online lookup")):
            for hub in transit_hubs():
                name = hub["name"]
                alias = name.replace("地铁站", "站")
                intent = TravelIntent(origin_name=alias, destination_name=name)
                await resolve_trip_endpoints(intent)
                self.assertEqual(intent.origin.lng, hub["location"]["lng"])
                self.assertEqual(intent.destination.lat, hub["location"]["lat"])
        self.assertIsNone(_hub_location("江汉路"))
        self.assertIsNone(_hub_location("江汉路步行街"))

    async def test_form_origin_override_does_not_move_the_textual_return_station(self):
        client = SimpleNamespace(api_key="mock", get_route=AsyncMock(return_value=None),
            search_poi=AsyncMock(return_value=[{"name": "武汉站", "cityname": "武汉市",
                                               "location": "114.4243,30.6069"}]))
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client):
            result = await service.generate_guide_by_prompt("从武汉站出发，最后回到武汉站，武汉一天，去黄鹤楼",
                origin={"name": "地图另选起点", "lng": 114.3, "lat": 30.5})
        self.assertEqual(result["parsedIntent"]["origin"]["lng"], 114.3)
        self.assertEqual(result["parsedIntent"]["destination"]["lng"], 114.4243)

    async def test_travelogue_also_keeps_return_destination_and_daily_modes(self):
        result = await service.convert_xiaohongshu_to_map("第一天打车去黄鹤楼，第二天公交去省博",
            origin={"name": "起点", "lng": 114.3, "lat": 30.5},
            destination={"name": "终点", "lng": 114.4, "lat": 30.6})
        self.assertEqual([d["transportMode"] for d in result["days"]], ["driving", "transit"])
        self.assertEqual(result["days"][-1]["nodes"][-1]["name"], "终点")

    async def test_copy_checks_each_days_facts_across_price_expiry(self):
        result = await service.convert_xiaohongshu_to_map(
            "第一天去东湖听涛，第二天也去东湖听涛", start_date=date(2026, 12, 31))
        first, second = [d["nodes"][0] for d in result["days"]]
        self.assertEqual([d["date"] for d in result["days"]], ["2026-12-31", "2027-01-01"])
        self.assertEqual(first["ticketPrice"], 0)
        self.assertEqual(first["poiFacts"]["ticket"]["status"], "free")
        self.assertIsNone(second["ticketPrice"])
        self.assertEqual(second["poiFacts"]["ticket"]["revisionStatus"], "expired")

    async def test_spatial_plan_uses_scheduled_day_instead_of_last_day_for_facts(self):
        seeds = {p["amap_poi_id"]: p for p in service.load_seed_pois()}
        plan = {"days": [[seeds["WH_SEED_011"]], [seeds["WH_SEED_001"]]], "optimizationMetrics": {}}
        with patch.object(service, "plan_multi_day_trip", return_value=plan):
            result = await service.generate_guide_by_prompt("武汉两天，去东湖听涛和黄鹤楼", start_date=date(2026, 12, 31))
        self.assertEqual(result["days"][0]["nodes"][0]["ticketPrice"], 0)
        self.assertEqual(result["days"][0]["nodes"][0]["poiFacts"]["ticket"]["status"], "free")
        self.assertIsNone(result["days"][1]["nodes"][0]["ticketPrice"])

    async def test_ai_direct_plan_refreshes_each_days_facts(self):
        plan = {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "WH_SEED_011", "startTime": "09:00", "visitDurationMin": 90}]},
            {"dayIndex": 2, "nodes": [
            {"poiId": "WH_SEED_001", "startTime": "09:00", "visitDurationMin": 120}]}]}
        with patch.object(service, "LlmClient", return_value=FakeLlm([{}, plan], True)):
            result = await service.generate_guide_by_prompt("武汉两天，去东湖听涛和黄鹤楼",
                start_date=date(2026, 12, 31), plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "ai_direct")
        self.assertEqual(result["days"][0]["nodes"][0]["ticketPrice"], 0)
        self.assertEqual(result["days"][1]["nodes"][0]["poiFacts"]["ticket"]["revisionStatus"], "expired")

    async def test_confirmed_people_override_text_and_reach_a_costs(self):
        with patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as planner:
            result = await service.generate_guide_by_prompt("武汉一天，2个人，人均预算800元，去黄鹤楼", people=4)
        self.assertEqual(result["parsedIntent"]["people"], 4)
        self.assertEqual(result["budgetSummary"]["totalBudget"], 3200)
        self.assertEqual(planner.call_args.kwargs["people"], 4)
        node = result["days"][0]["nodes"][0]
        self.assertEqual(result["budgetSummary"]["breakdown"]["scenic"],
                         max(node["ticketPrice"], node["estimatedCost"]) * 4)

    async def test_confirmed_people_override_model_and_total_budget_stays_total(self):
        with patch.object(service, "LlmClient", return_value=FakeLlm([{"people": 7}], True)):
            result = await service.generate_guide_by_prompt("武汉一天，人均预算800元，去黄鹤楼",
                                                          people=4, total_budget=1500)
        self.assertEqual(result["parsedIntent"]["people"], 4)
        self.assertEqual(result["budgetSummary"]["totalBudget"], 1500)
        self.assertEqual(result["budgetSummary"]["budgetBasis"], "total")

    async def test_copy_people_and_budget_follow_text_unless_confirmed(self):
        for confirmed, budget, expected in [(None, None, 1600), (4, None, 3200), (4, 1500, 1500)]:
            with self.subTest(people=confirmed, budget=budget):
                result = await service.convert_xiaohongshu_to_map(
                    "2个人，人均预算800元，第一天去黄鹤楼", people=confirmed, total_budget=budget)
                self.assertEqual(result["parsedIntent"]["people"], confirmed or 2)
                self.assertEqual(result["budgetSummary"]["totalBudget"], expected)
                self.assertFalse(any("未设置预算" in w for w in result["warnings"]))

    async def test_missing_people_field_preserves_explicit_party_size(self):
        result = await service.generate_guide_by_prompt("武汉一天，三个人，人均预算800元，去黄鹤楼")
        self.assertEqual(result["budgetSummary"]["people"], 3)
        self.assertEqual(result["budgetSummary"]["totalBudget"], 2400)

    async def test_other_city_is_rejected_before_model_or_map_calls(self):
        with patch.object(service, "resolve_places", new_callable=AsyncMock) as resolver:
            with self.assertRaises(UnsupportedDestinationError):
                await service.generate_guide_by_prompt("从武汉去北京旅游")
            resolver.assert_not_awaited()
        with self.assertRaises(UnsupportedDestinationError):
            await service.convert_xiaohongshu_to_map("北京三日游，第一天参观博物馆")

    async def test_breakfast_is_before_sightseeing_via_a(self):
        with patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as a:
            result = await service.generate_guide_by_prompt("武汉一天，先去赵师傅过早，再去黄鹤楼")
        nodes = result["days"][0]["nodes"]
        self.assertEqual(nodes[0]["mealSlot"], "BREAKFAST")
        self.assertEqual(nodes[0]["startTime"], "08:00")
        self.assertIn("黄鹤楼", nodes[1]["name"])
        self.assertTrue(a.call_args.kwargs["mount_meals"])
        self.assertFalse(a.call_args.kwargs["include_hotel_in_budget"])

    async def test_missing_food_shop_reserves_breakfast_without_inventing_a_poi(self):
        result = await service.generate_guide_by_prompt("武汉一天，早饭后去黄鹤楼")
        self.assertEqual([n["name"] for n in result["days"][0]["nodes"]], ["黄鹤楼公园"])
        breakfast = next(m for m in result["days"][0]["mealBreaks"] if m["mealSlot"] == "BREAKFAST")
        self.assertEqual(breakfast["startTime"], "08:00")
        self.assertFalse(result["budgetSummary"]["isCostComplete"])

    async def test_food_recommendations_use_a_and_only_known_pois(self):
        with patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as a:
            result = await service.generate_guide_by_prompt("武汉一天，去黄鹤楼，推荐附近早餐")
        foods = [n for d in result["days"] for n in d["nodes"] if n["nodeType"] == "FOOD"]
        self.assertTrue(foods)
        self.assertTrue(a.call_args.kwargs["mount_meals"])
        self.assertTrue(all(n["source"] == "seed" for n in foods))
        self.assertEqual(result["days"][0]["nodes"][0]["mealSlot"], "BREAKFAST")

    async def test_dates_origin_and_amap_transit_are_used_in_timing_and_cost(self):
        client = SimpleNamespace(api_key="mock", get_route=AsyncMock(return_value={
            "mode": "transit", "source": "amap", "distanceMeters": 8000, "durationMin": 47,
            "durationSec": 2820, "polyline": "114.3,30.5;114.4,30.6",
            "transit": {"cost": 5, "lineNames": ["测试线路"], "lineSummary": "测试线路"}}))
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client):
            result = await service.generate_guide_by_prompt("武汉一天，两个人，去黄鹤楼和省博",
                start_date=date(2026, 12, 12), origin={"name": "确认起点", "lng": 114.30, "lat": 30.50,
                                                    "departureTime": "09:10"})
        day = result["days"][0]
        self.assertEqual(day["date"], "2026-12-12")
        self.assertEqual(day["originRoute"]["source"], "amap")
        self.assertGreaterEqual(day["nodes"][0]["startTime"], "09:57")
        self.assertEqual(day["nodes"][0]["nextRoute"]["transit"]["lineNames"], ["测试线路"])
        self.assertEqual(result["budgetSummary"]["breakdown"]["transport"], 20)
        self.assertEqual(client.get_route.await_count, 2)
        self.assertTrue(all(call.kwargs["mode"] == "transit" for call in client.get_route.await_args_list))
        self.assertFalse(any("路线距离" in w for w in result["warnings"]))

    async def test_partial_route_timeout_keeps_successful_legs(self):
        nodes = [service._enrich(p) for p in service.load_seed_pois()[:3]]
        async def route(first, second, mode):
            if first == (nodes[0]["lng"], nodes[0]["lat"]):
                return {"polyline": "114.3,30.5;114.4,30.6", "durationMin": 10, "distanceMeters": 1000, "source": "amap"}
            await asyncio.sleep(1)
        client = SimpleNamespace(api_key="mock", get_route=route)
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client), \
             patch("app.agent_service.travel_tools.ROUTE_LOOKUP_TIMEOUT_SECONDS", 0.01):
            warnings = []
            days, _ = await service.prepare_route_details([nodes], TravelIntent(), warnings)
        self.assertEqual(days[0][0]["_nextRoute"]["source"], "amap")
        self.assertNotIn("_nextRoute", days[0][1])
        self.assertTrue(warnings)
        self.assertNotIn("_nextRoute", nodes[0])

    async def test_origin_route_does_not_point_to_an_omitted_first_stop(self):
        from app.agent_service.intent_service import StartLocation
        nodes = [dict(service._enrich(p), visitDurationMin=duration)
                 for p, duration in zip(service.load_seed_pois()[:2], [480, 15])]
        result = assemble_formatted_days([nodes], origin=StartLocation(lng=114.3, lat=30.5,
            departureTime="20:00"), origin_route={"durationMin": 10, "estimatedCost": 2, "source": "amap", "polyline": "old"})
        day = result["days"][0]
        self.assertEqual(day["nodes"][0]["name"], nodes[1]["name"])
        self.assertEqual(day["originRoute"]["source"], "estimate")
        self.assertNotEqual(day["originRoute"]["polyline"], "old")

    async def test_origin_equal_to_first_stop_needs_no_transport(self):
        breakfast = next(p for p in service.load_seed_pois() if p["category"] == "BREAKFAST")
        result = await service.generate_guide_by_prompt("武汉一天，先去赵师傅过早，再去黄鹤楼", origin={
            "name": "早餐店", "lng": breakfast["lng"], "lat": breakfast["lat"], "departureTime": "08:00"})
        route = result["days"][0]["originRoute"]
        self.assertEqual(route["source"], "same_location")
        self.assertEqual(route["durationMin"], 0)
        self.assertEqual(route["estimatedCost"], 0)
        self.assertEqual(result["days"][0]["nodes"][0]["startTime"], "08:00")

    async def test_optional_candidates_are_selected_by_a_not_the_first_eight(self):
        with patch.object(service, "plan_multi_day_trip", wraps=service.plan_multi_day_trip) as a:
            result = await service.generate_guide_by_prompt("武汉两天，每天最多玩四小时")
        self.assertGreater(len(a.call_args.args[0]), 8)
        self.assertTrue(all(sum(n["visitDurationMin"] for n in d["nodes"]) <= 240 for d in result["days"]))

    async def test_ai_breakfast_after_sightseeing_falls_back_to_a(self):
        breakfast = next(p for p in service.load_seed_pois() if p["category"] == "BREAKFAST")
        llm = FakeLlm([{}, {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "WH_SEED_001", "startTime": "09:00", "visitDurationMin": 90},
            {"poiId": breakfast["amap_poi_id"], "startTime": "11:00", "visitDurationMin": 40}]}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉一天，赵师傅过早，去黄鹤楼", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertEqual(result["days"][0]["nodes"][0]["mealSlot"], "BREAKFAST")

    async def test_vague_pace_does_not_accept_model_invented_duration(self):
        llm = FakeLlm([{"max_daily_visit_min": 360, "preferences": ["轻松"]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉三天，轻松一点，去黄鹤楼")
        self.assertIsNone(result["parsedIntent"]["max_daily_visit_min"])
        self.assertIn("轻松", result["parsedIntent"]["preferences"])

    async def test_empty_copy_never_substitutes_default_pois(self):
        result = await service.convert_xiaohongshu_to_map("今天心情很好，没有具体地名")
        self.assertFalse(any(day["nodes"] for day in result["days"]))
        self.assertEqual(result["extractedNames"], [])
        self.assertIn("<svg", result["vectorMapSvg"])

    async def test_relaxed_multiday_plan_covers_each_day_without_overpacking(self):
        for prompt in (
            "和父母想在武汉玩三天，想去黄鹤楼，行程不要太赶",
            "武汉三天，去黄鹤楼，想慢慢逛",
            "武汉三天，想去黄鹤楼，节奏放慢",
        ):
            with self.subTest(prompt=prompt):
                result = await service.generate_guide_by_prompt(prompt)
                scenic = [[node["name"] for node in day["nodes"] if node["nodeType"] == "SCENIC"]
                          for day in result["days"]]
                self.assertEqual(len(scenic), 3)
                self.assertTrue(all(1 <= len(day) <= 2 for day in scenic), scenic)
                self.assertIn("黄鹤楼公园", [name for day in scenic for name in day])

    async def test_explicit_single_stop_does_not_fill_the_other_days(self):
        result = await service.generate_guide_by_prompt("武汉玩三天，只去黄鹤楼，不要增加其他景点")
        scenic = [node["name"] for day in result["days"] for node in day["nodes"] if node["nodeType"] == "SCENIC"]
        self.assertEqual(scenic, ["黄鹤楼公园"])

    async def test_relaxed_draft_keeps_user_evening_and_model_clock(self):
        nodes = [{"poiId": key, "startTime": time, "visitDurationMin": 45}
                 for key, time in (("WH_SEED_019", "10:00"), ("WH_SEED_020", "14:00"), ("WH_SEED_016", "19:40"))]
        llm = FakeLlm([{}, {"days": [{"dayIndex": 1, "nodes": nodes}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt(
                "武汉一天，行程不要太赶，第一天晚上想去江滩，推荐附近景点", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "ai_direct")
        self.assertEqual(result["days"][0]["nodes"][-1]["startTime"], "19:40")

    async def test_fallback_keeps_named_days_and_periods(self):
        with patch.object(service, "LlmClient", return_value=FakeLlm()):
            result = await service.generate_guide_by_prompt(
                "玩三天，行程不要太赶，第一天晚上想去江滩，第三天上午十点去解放公园。", plan_mode="ai_direct")
        stops = {n["name"]: (d["dayIndex"], n["startTime"]) for d in result["days"] for n in d["nodes"]}
        self.assertEqual(stops["汉口江滩公园"][0], 1)
        self.assertGreaterEqual(stops["汉口江滩公园"][1], "18:00")
        self.assertEqual(stops["解放公园"], (3, "10:00"))

    async def test_empty_days_not_pace_trigger_fallback(self):
        llm = FakeLlm([{}, {"days": [
            {"dayIndex": 1, "nodes": [
                {"poiId": poi_id, "startTime": time, "visitDurationMin": 45}
                for poi_id, time in (("WH_SEED_001", "09:00"), ("WH_SEED_004", "12:00"), ("WH_SEED_017", "16:00"))]},
            {"dayIndex": 2, "nodes": []}, {"dayIndex": 3, "nodes": []},
        ]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉三天，和父母去黄鹤楼，行程不要太赶", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertEqual(result["planFallbackReason"], "AI_EMPTY_DAY")
        self.assertTrue(all(1 <= sum(n["nodeType"] == "SCENIC" for n in day["nodes"]) <= 2
                            for day in result["days"]))

    async def test_unknown_place_stays_unresolved(self):
        result = await service.generate_guide_by_prompt("一天去不存在的公园")
        self.assertFalse(any(day["nodes"] for day in result["days"]))
        self.assertEqual(result["unresolvedPlaces"][0]["name"], "不存在的公园")

    async def test_city_only_model_keyword_still_recommends_places(self):
        for city in ("武汉", "武汉市"):
            with self.subTest(city=city):
                llm = FakeLlm([{"keywords": [city]}], True)
                with patch.object(service, "LlmClient", return_value=llm):
                    result = await service.generate_guide_by_prompt(
                        f"我想去{city}玩5天，有老人小孩，帮我安排不紧张的游玩计划")
                self.assertEqual(len(result["days"]), 5)
                self.assertTrue(any(day["nodes"] for day in result["days"]))
                self.assertEqual(result["unresolvedPlaces"], [])

    async def test_copy_preserves_source_order(self):
        result = await service.convert_xiaohongshu_to_map("Day1：省博、东湖听涛景区\nDay2：黄鹤楼、昙华林、黎黄陂路")
        self.assertEqual([n["name"] for n in result["days"][0]["nodes"]],
                         ["湖北省博物馆", "东湖生态旅游风景区（听涛景区）"])
        self.assertEqual([n["name"] for n in result["days"][1]["nodes"]],
                         ["黄鹤楼公园", "昙华林历史文化街区", "黎黄陂路历史风貌街"])
        self.assertTrue(result["preservesSourceOrder"])

    async def test_note_keeps_body_order_durations_and_repeated_visits(self):
        note = """Day 1 老城：江汉路 → 省博
上午：粮道街（约1.5h）吃地道过早，随后游览湖北省博物馆（约3h）。
下午：黄鹤楼公园（约2h）外围红墙打卡，漫步武汉长江大桥（约1.5h）。
晚上：从中华路码头坐长江轮渡（约0.5h）看夜景，前往江汉路吃夜宵。
Day 2 东湖漫游：听涛景区 → 磨山景区 → 凌波门
上午：前往东湖听涛景区（约2h）徒步赏秋色。
下午：前往磨山景区（约3h），随后去凌波门（约1h）。
晚上：前往楚河汉街（约2h）。
Day 3 汉口
上午：黎黄陂路（约2h），打卡巴公房子（约1h）。
下午：午餐在万松园吃小龙虾，随后逛江汉路步行街（约2h），去汉口江滩（约1.5h）。"""
        with patch.object(service, "LlmClient", return_value=FakeLlm()):
            result = await service.convert_xiaohongshu_to_map(note)
        first, second, third = [d["nodes"] for d in result["days"]]
        self.assertEqual(result["transportMode"], "transit")
        self.assertEqual([len(first), len(second), len(third)], [6, 4, 5])
        self.assertEqual(first[0]["mealSlot"], "BREAKFAST")
        self.assertNotIn("门票", first[0]["guideText"])
        self.assertEqual(first[1]["visitDurationMin"], 180)
        self.assertIsNone(first[2]["ticketPrice"])
        self.assertEqual(first[-1]["poiId"], third[-2]["poiId"])
        self.assertEqual([n["visitDurationMin"] for n in second], [120, 180, 60, 120])
        self.assertGreaterEqual(first[-2]["startTime"], "18:00")
        self.assertGreaterEqual(second[-1]["startTime"], "18:00")
        self.assertFalse(result["unscheduledPlaces"])

    async def test_evening_floor_does_not_replace_later_clock(self):
        for clock, expected in [("16:30", "18:00"), ("17:59", "18:00"), ("18:00", "18:00"), ("19:40", "19:40")]:
            llm = FakeLlm([{"entities": [{"raw_name": "江滩", "period": "晚上", "time": clock,
                                         "day": 1, "minutes": 55}]}], True)
            with self.subTest(clock=clock), patch.object(service, "LlmClient", return_value=llm):
                result = await service.convert_xiaohongshu_to_map("第一天晚上去江滩")
                node = result["days"][0]["nodes"][0]
                self.assertEqual(node["startTime"], expected)
                self.assertEqual(node["visitDurationMin"], 55)

    async def test_copy_lunch_reservation_and_address_qualifier(self):
        result = await service.convert_xiaohongshu_to_map(
            "第一天：早起冲粮道街赵师傅吃热干面，上午爬黄鹤楼，下午去省博。"
            "第二天：逛古德寺和汉口江滩。", days_count=2)
        day = result["days"][0]
        self.assertEqual([n["name"] for n in day["nodes"]],
                         ["天天红油赵师傅热干面（粮道街店）", "黄鹤楼公园", "湖北省博物馆"])
        self.assertEqual(day["nodes"][0]["startTime"], "08:00")
        self.assertEqual(day["nodes"][0]["mealSlot"], "BREAKFAST")
        lunch, = day["mealBreaks"]
        self.assertEqual(lunch["mealSlot"], "LUNCH")
        start = lambda value: int(value[:2]) * 60 + int(value[3:])
        self.assertGreaterEqual(start(day["nodes"][2]["startTime"]),
                                start(lunch["startTime"]) + lunch["durationMin"])
        self.assertNotIn("粮道街", result["extractedNames"])

    async def test_real_note_excludes_old_event_and_surfaces_missing_places(self):
        with patch("app.agent_service.travelogue_extractor.china_today", return_value=date(2026, 12, 5)):
            result = await service.convert_xiaohongshu_to_map(REAL_NOTE)
        self.assertEqual(result["excludedActivities"][0]["name"], "克里姆林宫的瑰宝")
        self.assertIn("快活里剧场", [p["name"] for p in result["unresolvedPlaces"]])
        self.assertIn("江汉路站", [p["name"] for p in result["transitHints"]])
        museum = result["days"][0]["nodes"][0]
        self.assertEqual(museum["ticketPrice"], 0)
        self.assertNotIn("80", museum["guideText"])

    async def test_explicit_must_visit_clocks_survive_tight_budget(self):
        result = await service.generate_guide_by_prompt(
            "四人武汉一日游，总预算50元。上午09:00必须去黄鹤楼公园，下午14:00必须去江汉路步行街。"
            "尽量少跨江，给午餐留时间。",
            total_budget=50, people=4,
        )
        day = result["days"][0]
        self.assertEqual([node["name"] for node in day["nodes"]], ["黄鹤楼公园", "江汉路步行街"])
        self.assertEqual([node["requestedStartTime"] for node in day["nodes"]], ["09:00", "14:00"])
        self.assertTrue(any(meal["mealSlot"] == "LUNCH" for meal in day["mealBreaks"]))
        self.assertTrue(result["budgetSummary"]["isOverBudget"])

    async def test_group_budget_and_walking_cost(self):
        result = await service.generate_guide_by_prompt("武汉两日游，2个人，人均预算800元，全程步行，去黄鹤楼、湖北省博物馆")
        self.assertEqual(result["budgetSummary"]["totalBudget"], 1600)
        self.assertEqual(result["budgetSummary"]["breakdown"]["scenic"], 140)
        self.assertEqual(result["budgetSummary"]["breakdown"]["transport"], 0)
        self.assertEqual(result["parsedIntent"]["transport_mode"], "walking")

    async def test_form_total_budget_overrides_per_person_text_and_transport(self):
        result = await service.generate_guide_by_prompt(
            "武汉1天，两个人，人均预算800，全程打车，去黄鹤楼和省博",
            total_budget=50, transport_override="walking")
        self.assertEqual(result["budgetSummary"]["totalBudget"], 50)
        self.assertEqual(result["budgetSummary"]["budgetBasis"], "total")
        self.assertEqual(result["parsedIntent"]["transport_mode"], "walking")
        self.assertEqual(result["budgetSummary"]["breakdown"]["transport"], 0)
        other = await service.generate_guide_by_prompt(
            "武汉1天，两个人，人均预算800，全程打车，去黄鹤楼和省博",
            total_budget=1500, transport_override="walking")
        self.assertGreater(sum(len(d["nodes"]) for d in other["days"]),
                           sum(len(d["nodes"]) for d in result["days"]))

    async def test_hotel_recommendations_are_per_night_and_outside_budget_when_requested(self):
        result = await service.generate_guide_by_prompt("武汉3天，2个人，人均预算800，需要住宿，住宿另算，去黄鹤楼")
        days = result["days"]
        budget = result["budgetSummary"]
        self.assertEqual([len(d.get("lodgings", [])) for d in days], [1, 1, 0])
        self.assertFalse(any(n["nodeType"] == "HOTEL" for d in days for n in d["nodes"]))
        rate = days[0]["lodgings"][0]["estimatedCost"]
        self.assertGreater(rate, 0)
        self.assertEqual(budget["breakdown"]["hotel"], 0)
        self.assertEqual(budget["hotelCostOutsideBudget"], 2 * rate)
        self.assertTrue(any("尚未预订" in w for w in result["warnings"]))

    async def test_lodging_does_not_change_visits_and_uses_room_count(self):
        base = "武汉三天，三个人，去黄鹤楼、湖北省博物馆和武汉大学"
        result = await service.generate_guide_by_prompt(base + "，住一晚酒店")
        days = result["days"]
        self.assertEqual([len(d.get("lodgings", [])) for d in days], [1, 0, 0])
        hotel = days[0]["lodgings"][0]
        self.assertTrue(hotel["recommended"])
        self.assertIsNone(hotel["ticketPrice"])
        self.assertEqual(result["budgetSummary"]["breakdown"]["hotel"], 2 * hotel["estimatedCost"])
        self.assertFalse(any(n["nodeType"] == "HOTEL" for d in days for n in d["nodes"]))

    def test_hotel_exclusions_override_positive_keywords(self):
        for text in ["别安排住宿", "不用推荐酒店", "住宿自理", "已经订好酒店", "酒店已订", "不需要酒店", "不要安排住宿"]:
            with self.subTest(text=text):
                self.assertIs(explicit_intent("武汉两天，" + text).get("needs_hotel"), False)

    async def test_ai_mode_is_real_validated_plan(self):
        llm = FakeLlm([{}, {"itineraryDraft": "第一天游览省博，第二天游览黄鹤楼。", "days": [
            {"dayIndex": 1, "nodes": [{"poiId": "WH_SEED_002", "startTime": "10:00", "visitDurationMin": 120}]},
            {"dayIndex": 2, "nodes": [{"poiId": "WH_SEED_001", "startTime": "09:30", "visitDurationMin": 90}]}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉两日游，去黄鹤楼和省博", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "ai_direct")
        self.assertEqual(result["modelPlan"]["itineraryDraft"], "第一天游览省博，第二天游览黄鹤楼。")
        self.assertEqual(result["days"][0]["nodes"][0]["name"], "湖北省博物馆")
        self.assertEqual(result["days"][0]["nodes"][0]["startTime"], "10:00")

    async def test_afternoon_station_departure_and_visit_order_survive_spatial_fallback(self):
        llm = FakeLlm([{"days": 3, "return_location_name": "武汉站", "return_period": "afternoon"},
                      ValueError("模型规划失败")], True)
        request = "下午从武汉站出发，先去江汉路玩，再去武汉大学，第三天下午从武汉站离开"
        client = SimpleNamespace(api_key="mock", get_route=AsyncMock(return_value=None),
            search_poi=AsyncMock(return_value=[{"name": "武汉站", "cityname": "武汉市",
                                               "location": "114.4243,30.6069"}]))
        with patch.object(service, "LlmClient", return_value=llm), \
             patch("app.agent_service.travel_tools.AmapClient", return_value=client):
            result = await service.generate_guide_by_prompt(request, plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertEqual(result["parsedIntent"]["origin"]["departureTime"], "12:00")
        visits = [n["name"] for day in result["days"] for n in day["nodes"]]
        self.assertLess(visits.index("江汉路步行街"), visits.index("武汉大学（樱花大道）"))
        destination = result["days"][-1]["nodes"][-1]
        self.assertEqual(destination["nodeType"], "DESTINATION")
        self.assertGreaterEqual(destination["startTime"], "12:00")
        self.assertLessEqual(destination["startTime"], "18:00")

    async def test_afternoon_return_rejects_model_stops_after_the_window(self):
        llm = FakeLlm([{"days": 1, "return_location_name": "武汉站", "return_period": "afternoon"},
                       {"days": [{"dayIndex": 1, "nodes": [
                           {"poiId": "WH_SEED_001", "startTime": "18:30", "visitDurationMin": 60}]}]}], True)
        maps = SimpleNamespace(api_key="mock", get_route=AsyncMock(return_value=None),
            search_poi=AsyncMock(return_value=[{"name": "武汉站", "cityname": "武汉市",
                                               "location": "114.4243,30.6069"}]))
        with patch.object(service, "LlmClient", return_value=llm), \
             patch("app.agent_service.travel_tools.AmapClient", return_value=maps):
            result = await service.generate_guide_by_prompt("武汉一天，去黄鹤楼，下午从武汉站离开", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        terminal = result["days"][0]["nodes"][-1]
        self.assertEqual(terminal["nodeType"], "DESTINATION")
        self.assertTrue("12:00" <= terminal["startTime"] <= "18:00")

    async def test_ai_draft_gets_only_forecasts_matching_trip_dates(self):
        class CapturingLlm(FakeLlm):
            async def complete_json(self, *args, **kwargs):
                if kwargs.get("schema") is None:
                    self.planning_input = json.loads(args[1])
                return await super().complete_json(*args, **kwargs)

        llm = CapturingLlm([{}, {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "WH_SEED_002", "startTime": "10:00", "visitDurationMin": 90}]}]}], True)
        weather = SimpleNamespace(api_key="mock", get_weather=AsyncMock(return_value={
            "source": "amap", "casts": [{"date": "2026-12-12", "dayWeather": "雨"},
                                        {"date": "2026-12-13", "dayWeather": "晴"}]}))
        with patch.object(service, "LlmClient", return_value=llm), \
             patch.object(service, "AmapClient", return_value=weather):
            result = await service.generate_guide_by_prompt("武汉一天去省博", plan_mode="ai_direct",
                                                            start_date=date(2026, 12, 12))
        expected = [{"date": "2026-12-12", "dayWeather": "雨"}]
        self.assertEqual(llm.planning_input["weatherForecasts"], expected)
        self.assertTrue(llm.planning_input["candidates"][0]["isIndoor"])
        self.assertEqual(result["planningWeather"], expected)

    async def test_rainy_second_day_moves_indoor_stop_when_user_left_order_open(self):
        drafts = {"days": [
            {"dayIndex": 1, "nodes": [{"poiId": "WH_SEED_002", "startTime": "10:00", "visitDurationMin": 90}]},
            {"dayIndex": 2, "nodes": [{"poiId": "WH_SEED_011", "startTime": "10:00", "visitDurationMin": 90}]},
        ]}
        weather = SimpleNamespace(api_key="mock", get_weather=AsyncMock(return_value={
            "source": "amap", "casts": [{"date": "2026-12-12", "dayWeather": "晴"},
                                        {"date": "2026-12-13", "dayWeather": "雨"}]}))
        for request, expected in (
            ("武汉两天，只去省博和东湖听涛，先后你决定", ["WH_SEED_011", "WH_SEED_002"]),
            ("武汉两天，只去省博和东湖听涛，先去省博，再去东湖听涛", ["WH_SEED_002", "WH_SEED_011"]),
        ):
            with self.subTest(request=request), patch.object(service, "AmapClient", return_value=weather), \
                 patch.object(service, "LlmClient", return_value=FakeLlm([{}, drafts], True)):
                result = await service.generate_guide_by_prompt(request, plan_mode="ai_direct",
                                                                start_date=date(2026, 12, 12))
                self.assertEqual([day["nodes"][0]["poiId"] for day in result["days"]], expected)
                self.assertEqual(result["modelPlan"]["days"][0]["nodes"][0]["poiId"], "WH_SEED_002")

    async def test_invented_id_triggers_spatial_fallback(self):
        llm = FakeLlm([{}, {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "FAKE", "startTime": "09:00", "visitDurationMin": 90}]}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉一天去黄鹤楼", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertEqual(result["days"][0]["nodes"][0]["poiId"], "WH_SEED_001")

    async def test_reversed_model_drafts_fall_back_in_user_order(self):
        for request, first, second in (
            ("武汉两天，先去黄鹤楼，然后去省博", "WH_SEED_001", "WH_SEED_002"),
            ("武汉两天，先逛江汉路，接着去武汉大学", "WH_SEED_017", "WH_SEED_003"),
            ("武汉两天，先去省博，随后去黄鹤楼", "WH_SEED_002", "WH_SEED_001"),
        ):
            with self.subTest(request=request):
                llm = FakeLlm([{}, {"days": [
                    {"dayIndex": 1, "nodes": [{"poiId": second, "startTime": "10:00", "visitDurationMin": 90}]},
                    {"dayIndex": 2, "nodes": [{"poiId": first, "startTime": "10:00", "visitDurationMin": 90}]},
                ]}], True)
                with patch.object(service, "LlmClient", return_value=llm):
                    result = await service.generate_guide_by_prompt(request, plan_mode="ai_direct")
                seen = [node["poiId"] for day in result["days"] for node in day["nodes"]]
                self.assertEqual(result["effectivePlanMode"], "spatial_algo")
                self.assertLess(seen.index(first), seen.index(second), seen)

    async def test_negative_model_keyword_cannot_reintroduce_place(self):
        llm = FakeLlm([{"keywords": ["省博", "虚构酒店"]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("一天只去黄鹤楼，不去省博")
        self.assertEqual([n["name"] for d in result["days"] for n in d["nodes"]], ["黄鹤楼公园"])

    async def test_model_entities_must_exist_in_source(self):
        llm = FakeLlm([{"entities": [{"raw_name": "虚构酒店"}, {"raw_name": "克里姆林宫"}]}], True)
        mentions, _, _ = await extract_travelogue(REAL_NOTE, llm, today=date(2026, 12, 5))
        self.assertFalse(any(m.name in ("虚构酒店", "克里姆林宫") for m in mentions))

    async def test_external_coordinate_and_unknown_cost(self):
        map_client = SimpleNamespace(api_key="mock", search_poi=AsyncMock(return_value=[
            {"id": "MAP1", "name": "快活里剧场", "location": "114.30,30.60", "cityname": "武汉市", "address": "胜利街"}]))
        with patch("app.agent_service.travel_tools.AmapClient", return_value=map_client):
            result = await service.convert_xiaohongshu_to_map("第一天去快活里剧场")
        node = result["days"][0]["nodes"][0]
        self.assertEqual(node["source"], "amap")
        self.assertIsNone(node["ticketPrice"])
        self.assertFalse(result["budgetSummary"]["isCostComplete"])

    async def test_invalid_or_ambiguous_map_coordinates_not_plotted(self):
        for candidates in ([{"name": "快活里剧场", "location": "nan,30.6"}], [
            {"name": "快活里剧场", "location": "114.3,30.6"},
            {"name": "快活里剧场", "location": "114.4,30.7"}]):
            client = SimpleNamespace(api_key="mock", search_poi=AsyncMock(return_value=candidates))
            with patch("app.agent_service.travel_tools.AmapClient", return_value=client):
                resolved, unresolved, _ = await resolve_places(extract_place_mentions("去快活里剧场"))
            self.assertEqual(resolved, [])
            self.assertTrue(unresolved)

    async def test_neighborhood_meal_not_misclassified_as_hotel(self):
        client = SimpleNamespace(api_key="mock", search_poi=AsyncMock(return_value=[
            {"id": "AREA1", "name": "珞珈东湖新村", "location": "114.36,30.54", "typecode": "120302"}]))
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client):
            result = await service.convert_xiaohongshu_to_map("第一天17:30去八一路东湖新村吃饭")
        self.assertEqual(result["days"][0]["nodes"][0]["nodeType"], "FOOD")

    async def test_partial_map_failure_does_not_discard_success(self):
        async def search(name):
            if name == "快活里剧场":
                return [{"id": "MAP1", "name": name, "location": "114.30,30.60"}]
            await asyncio.sleep(1)
            return []
        client = SimpleNamespace(api_key="mock", search_poi=search)
        with patch("app.agent_service.travel_tools.AmapClient", return_value=client), \
             patch("app.agent_service.travel_tools.MAP_LOOKUP_TIMEOUT_SECONDS", 0.01):
            resolved, unresolved, _ = await resolve_places(extract_place_mentions("去快活里剧场，再去不存在的公园"))
        self.assertEqual(resolved[0]["name"], "快活里剧场")
        self.assertEqual(unresolved[0]["name"], "不存在的公园")

    async def test_time_overflow_is_reported_and_route_not_pointing_to_skipped_node(self):
        nodes = [dict(service._enrich(p), poiId=p["amap_poi_id"], visitDurationMin=480) for p in service.load_seed_pois()[:3]]
        result = assemble_formatted_days([nodes])
        self.assertTrue(result["unscheduledPlaces"])
        self.assertIsNone(result["days"][0]["nodes"][-1]["nextRoute"])


class TestLlmClient(unittest.IsolatedAsyncioTestCase):
    async def test_classified_provider_failures_do_not_repeat_or_expose_diagnostics(self):
        import httpx
        from openai import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

        request = httpx.Request("POST", "https://example.invalid/")
        settings = SimpleNamespace(LLM_API_KEY="test-key", LLM_BASE_URL="https://example.invalid/v1",
                                   LLM_MODEL_NAME="test-model", LLM_TIMEOUT_SECONDS=25)
        for failure, reason in [
            (APIConnectionError(message="private diagnostics", request=request), "LLM_NETWORK"),
            (APITimeoutError(request), "LLM_TIMEOUT"),
            (AuthenticationError("private diagnostics", response=httpx.Response(401, request=request), body={}), "LLM_AUTH"),
            (RateLimitError("private diagnostics", response=httpx.Response(429, request=request), body={}), "LLM_RATE_LIMIT"),
        ]:
            with self.subTest(reason=reason):
                create = AsyncMock(side_effect=failure)
                manager = AsyncMock()
                manager.__aenter__.return_value = SimpleNamespace(
                    chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
                with (
                    patch("app.agent_service.llm_client.get_settings", return_value=settings),
                    patch("openai.AsyncOpenAI", return_value=manager),
                ):
                    with self.assertRaises(LlmUnavailableError) as error:
                        await LlmClient().complete_json("JSON", "测试")
                self.assertEqual(error.exception.reason, reason)
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(create.await_count, 1)

    async def test_configured_timeout_above_ten_seconds_reaches_sdk(self):
        settings = SimpleNamespace(LLM_API_KEY="test-key", LLM_BASE_URL="https://example.invalid/v1",
                                   LLM_MODEL_NAME="test-model", LLM_TIMEOUT_SECONDS=25)
        create = AsyncMock(return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"days":2}'))]))
        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch("app.agent_service.llm_client.get_settings", return_value=settings), \
             patch("openai.AsyncOpenAI", return_value=manager) as sdk:
            result = await LlmClient().complete_json("JSON", "测试")
        self.assertEqual(result["days"], 2)
        self.assertGreater(sdk.call_args.kwargs["timeout"], 24)
        self.assertLessEqual(sdk.call_args.kwargs["timeout"], 25)

    async def test_bad_json_and_invalid_schema_retry_once(self):
        def response(value):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=value))])
        create = AsyncMock(side_effect=[response("not json"), response('{"days":2}')])
        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        manager = AsyncMock()
        manager.__aenter__.return_value = fake
        with patch("openai.AsyncOpenAI", return_value=manager):
            result = await LlmClient().complete_json("JSON", "测试", validator=lambda d: TravelIntent.model_validate(d))
        self.assertEqual(result["days"], 2)
        self.assertEqual(create.await_count, 2)

    async def test_empty_output_does_not_become_empty_success(self):
        create = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None))]))
        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch("openai.AsyncOpenAI", return_value=manager):
            with self.assertRaises(LlmUnavailableError):
                await LlmClient().complete_json("JSON", "测试")
        self.assertEqual(create.await_count, 2)


class TestAiRouter(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app.routers.ai import router
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def test_copy_transport_follows_text_unless_form_explicitly_overrides(self):
        cases = [("全程步行", {}, "walking"), ("全程自驾", {}, "driving"),
                 ("", {}, "transit"), ("全程步行", {"transportMode": "transit"}, "transit"),
                 ("全程自驾", {"transportMode": "walking"}, "walking"),
                 ("去江汉路步行街逛", {}, "transit")]
        with patch.object(service.LlmClient, "is_configured", return_value=False), \
             patch("app.agent_service.travel_tools.AmapClient", return_value=SimpleNamespace(api_key="")):
            for wording, form, expected in cases:
                with self.subTest(wording=wording, form=form):
                    response = self.client.post("/api/ai/xiaohongshu-to-map", json={
                        "rawText": f"第一天{wording}去黄鹤楼和昙华林", **form}).json()
                    self.assertEqual(response["code"], 200)
                    result = response["data"]
                    self.assertEqual(result["transportMode"], expected)
                    self.assertEqual(result["parsedIntent"]["transport_mode"], expected)
                    route = result["days"][0]["nodes"][0]["nextRoute"]
                    self.assertEqual(route["mode"], expected)
                    if expected == "walking":
                        self.assertEqual(route["estimatedCost"], 0)

    def test_origin_date_fields_reach_b_on_both_endpoints(self):
        origin = {"name": "地图确认点", "lng": 114.3, "lat": 30.5, "departureTime": "08:30"}
        for path, field, target in [("/api/ai/generate-guide", "prompt", "generate_guide_by_prompt"),
                                    ("/api/ai/xiaohongshu-to-map", "rawText", "convert_xiaohongshu_to_map")]:
            with self.subTest(path=path), patch("app.routers.ai." + target, new_callable=AsyncMock, return_value={}) as generate:
                response = self.client.post(path, json={field: "武汉一天去黄鹤楼", "startDate": "2026-12-20", "origin": origin, "people": 4})
                self.assertEqual(response.json()["code"], 200)
                self.assertEqual(generate.call_args.kwargs["start_date"], date(2026, 12, 20))
                self.assertEqual(generate.call_args.kwargs["origin"].name, "地图确认点")
                self.assertEqual(generate.call_args.kwargs["origin"].departureTime, "08:30")
                self.assertEqual(generate.call_args.kwargs["people"], 4)

    def test_both_endpoints_reject_invalid_people(self):
        for path, field in [("/api/ai/generate-guide", "prompt"), ("/api/ai/xiaohongshu-to-map", "rawText")]:
            for people in (0, 31, 2.5):
                with self.subTest(path=path, people=people):
                    self.assertEqual(self.client.post(path, json={field: "武汉一天去黄鹤楼", "people": people}).status_code, 422)

    def test_outside_city_returns_specific_message_and_invalid_origin_is_rejected(self):
        response = self.client.post("/api/ai/generate-guide", json={"prompt": "去上海玩两天"})
        self.assertEqual(response.json()["code"], 40001)
        self.assertIn("仅支持武汉", response.json()["message"])
        self.assertEqual(self.client.post("/api/ai/generate-guide", json={"prompt": "武汉一天",
            "origin": {"lng": 116.4, "lat": 39.9}}).status_code, 422)

    def test_both_frozen_endpoints_keep_response_envelope(self):
        with patch.object(service.LlmClient, "is_configured", return_value=False), \
             patch("app.agent_service.travel_tools.AmapClient", return_value=SimpleNamespace(api_key="")):
            for path, payload in [("/api/ai/generate-guide", {"prompt": "武汉一天去黄鹤楼"}),
                                  ("/api/ai/xiaohongshu-to-map", {"rawText": "第一天去省博"})]:
                response = self.client.post(path, json=payload)
                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertEqual(set(body), {"code", "message", "data", "requestId"})
                self.assertEqual(body["code"], 200)
                self.assertTrue({"days", "summaryText", "vectorMapSvg", "budgetSummary", "optimizationMetrics"} <= set(body["data"]))

    def test_invalid_natural_language_input_is_controlled_error(self):
        response = self.client.post("/api/ai/generate-guide", json={"prompt": "武汉100天游"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], 40001)

    def test_direct_plan_returns_classified_fallback_and_local_points_on_rate_limit(self):
        provider = FakeLlm([LlmUnavailableError("LLM_RATE_LIMIT")], configured=True)
        with patch.object(service, "LlmClient", return_value=provider):
            response = self.client.post("/api/ai/generate-guide", json={
                "prompt": "武汉一天去黄鹤楼和省博", "planMode": "ai_direct",
            }).json()
        self.assertEqual(response["code"], 200)
        data = response["data"]
        self.assertEqual(data["effectivePlanMode"], "spatial_algo")
        self.assertEqual(data["planFallbackReason"], "LLM_RATE_LIMIT")
        self.assertTrue(any("限流" in warning for warning in data["warnings"]))
        self.assertEqual({n["name"] for n in data["days"][0]["nodes"]}, {"黄鹤楼公园", "湖北省博物馆"})

    def test_dated_plan_does_not_quote_a_past_year_free_ticket_as_current(self):
        with patch.object(service.LlmClient, "is_configured", return_value=False):
            response = self.client.post("/api/ai/generate-guide", json={
                "prompt": "2027年1月2日，武汉一天去东湖听涛",
            }).json()
        self.assertEqual(response["code"], 200)
        node = response["data"]["days"][0]["nodes"][0]
        self.assertIsNone(node["ticketPrice"])
        self.assertEqual(node["poiFacts"]["ticket"]["revisionStatus"], "expired")

    def test_overall_timeout_is_controlled_and_cancels_task(self):
        async def slow(**kwargs):
            await asyncio.sleep(1)
        with patch("app.routers.ai.generate_guide_by_prompt", side_effect=slow), \
             patch("app.routers.ai.REQUEST_TIMEOUT_SECONDS", 0.01):
            response = self.client.post("/api/ai/generate-guide", json={"prompt": "武汉游"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], 50201)


class TestStrictIntentOutput(unittest.IsolatedAsyncioTestCase):
    async def test_unspecified_values_do_not_erase_explicit_false(self):
        from app.agent_service.intent_service import parse_intent
        intent, _, reason = await parse_intent(
            "武汉一天去黄鹤楼", FakeLlm([{"people": None, "budget_amount": None,
                                           "transport_mode": None, "needs_breakfast": False,
                                           "needs_hotel": None}], configured=True))
        self.assertIsNone(reason)
        self.assertEqual(intent.people, 1)
        self.assertFalse(intent.needs_breakfast)

    def test_strict_request_is_scoped_to_official_provider(self):
        from app.agent_service.intent_service import INTENT_OUTPUT_SCHEMA
        from app.agent_service.llm_client import LlmClient
        client = LlmClient()
        client.base_url = "https://api.deepseek.com/v1"
        url, options = client.structured_request(INTENT_OUTPUT_SCHEMA)
        self.assertEqual(url, "https://api.deepseek.com/beta")
        self.assertTrue(options["tools"][0]["function"]["strict"])
        call = SimpleNamespace(function=SimpleNamespace(name="submit_travel_intent", arguments='{"people":null}'))
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))])
        self.assertEqual(client.response_content(reply, options), '{"people":null}')
        client.base_url = "https://example.invalid/v1"
        self.assertEqual(client.structured_request(INTENT_OUTPUT_SCHEMA),
                         (client.base_url, {"response_format": {"type": "json_object"}}))


if __name__ == "__main__":
    unittest.main()
