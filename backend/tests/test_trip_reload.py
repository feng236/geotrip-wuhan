from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.trip_payload import build_trip_payload
from app.core.exporter import export_trip_to_text, export_trip_to_xlsx
from app.schemas.trip import SaveNodeInput, TripBudgetSnapshot
from app.core.planning_context import FirstStop, PlanningContext


class TestDiningExport(unittest.TestCase):
    def test_dining_does_not_show_tickets_in_text_or_xlsx(self):
        from openpyxl import load_workbook

        nodes = [
            {"name": "餐厅", "nodeType": "FOOD", "ticketPrice": None, "estimatedCost": 75},
            {"name": "早餐店", "nodeType": "BREAKFAST", "ticketPrice": 12, "estimatedCost": None},
            {"name": "门票未知景点", "nodeType": "SCENIC", "ticketPrice": None},
            {"name": "免费景点", "nodeType": "SCENIC", "ticketPrice": 0},
            {"name": "收费景点", "nodeType": "SCENIC", "ticketPrice": 70},
        ]
        trip = {"days": [{"dayIndex": 1, "nodes": nodes}]}
        text = export_trip_to_text(trip).getvalue().decode("utf-8")
        for name in ("餐厅", "早餐店"):
            line = next(line for line in text.splitlines() if line.startswith("None.") and name in line)
            self.assertNotIn("门票:", line)
        self.assertIn("门票未知景点 | 门票: 待核实", text)
        self.assertIn("免费景点 | 门票: 0元", text)
        book = load_workbook(export_trip_to_xlsx(trip), read_only=True)
        self.addCleanup(book.close)
        rows = list(book.active.values)[1:]
        self.assertEqual([row[6] for row in rows], [None, None, "待核实", 0, 70])
        self.assertEqual(rows[0][8], 75)


def _planning_context():
    return PlanningContext(startDate="2026-12-31", people=2, transportMode="transit",
        origin={"name": "确认起点", "lng": 114.31, "lat": 30.56, "departureTime": "08:00"},
        firstStop=FirstStop.from_node({"poiId": "", "name": "站点 1", "startTime": "09:00",
                                      "location": {"lng": 114.3, "lat": 30.55}}),
        originRoute={"mode": "transit", "source": "amap", "durationMin": 25, "estimatedCost": 4,
                     "polyline": "114.31,30.56;114.3,30.55", "transit": {"lineNames": ["测试公交"]}}).model_dump(mode="json")


def _trip(estimated_cost=34, **metadata):
    return SimpleNamespace(id=42, title="历史回显", city="武汉", days_count=1,
                           plan_mode="spatial_algo", total_budget=200,
                           estimated_cost=estimated_cost, summary_text="",
                           saved_map_svg="", metrics_json=metadata)


def _node(idx, kind, cost, zone="WUCHANG", route=None):
    return SimpleNamespace(id=idx, sort_order=idx, day_index=1, node_type=kind,
                           meal_slot="NONE", poi_id="", name=f"站点 {idx}",
                           zone_code=zone, address="", lng=114.30, lat=30.55,
                           start_time="09:00", visit_duration_min=30, ticket_price=0,
                           estimated_cost=cost, guide_text="", nav_uri="",
                           booking_links_json=[], next_route_json=route)


