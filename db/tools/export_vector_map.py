import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.core.seed_helper import load_seed_pois
from app.spatial_engine.vector_map import build_wuhan_vector_geojson


def main() -> Path:
    pois = load_seed_pois()
    geojson = build_wuhan_vector_geojson(pois)
    out_path = ROOT_DIR / "db" / "exports" / "wuhan_vector_map.geojson"
    out_path.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 已生成武汉内置矢量地图：{out_path}（共 {len(geojson['features'])} 个空间要素）")
    return out_path


if __name__ == "__main__":
    main()
