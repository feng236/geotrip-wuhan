from pathlib import Path
from datetime import date
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.routing import use_catalog_entrances
from app.services.pois import load_seed_pois, poi_facts


class TestPoiReview(unittest.TestCase):
    def test_all_seed_locations_expose_field_review_status(self):
        pois = load_seed_pois()
        self.assertGreaterEqual(len(pois), 77)
        self.assertEqual(len({poi["amap_poi_id"] for poi in pois}), len(pois))
        self.assertGreaterEqual(sum(poi["category"] == "SCENIC" for poi in pois), 54)
        self.assertTrue(all(p["poiFacts"]["reservation"]["status"] for p in pois))
        museum = next(p["poiFacts"] for p in pois if p["amap_poi_id"] == "WH_SEED_002")
        self.assertEqual(museum["ticket"]["status"], "free")
        self.assertEqual(museum["reservation"]["status"], "required")
        self.assertTrue(museum["ticket"]["source"]["checkedOn"])

    def test_hankou_heritage_stops_are_distinct_and_do_not_have_invented_hours(self):
        pois = {p["amap_poi_id"]: p for p in load_seed_pois()}
        expected = {"B0FFK4IHIB": "巴公房子", "B0FFIPHLDP": "咸安坊", "B001B1ASKL": "平和打包厂旧址"}
        for identifier, name in expected.items():
            with self.subTest(name=name):
                self.assertEqual(pois[identifier]["name"], name)
                self.assertEqual(pois[identifier]["open_hours"], "")
                self.assertEqual(pois[identifier]["poiFacts"]["ticket"]["status"], "not_applicable")

    def test_published_tickets_match_seed_and_keep_sources(self):
        for poi in load_seed_pois():
            if poi["category"] != "SCENIC":
                continue
            with self.subTest(name=poi["name"]):
                ticket = poi_facts(poi, today=date(2026, 12, 13))["ticket"]
                if ticket["status"] in {"verified", "free"}:
                    self.assertEqual(ticket["amount"], poi["ticket_price"])
                    self.assertTrue(ticket["source"]["url"].startswith("https://"))
                    self.assertEqual(ticket["status"] == "free", ticket["amount"] == 0)

    def test_moshan_admission_excludes_cherry_garden(self):
        for name, status, amount in (("东湖磨山景区", "free", 0), ("东湖磨山樱花园", "reference", 60)):
            poi = next(p for p in load_seed_pois() if p["name"] == name)
            ticket = poi_facts(poi, today=date(2026, 12, 13))["ticket"]
            self.assertEqual((ticket["status"], ticket["amount"]), (status, amount))

    def test_zero_without_evidence_is_not_free(self):
        metadata = poi_facts({"name": "未检查景点", "ticket_price": 0, "category": "SCENIC"})
        self.assertEqual(metadata["ticket"]["status"], "unknown")
        self.assertIsNone(metadata["ticket"]["amount"])

    def test_expired_annual_price_retains_source_without_promising_free(self):
        seed = next(p for p in load_seed_pois() if p["amap_poi_id"] == "WH_SEED_011")
        active = poi_facts(seed, today=date(2026, 12, 31))["ticket"]
        expired = poi_facts(seed, today=date(2027, 1, 1))["ticket"]
        self.assertEqual(active["status"], "free")
        self.assertEqual((expired["status"], expired["amount"], expired["historicalAmount"]), ("unknown", None, 0))
        self.assertTrue(expired["source"]["url"])

    def test_route_uses_identified_entrance_without_moving_unidentified_points(self):
        old = {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639}
        original, known = use_catalog_entrances([old, {**old, "poiId": "WH_SEED_001"}])
        self.assertEqual(original, old)
        self.assertEqual((known["lng"], known["lat"]), (114.300743, 30.545078))
        self.assertEqual(known["poiFacts"]["access"]["label"], "黄鹤楼公园西门游客中心")
