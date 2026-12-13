import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend" if (ROOT_DIR / "backend").is_dir() else ROOT_DIR))

from app.spatial_engine.coord_transform import is_in_wuhan_bbox
from app.services.pois import load_raw_pois, load_seed_templates

WUHAN_SEED_POIS = load_raw_pois()
WUHAN_GUIDE_TEMPLATES = load_seed_templates()


def seed_wuhan_data(poi_ids: set[str] | None = None) -> None:
    """将核心 POI 与攻略模板幂等写入 PostGIS。"""
    selected = [poi for poi in WUHAN_SEED_POIS if poi_ids is None or poi["amap_poi_id"] in poi_ids]
    if poi_ids and poi_ids != {poi["amap_poi_id"] for poi in selected}:
        raise ValueError("指定的景点 ID 不在种子库中")
    templates = WUHAN_GUIDE_TEMPLATES if poi_ids is None else []
    import psycopg2

    raw_url = os.getenv(
        "DATABASE_URL",
        "postgresql://geotrip:change_me_strong_password@localhost:5432/geotrip_wuhan",
    )
    sync_url = raw_url.replace("postgresql+asyncpg://", "postgresql://")

    conn = psycopg2.connect(sync_url)
    try:
        with conn.cursor() as cur:
            for poi in selected:
                lng, lat = poi["lng"], poi["lat"]
                if not is_in_wuhan_bbox(lng, lat):
                    raise ValueError(f"POI 坐标超出武汉市域范围: {poi['name']} ({lng}, {lat})")

                cur.execute(
                    """
                    INSERT INTO wuhan_pois (
                        amap_poi_id, name, category, zone_code, tags, source_platforms,
                        ticket_price, visit_duration_min, guide_text, is_indoor,
                        avg_cost, rating, open_hours, nearest_subway, subway_dist_m,
                        address, geom
                    )
                    VALUES (
                        %(amap_poi_id)s, %(name)s, %(category)s,
                        COALESCE((
                            SELECT zone_code FROM wuhan_zones
                            WHERE ST_Contains(geom, ST_SetSRID(ST_MakePoint(%(lng)s, %(lat)s), 4326))
                            LIMIT 1
                        ), ''),
                        %(tags)s::jsonb, %(source_platforms)s::jsonb,
                        %(ticket_price)s, %(visit_duration_min)s, %(guide_text)s, %(is_indoor)s,
                        %(avg_cost)s, %(rating)s, %(open_hours)s,
                        %(nearest_subway)s, %(subway_dist_m)s,
                        %(address)s, ST_SetSRID(ST_MakePoint(%(lng)s, %(lat)s), 4326)
                    )
                    ON CONFLICT (amap_poi_id) DO UPDATE SET
                        name = EXCLUDED.name,
                        category = EXCLUDED.category,
                        zone_code = EXCLUDED.zone_code,
                        tags = EXCLUDED.tags,
                        source_platforms = EXCLUDED.source_platforms,
                        ticket_price = EXCLUDED.ticket_price,
                        visit_duration_min = EXCLUDED.visit_duration_min,
                        guide_text = EXCLUDED.guide_text,
                        is_indoor = EXCLUDED.is_indoor,
                        avg_cost = EXCLUDED.avg_cost,
                        rating = EXCLUDED.rating,
                        open_hours = EXCLUDED.open_hours,
                        nearest_subway = EXCLUDED.nearest_subway,
                        subway_dist_m = EXCLUDED.subway_dist_m,
                        address = EXCLUDED.address,
                        geom = EXCLUDED.geom,
                        updated_at = NOW();
                    """,
                    {
                        **poi,
                        "tags": json.dumps(poi["tags"], ensure_ascii=False),
                        "source_platforms": json.dumps(poi["source_platforms"], ensure_ascii=False),
                    },
                )

            for tpl in templates:
                cur.execute(
                    """
                    INSERT INTO guide_templates (title, days_count, target_audience, template_text, poi_ids_json)
                    VALUES (%(title)s, %(days_count)s, %(target_audience)s, %(template_text)s, %(poi_ids_json)s::jsonb)
                    ON CONFLICT (title) DO UPDATE SET
                        days_count = EXCLUDED.days_count,
                        target_audience = EXCLUDED.target_audience,
                        template_text = EXCLUDED.template_text,
                        poi_ids_json = EXCLUDED.poi_ids_json;
                    """,
                    {
                        **tpl,
                        "poi_ids_json": json.dumps(tpl["poi_ids_json"], ensure_ascii=False),
                    },
                )
        conn.commit()
        print(
            f"[OK] 成功写入 {len(selected)} 条武汉空间节点与 {len(templates)} 条攻略模板。"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--poi-id", action="append", help="只导入指定点位，允许重复传参")
    args = parser.parse_args()
    seed_wuhan_data(set(args.poi_id) if args.poi_id else None)
