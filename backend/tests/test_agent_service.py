"""B模块回归：真实攻略、核验边界、预算、双模式和接口异常。无外部API调用。"""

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

from app.agent_service.intent_service import explicit_intent, TravelIntent
from app.agent_service.travelogue_extractor import (
    extract_alias_candidates_fallback, extract_place_mentions, expired_activities, extract_travelogue)
from app.agent_service.travel_tools import resolve_places
from app.agent_service import planner_service as service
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

    async def complete_json(self, *args, validator=None):
        data = next(self.replies)
        if isinstance(data, Exception):
            raise data
        if validator:
            validator(data)
        return data


class TestIntent(unittest.TestCase):
    def test_per_person_budget_and_transport(self):
        intent = TravelIntent.model_validate(explicit_intent("武汉两日游，两个人，人均预算800元，全程步行，住宿另算"))
        self.assertEqual((intent.days, intent.people, intent.total_budget), (2, 2, 1600))
        self.assertEqual(intent.transport_mode, "walking")
        self.assertFalse(intent.budget_includes_hotel)

    def test_total_budget_is_not_multiplied(self):
        intent = TravelIntent.model_validate(explicit_intent("三个人，3天，总预算1500元，公共交通"))
        self.assertEqual(intent.total_budget, 1500)

    def test_dates_and_cross_river(self):
        intent = TravelIntent.model_validate(explicit_intent("2026年12月12日和13日游玩，乘地铁过江"))
        self.assertEqual(intent.days, 2)
        self.assertEqual(intent.start_date, date(2026, 12, 12))
        self.assertFalse(intent.avoid_cross_river)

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
    def setUp(self):
        no_map = patch("app.agent_service.travel_tools.AmapClient", return_value=SimpleNamespace(api_key=""))
        no_llm = patch.object(service, "LlmClient", return_value=FakeLlm())
        no_map.start()
        no_llm.start()
        self.addCleanup(no_map.stop)
        self.addCleanup(no_llm.stop)

    async def test_empty_copy_never_substitutes_default_pois(self):
        result = await service.convert_xiaohongshu_to_map("今天心情很好，没有具体地名")
        self.assertFalse(any(day["nodes"] for day in result["days"]))
        self.assertEqual(result["extractedNames"], [])
        self.assertIn("<svg", result["vectorMapSvg"])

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

    async def test_copy_preserves_source_order_and_cross_river(self):
        result = await service.convert_xiaohongshu_to_map("Day1：省博、东湖听涛景区\nDay2：黄鹤楼、昙华林、黎黄陂路")
        self.assertEqual([n["name"] for n in result["days"][0]["nodes"]],
                         ["湖北省博物馆", "东湖生态旅游风景区（听涛景区）"])
        self.assertEqual([n["name"] for n in result["days"][1]["nodes"]],
                         ["黄鹤楼公园", "昙华林历史文化街区", "黎黄陂路历史风貌街"])
        self.assertTrue(result["preservesSourceOrder"])
        self.assertTrue(any("跨江" in warning for warning in result["warnings"]))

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

    async def test_hotel_outside_budget(self):
        result = await service.generate_guide_by_prompt("武汉3天，2个人，人均预算800，需要住宿，住宿另算，去黄鹤楼")
        self.assertEqual(result["budgetSummary"]["breakdown"]["hotel"], 0)
        self.assertEqual(result["budgetSummary"]["hotelCostOutsideBudget"], 780)

    async def test_ai_mode_is_real_validated_plan(self):
        llm = FakeLlm([{}, {"days": [
            {"dayIndex": 1, "nodes": [{"poiId": "WH_SEED_002", "startTime": "10:00", "visitDurationMin": 120}]},
            {"dayIndex": 2, "nodes": [{"poiId": "WH_SEED_001", "startTime": "09:30", "visitDurationMin": 90}]}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉两日游，去黄鹤楼和省博", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "ai_direct")
        self.assertEqual(result["days"][0]["nodes"][0]["name"], "湖北省博物馆")
        self.assertEqual(result["days"][0]["nodes"][0]["startTime"], "10:00")

    async def test_invented_id_triggers_spatial_fallback(self):
        llm = FakeLlm([{}, {"days": [{"dayIndex": 1, "nodes": [
            {"poiId": "FAKE", "startTime": "09:00", "visitDurationMin": 90}]}]}], True)
        with patch.object(service, "LlmClient", return_value=llm):
            result = await service.generate_guide_by_prompt("武汉一天去黄鹤楼", plan_mode="ai_direct")
        self.assertEqual(result["effectivePlanMode"], "spatial_algo")
        self.assertEqual(result["days"][0]["nodes"][0]["poiId"], "WH_SEED_001")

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
        result = service._assemble_formatted_days([nodes])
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
        # A limit during intent parsing must not spend a second upstream request.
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


if __name__ == "__main__":
    unittest.main()
