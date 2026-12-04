"""导出武汉内置矢量地图 GeoJSON 文件（db/wuhan_vector_map.geojson，成员 A 负责）.

无需连数据库也可直接基于种子空间节点与武汉五片区多边形生成，运行命令：
    python db/export_vector_map.py
"""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db.seed_helper import load_seed_pois  # noqa: E402
from app.spatial_engine.vector_map import build_wuhan_vector_geojson  # noqa: E402


def main() -> Path:
    pois = load_seed_pois()
    geojson = build_wuhan_vector_geojson(pois)
    out_path = ROOT_DIR / "db" / "wuhan_vector_map.geojson"
    out_path.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 已生成武汉内置矢量地图：{out_path}（共 {len(geojson['features'])} 个空间要素）")
    return out_path


if __name__ == "__main__":
    main()