class TestSavedTripReload(unittest.TestCase):
    def test_lodging_and_transit_references_have_neither_ticket_nor_extra_leg(self):
        trip = _trip(290, _unknownNodeCosts={"1:2": ["ticket"], "1:3": ["ticket"]},
                     _budgetSnapshot={"people": 1, "breakdown": {
                         "scenic": 30, "hotel": 260, "transport": 0, "food": 0}})
        nodes = [_node(1, "SCENIC", 30), _node(2, "HOTEL", 260), _node(3, "TRANSIT", 0)]
        result = build_trip_payload(trip, nodes)
        self.assertEqual(result["budgetSummary"]["missingTransportLegs"], 0)
        self.assertEqual(result["budgetSummary"]["unknownCostPlaces"], [])
        self.assertIsNone(result["days"][0]["nodes"][1]["ticketPrice"])
        trip.metrics_json["_unknownNodeCosts"]["1:2"].append("cost")
        self.assertIn("站点 2", build_trip_payload(trip, nodes)["budgetSummary"]["unknownCostPlaces"])

    def test_room_counts_are_per_night_and_exported_with_the_saved_hotel(self):
        trip = _trip(800, _lodgingRooms={"1:1": 1, "2:1": 3})
        trip.days_count = 3
        first, second = _node(1, "HOTEL", 200), _node(1, "HOTEL", 200)
        second.day_index = 2
        result = build_trip_payload(trip, [first, second])
        self.assertEqual([day["nodes"][0]["rooms"] for day in result["days"][:2]], [1, 3])
        self.assertEqual(result["budgetSummary"]["breakdown"]["hotel"], 800)
        from openpyxl import load_workbook
        book = load_workbook(export_trip_to_xlsx(result), read_only=True)
        self.assertEqual([row[-1] for row in list(book["住宿安排"].values)[1:]], [1, 3])
        text = export_trip_to_text(result).getvalue().decode("utf-8")
        self.assertIn("3 间", text)

    def test_manual_transit_details_survive_reload_and_export(self):
        route = {"mode": "transit", "source": "amap", "durationMin": 35, "estimatedCost": 6.5,
                 "manualFare": 6.5, "costStatus": "manual", "userLine": "轨道交通8号线",
                 "viaStation": {"name": "小洪山站", "location": {"lng": 114.345, "lat": 30.5393}}}
        trip = _trip(6.5, _budgetSnapshot={"breakdown": {"transport": 6.5}})
        result = build_trip_payload(trip, [_node(1, "SCENIC", 0, route=route), _node(2, "SCENIC", 0)])
        self.assertEqual(result["days"][0]["nodes"][0]["nextRoute"], route)
        self.assertEqual(result["budgetSummary"]["breakdown"]["transport"], 6.5)
        self.assertIn("经小洪山站；自定线路：轨道交通8号线",
                      export_trip_to_text(result).getvalue().decode("utf-8"))
        from openpyxl import load_workbook
        sheets = load_workbook(export_trip_to_xlsx(result), read_only=True)
        self.assertIn("手填费用6.5元", list(sheets["自定交通"].values)[1][2])

    def test_daily_settings_and_terminal_survive_reload_without_invalidating_day_one(self):
        context = _planning_context()
        context.update(transportMode="driving", destination={"name": "武汉站", "lng": 114.4, "lat": 30.6},
            dayConstraints=[{"dayIndex": 1, "transportMode": "driving", "availableFrom": "15:00"},
                            {"dayIndex": 2, "transportMode": "transit"}])
        context["originRoute"]["mode"] = "driving"
        context["firstStop"]["startTime"] = "15:30"
        first = _node(1, "SCENIC", 0)
        first.start_time = "15:30"
        end = _node(2, "DESTINATION", 0)
        end.name, end.day_index, end.visit_duration_min = "武汉站", 2, 0
        trip = _trip(4, _transportMode="transit", _planningContext=context,
                     _budgetSnapshot={"breakdown": {"transport": 4}, "people": 2})
        trip.days_count = 2
        result = build_trip_payload(trip, [first, end])
        self.assertEqual([d["transportMode"] for d in result["days"]], ["driving", "transit"])
        self.assertEqual(result["days"][0]["availableFrom"], "15:00")
        self.assertIsNotNone(result["days"][0]["originRoute"])
        self.assertEqual(result["parsedIntent"]["destination"]["name"], "武汉站")
        self.assertEqual(result["days"][1]["nodes"][-1]["visitDurationMin"], 0)

    def test_per_day_settings_can_be_saved_without_planning_context(self):
        trip = _trip(_dayConstraints=[{"dayIndex": 1, "transportMode": "walking"},
                                     {"dayIndex": 2, "transportMode": "driving"}])
        trip.days_count = 2
        result = build_trip_payload(trip, [])
        self.assertEqual([d["transportMode"] for d in result["days"]], ["walking", "driving"])
    def test_budget_metadata_is_optional_for_old_snapshots(self):
        data = build_trip_payload(_trip(0, _budgetSnapshot={"breakdown": {}, "people": 2}), [])
        self.assertEqual(data["budgetSummary"]["people"], 2)
        self.assertNotIn("budgetBasis", data["budgetSummary"])
        self.assertNotIn("perPersonBudget", data["budgetSummary"])

    def test_changed_total_or_people_does_not_restore_stale_per_person_label(self):
        for total, people in [(1500, 2), (1600, 4)]:
            with self.subTest(total=total, people=people):
                trip = _trip(0, _budgetSnapshot={"breakdown": {}, "people": people,
                    "budgetBasis": "per_person", "perPersonBudget": 800, "budgetProvided": True})
                trip.total_budget = total
                data = build_trip_payload(trip, [])
                self.assertEqual(data["budgetSummary"]["budgetBasis"], "total")
                self.assertNotIn("perPersonBudget", data["budgetSummary"])
                self.assertEqual(data["budgetSummary"]["totalBudget"], total)
                self.assertEqual(data["budgetSummary"]["people"], people)

    def test_per_person_budget_allows_zero_but_rejects_missing_or_invalid_amount(self):
        for amount in (-1, float("inf"), float("nan"), None):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                TripBudgetSnapshot(breakdown={}, budgetBasis="per_person", perPersonBudget=amount)
        zero = TripBudgetSnapshot(breakdown={}, budgetBasis="per_person", perPersonBudget=0)
        self.assertEqual(zero.perPersonBudget, 0)

    def test_saved_zero_per_person_budget_is_not_mistaken_for_missing_metadata(self):
        from openpyxl import load_workbook

        trip = _trip(0, _budgetSnapshot={"breakdown": {}, "people": 2, "budgetBasis": "per_person",
                                      "perPersonBudget": 0, "budgetProvided": True})
        trip.total_budget = 0
        data = build_trip_payload(trip, [])
        self.assertEqual(data["budgetSummary"]["budgetBasis"], "per_person")
        self.assertEqual(data["budgetSummary"]["perPersonBudget"], 0)
        txt = export_trip_to_text(data).getvalue().decode("utf-8")
        self.assertIn("出行人数：2", txt)
        self.assertIn("预算口径：按人均预算", txt)
        self.assertIn("人均预算(元)：0", txt)
        wb = load_workbook(export_trip_to_xlsx(data), read_only=True)
        self.addCleanup(wb.close)
        rows = dict(wb["预算与费用来源"].values)
        self.assertEqual(rows["出行人数"], 2)
        self.assertEqual(rows["预算口径"], "按人均预算")
        self.assertEqual(rows["人均预算(元)"], 0)

    def test_saved_context_restores_date_origin_lines_and_group_budget(self):
        trip = _trip(4, _planningContext=_planning_context(), _transportMode="transit",
                     _budgetSnapshot={"breakdown": {"transport": 4}, "people": 2})
        trip.days_count = 2
        result = build_trip_payload(trip, [_node(1, "SCENIC", 0)])
        self.assertEqual([d["date"] for d in result["days"]], ["2026-12-31", "2027-01-01"])
        self.assertEqual(result["optimizationMetrics"]["_startDate"], "2026-12-31")
        self.assertEqual(result["parsedIntent"]["origin"]["name"], "确认起点")
        self.assertEqual(result["days"][0]["originRoute"]["transit"]["lineNames"], ["测试公交"])
        self.assertIsNone(result["days"][1]["originRoute"])
        self.assertEqual(result["budgetSummary"]["breakdown"]["transport"], 4)
        self.assertEqual(result["budgetSummary"]["missingTransportLegs"], 0)
        text = export_trip_to_text(result).getvalue().decode("utf-8")
        self.assertIn("2026-12-31", text)
        self.assertIn("起点：确认起点", text)
        self.assertIn("测试公交", text)
        from openpyxl import load_workbook
        wb = load_workbook(export_trip_to_xlsx(result), read_only=True)
        rows = list(wb["武汉行程计划表"].values)
        self.assertEqual(rows[1][3], "ORIGIN")
        self.assertEqual(rows[1][-1], "2026-12-31")
        self.assertIn("测试公交", rows[1][9])

    def test_edited_first_stop_time_location_mode_people_or_date_invalidates_origin_route(self):
        for change in ("name", "lng", "time", "mode", "people", "date"):
            with self.subTest(change=change):
                node = _node(1, "SCENIC", 0)
                metadata = {"_planningContext": _planning_context(), "_transportMode": "transit",
                            "_budgetSnapshot": {"breakdown": {"transport": 4}, "people": 2}}
                if change == "name":
                    node.name = "替换地点"
                elif change == "lng":
                    node.lng = 114.4
                elif change == "time":
                    node.start_time = "10:00"
                elif change == "mode":
                    metadata["_transportMode"] = "driving"
                elif change == "people":
                    metadata["_budgetSnapshot"]["people"] = 4
                else:
                    metadata["_startDate"] = "2027-01-02"
                result = build_trip_payload(_trip(4, **metadata), [node])
                self.assertIsNone(result["days"][0]["originRoute"])
                self.assertIsNone(result["optimizationMetrics"]["_planningContext"]["originRoute"])
                self.assertEqual(result["budgetSummary"]["missingTransportLegs"], 1)
                self.assertFalse(result["budgetSummary"]["isCostComplete"])
                self.assertTrue(result["warnings"])
                self.assertEqual(result["budgetSummary"]["estimatedTotalCost"], 4)
                text = export_trip_to_text(result).getvalue().decode("utf-8")
                self.assertIn("接驳路线待重算", text)
                self.assertNotIn("测试公交", text)
                if change == "people":
                    self.assertEqual(result["parsedIntent"]["people"], 4)

    def test_malformed_context_is_ignored_and_legacy_date_still_restored(self):
        for context in ({"version": 8}, [], {**_planning_context(), "originRoute": {"durationMin": -1}}):
            with self.subTest(context=context):
                result = build_trip_payload(_trip(_planningContext=context, _startDate="2027-01-01"), [])
                self.assertEqual(result["days"][0]["date"], "2027-01-01")
                self.assertIsNone(result["parsedIntent"]["origin"])
                self.assertNotIn("_planningContext", result["optimizationMetrics"])

    def test_ticket_facts_use_each_scheduled_day_on_reload(self):
        trip = _trip(_startDate="2026-12-31")
        trip.days_count = 2
        first, second = _node(1, "SCENIC", 0), _node(2, "SCENIC", 0)
        first.poi_id = second.poi_id = "WH_SEED_011"
        second.day_index = 2
        result = build_trip_payload(trip, [first, second])
        self.assertEqual(result["days"][0]["nodes"][0]["poiFacts"]["ticket"]["status"], "free")
        self.assertEqual(result["days"][1]["nodes"][0]["poiFacts"]["ticket"]["revisionStatus"], "expired")

    def test_self_arranged_meal_break_cost_remains_incomplete_on_reload(self):
        data = build_trip_payload(_trip(0, _budgetSnapshot={"breakdown": {}, "people": 1},
            _dayMealBreaks={"1": [{"mealSlot": "BREAKFAST", "startTime": "08:00",
                                    "durationMin": 40, "label": "早餐自理"}]}), [])
        self.assertFalse(data["budgetSummary"]["isCostComplete"])

    def test_empty_first_day_cannot_restore_an_old_origin_route(self):
        data = build_trip_payload(_trip(_planningContext=_planning_context()), [])
        self.assertIsNone(data["optimizationMetrics"]["_planningContext"]["originRoute"])

    def test_uncertain_old_prices_and_positive_residual_survive_export(self):
        from openpyxl import load_workbook

        rows = [_node(1, "BREAKFAST", 25, route={"mode": "transit", "durationMin": 10, "estimatedCost": 0}),
                _node(2, "SCENIC", 0)]
        result = build_trip_payload(_trip(99), rows)
        budget = result["budgetSummary"]
        self.assertEqual(budget["legacyBudgetOrigin"], {
            "recordedTotal": 99, "recoveredSubtotal": 25, "peopleUnknown": True, "unmatchedAmount": 74,
        })
        self.assertEqual(budget["missingTransportLegs"], 1)
        self.assertFalse(budget["isCostComplete"])
        self.assertIsNone(result["days"][0]["nodes"][1]["ticketPrice"])
        self.assertIsNone(result["days"][0]["nodes"][0]["nextRoute"]["estimatedCost"])
        self.assertIn("未对齐金额(原存档总额减原分项，元)：74", export_trip_to_text(result).getvalue().decode("utf-8"))
        wb = load_workbook(export_trip_to_xlsx(result), read_only=True)
        self.assertIn(74, [v for _, v in wb["预算与费用来源"].values])

    def test_negative_residual_retains_original_amounts_and_explicit_walking_is_free(self):
        rows = [_node(1, "BREAKFAST", 25, route={"mode": "walking", "estimatedCost": 0}),
                _node(2, "SCENIC", 0)]
        result = build_trip_payload(_trip(5), rows)
        self.assertEqual(result["budgetSummary"]["legacyBudgetOrigin"]["unmatchedAmount"], -20)
        self.assertEqual(result["budgetSummary"]["estimatedTotalCost"], 5)
        self.assertEqual(result["days"][0]["nodes"][0]["nextRoute"]["costStatus"], "free")
        self.assertEqual(result["budgetSummary"]["missingTransportLegs"], 0)

    def test_revised_snapshot_keeps_distinct_original_provenance(self):
        rows = [_node(1, "BREAKFAST", 25, route={"mode": "transit", "estimatedCost": 3, "costStatus": "estimate"}),
                _node(2, "SCENIC", 0)]
        result = build_trip_payload(_trip(28, _budgetSnapshot={"breakdown": {"food": 25, "transport": 3}},
                                           _legacyBudgetOrigin={"recordedTotal": 99, "recoveredSubtotal": 25},
                                           _unknownNodeCosts={"1:2": ["ticket", "cost"]}), rows)
        budget = result["budgetSummary"]
        self.assertEqual(budget["budgetSource"], "saved_snapshot")
        self.assertEqual(budget["estimatedTotalCost"], 28)
        self.assertEqual(budget["legacyBudgetOrigin"]["unmatchedAmount"], 74)
        self.assertEqual(result["days"][0]["nodes"][0]["nextRoute"]["costStatus"], "estimate")

    def test_old_saved_trip_recovers_breakfast_transport_and_chinese_zones(self):
        data = build_trip_payload(_trip(), [
            _node(2, "SCENIC", 0, zone="EAST_LAKE"),
            _node(1, "BREAKFAST", 25, route={"estimatedCost": 9}),
        ])
        self.assertEqual(data["budgetSummary"]["breakdown"], {
            "scenic": 0, "food": 25, "hotel": 0, "transport": 9,
        })
        self.assertEqual(data["budgetSummary"]["estimatedTotalCost"], 34)
        self.assertEqual(data["days"][0]["zoneSummary"], "武昌古城片区 / 东湖生态风景区（0次跨江）")

    def test_reloading_preserves_a_consistent_group_budget_snapshot(self):
        snapshot = {"breakdown": {"scenic": 0, "food": 50, "hotel": 0, "transport": 9},
                    "people": 2, "hotelCostOutsideBudget": 300}
        data = build_trip_payload(_trip(59, _budgetSnapshot=snapshot, runId="case"), [
            _node(1, "BREAKFAST", 25, route={"estimatedCost": 9}),
            _node(2, "SCENIC", 0),
        ])
        self.assertEqual(data["optimizationMetrics"], {"runId": "case"})
        self.assertEqual(data["budgetSummary"]["breakdown"], snapshot["breakdown"])
        self.assertEqual(data["budgetSummary"]["estimatedTotalCost"], 59)
        self.assertEqual(data["budgetSummary"]["people"], 2)
        self.assertEqual(data["budgetSummary"]["hotelCostOutsideBudget"], 300)

    def test_inconsistent_snapshot_recovers_known_node_and_route_costs(self):
        data = build_trip_payload(_trip(_budgetSnapshot={"breakdown": {"food": 0}}), [
            _node(1, "BREAKFAST", 25, route={"estimatedCost": "9"}),
            _node(2, "SCENIC", 0),
        ])
        self.assertEqual(data["budgetSummary"]["breakdown"]["food"], 25)
        self.assertEqual(data["budgetSummary"]["breakdown"]["transport"], 9)

    def test_saved_trip_rejects_out_of_city_coordinates(self):
        with self.assertRaises(ValidationError):
            SaveNodeInput(name="越界节点", lng=0, lat=0)
        self.assertEqual(SaveNodeInput(name="黄鹤楼", lng=114.302556, lat=30.544639).lng, 114.302556)


