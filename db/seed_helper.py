"""种子数据加载辅助模块（供建库与离线矢量地图共享读取）."""

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List
from db.poi_review import attach_poi_facts


def _load_seed_module() -> ModuleType:
    seed_file = Path(__file__).resolve().parent / "03_seed_wuhan_pois.py"
    spec = importlib.util.spec_from_file_location("seed_wuhan_pois_mod", seed_file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_seed_pois() -> List[Dict[str, Any]]:
    return [attach_poi_facts(poi) for poi in _load_seed_module().WUHAN_SEED_POIS]


def load_seed_templates() -> List[Dict[str, Any]]:
    return _load_seed_module().WUHAN_GUIDE_TEMPLATES
