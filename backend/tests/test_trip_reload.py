from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routers.trips import _build_trip_payload
from app.core.exporter import export_trip_to_text, export_trip_to_xlsx
from app.schemas.trip import SaveNodeInput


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
    def test_uncertain_old_prices_and_positive_residual_survive_export(self):
        from openpyxl import load_workbook

        rows = [_node(1, "BREAKFAST", 25, route={"mode": "transit", "durationMin": 10, "estimatedCost": 0}),
                _node(2, "SCENIC", 0)]
        result = _build_trip_payload(_trip(99), rows)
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
        result = _build_trip_payload(_trip(5), rows)
        self.assertEqual(result["budgetSummary"]["legacyBudgetOrigin"]["unmatchedAmount"], -20)
        self.assertEqual(result["budgetSummary"]["estimatedTotalCost"], 5)
        self.assertEqual(result["days"][0]["nodes"][0]["nextRoute"]["costStatus"], "free")
        self.assertEqual(result["budgetSummary"]["missingTransportLegs"], 0)

    def test_revised_snapshot_keeps_distinct_original_provenance(self):
        rows = [_node(1, "BREAKFAST", 25, route={"mode": "transit", "estimatedCost": 3, "costStatus": "estimate"}),
                _node(2, "SCENIC", 0)]
        result = _build_trip_payload(_trip(28, _budgetSnapshot={"breakdown": {"food": 25, "transport": 3}},
                                           _legacyBudgetOrigin={"recordedTotal": 99, "recoveredSubtotal": 25},
                                           _unknownNodeCosts={"1:2": ["ticket", "cost"]}), rows)
        budget = result["budgetSummary"]
        self.assertEqual(budget["budgetSource"], "saved_snapshot")
        self.assertEqual(budget["estimatedTotalCost"], 28)
        self.assertEqual(budget["legacyBudgetOrigin"]["unmatchedAmount"], 74)
        self.assertEqual(result["days"][0]["nodes"][0]["nextRoute"]["costStatus"], "estimate")

    def test_old_saved_trip_recovers_breakfast_transport_and_chinese_zones(self):
        data = _build_trip_payload(_trip(), [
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
        data = _build_trip_payload(_trip(59, _budgetSnapshot=snapshot, runId="case"), [
            _node(1, "BREAKFAST", 25, route={"estimatedCost": 9}),
            _node(2, "SCENIC", 0),
        ])
        self.assertEqual(data["optimizationMetrics"], {"runId": "case"})
        self.assertEqual(data["budgetSummary"]["breakdown"], snapshot["breakdown"])
        self.assertEqual(data["budgetSummary"]["estimatedTotalCost"], 59)
        self.assertEqual(data["budgetSummary"]["people"], 2)
        self.assertEqual(data["budgetSummary"]["hotelCostOutsideBudget"], 300)

    def test_inconsistent_snapshot_recovers_known_node_and_route_costs(self):
        data = _build_trip_payload(_trip(_budgetSnapshot={"breakdown": {"food": 0}}), [
            _node(1, "BREAKFAST", 25, route={"estimatedCost": "9"}),
            _node(2, "SCENIC", 0),
        ])
        self.assertEqual(data["budgetSummary"]["breakdown"]["food"], 25)
        self.assertEqual(data["budgetSummary"]["breakdown"]["transport"], 9)

    def test_saved_trip_rejects_out_of_city_coordinates(self):
        with self.assertRaises(ValidationError):
            SaveNodeInput(name="越界节点", lng=0, lat=0)
        self.assertEqual(SaveNodeInput(name="黄鹤楼", lng=114.302556, lat=30.544639).lng, 114.302556)