class TestPlanningSaveRoundTrip(unittest.IsolatedAsyncioTestCase):
    async def test_b_response_survives_existing_save_contract(self):
        from app.agent_service import planner_service as service
        from app.models.trip import Trip
        from app.routers.trips import save_trip
        from app.schemas.trip import SaveTripRequest

        with patch.object(service.LlmClient, "is_configured", return_value=False), \
             patch("app.agent_service.travel_tools.AmapClient", return_value=SimpleNamespace(api_key="")):
            generated = await service.generate_guide_by_prompt(
                "武汉四天，两个人，人均预算800元，第一天打车，后面公交地铁，第一天下午三点到武汉", people=4,
                start_date="2026-12-12", origin={"lng": 114.3, "lat": 30.5, "name": "地图选点"},
                destination={"lng": 114.4243, "lat": 30.6069, "name": "武汉站"})
        budget = generated["budgetSummary"]
        payload = SaveTripRequest(title=generated["title"], daysCount=len(generated["days"]),
            planMode=generated["planMode"], transportMode=generated["transportMode"],
            totalBudget=budget["totalBudget"], estimatedCost=budget["estimatedTotalCost"],
            budgetSnapshot={key: budget[key] for key in ("breakdown", "people", "hotelCostOutsideBudget",
                "budgetBasis", "perPersonBudget", "budgetProvided")}, metrics=generated["optimizationMetrics"],
            dayConstraints=[{"dayIndex": d["dayIndex"], "transportMode": d["transportMode"],
                             "availableFrom": d["availableFrom"]} for d in generated["days"]],
            dayMealBreaks={d["dayIndex"]: d["mealBreaks"] for d in generated["days"]},
            nodes=[{**n, **n["location"], "dayIndex": d["dayIndex"], "nextRoute": n["nextRoute"] or {}}
                   for d in generated["days"] for n in d["nodes"]])
        stored = []
        async def assign_ids():
            for index, row in enumerate(stored, 1):
                row.id = index
                if isinstance(row, Trip):
                    row.city = "武汉"
        db = SimpleNamespace(add=stored.append, flush=AsyncMock(side_effect=assign_ids))
        saved = await save_trip(payload, SimpleNamespace(state=SimpleNamespace()), SimpleNamespace(id=7), db)
        self.assertEqual(saved.data.tripId, 1)
        self.assertEqual(stored[0].user_id, 7)
        restored = build_trip_payload(stored[0], stored[1:])
        self.assertEqual(restored["startDate"], generated["startDate"])
        self.assertEqual(restored["parsedIntent"]["origin"], generated["parsedIntent"]["origin"])
        self.assertEqual(restored["parsedIntent"]["destination"]["name"], "武汉站")
        self.assertEqual([d["transportMode"] for d in restored["days"]], ["driving", "transit", "transit", "transit"])
        self.assertEqual(restored["days"][0]["availableFrom"], "15:00")
        self.assertEqual(restored["days"][-1]["nodes"][-1]["name"], "武汉站")
        self.assertEqual(restored["days"][-1]["nodes"][-1]["visitDurationMin"], 0)
        self.assertEqual(restored["days"][0]["originRoute"], generated["days"][0]["originRoute"])
        self.assertEqual(restored["budgetSummary"]["people"], 4)
        self.assertEqual(restored["budgetSummary"]["totalBudget"], 3200)
        self.assertEqual(restored["budgetSummary"]["budgetBasis"], "per_person")
        self.assertEqual(restored["budgetSummary"]["perPersonBudget"], 800)
        self.assertTrue(restored["budgetSummary"]["budgetProvided"])
        self.assertEqual(restored["budgetSummary"]["breakdown"], budget["breakdown"])
        self.assertEqual(restored["budgetSummary"]["estimatedTotalCost"], budget["estimatedTotalCost"])
        self.assertEqual(restored["budgetSummary"]["isCostComplete"], budget["isCostComplete"])

    async def test_detail_and_export_owner_check_remains_enforced(self):
        from app.routers.trips import get_trip_detail, export_trip_plan
        from app.exceptions import BizException

        db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(
            scalar_one_or_none=lambda: SimpleNamespace(id=42, user_id=8))))
        with self.assertRaises(BizException):
            await get_trip_detail(42, SimpleNamespace(), SimpleNamespace(id=7), db)
        with self.assertRaises(BizException):
            await export_trip_plan(42, "txt", SimpleNamespace(id=7), db)
