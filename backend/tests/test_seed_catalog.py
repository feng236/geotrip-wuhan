"""Seed files are shared by the importer and the offline planner."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.pois import load_raw_pois, load_seed_pois, load_seed_templates


def test_catalog_ids_and_template_references():
    rows = load_raw_pois()
    ids = {row["amap_poi_id"] for row in rows}
    assert len(ids) == len(rows) > 0
    assert [p["amap_poi_id"] for p in load_seed_pois()] == [p["amap_poi_id"] for p in rows]
    for template in load_seed_templates():
        assert template["poi_ids_json"]
        assert set(template["poi_ids_json"]) <= ids


def test_catalog_reads_do_not_share_nested_values():
    first = load_seed_pois()[0]
    first["tags"].append("test-only")
    assert "test-only" not in load_seed_pois()[0]["tags"]
