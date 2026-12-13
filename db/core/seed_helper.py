"""读取项目内置数据。运行时与导入脚本各取独立副本。"""
import json
from pathlib import Path
from typing import Any

from db.core.poi_review import attach_poi_facts

_SEEDS = Path(__file__).resolve().parents[1] / "seeds"


def load_raw_pois() -> list[dict[str, Any]]:
    return json.loads((_SEEDS / "pois.json").read_text(encoding="utf-8"))


def load_seed_pois() -> list[dict[str, Any]]:
    return [attach_poi_facts(poi) for poi in load_raw_pois()]


def load_seed_templates() -> list[dict[str, Any]]:
    return json.loads((_SEEDS / "guide_templates.json").read_text(encoding="utf-8"))
