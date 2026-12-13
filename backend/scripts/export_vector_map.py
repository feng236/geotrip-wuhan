import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services.pois import load_seed_pois
from app.spatial_engine.vector_map import build_wuhan_vector_geojson


def main() -> Path:
    pois = load_seed_pois()
    geojson = build_wuhan_vector_geojson(pois)
    out_path = BACKEND_DIR / "exports" / "wuhan_vector_map.geojson"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 已生成武汉内置矢量地图：{out_path}（共 {len(geojson['features'])} 个空间要素）")
    return out_path


if __name__ == "__main__":
    main()
