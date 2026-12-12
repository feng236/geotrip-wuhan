"""武汉 PostGIS 空间查询与离线片区判定服务（成员 A 负责）."""

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback


async def detect_zone_postgis(
    db: AsyncSession, lng: float, lat: float
) -> Tuple[str, str]:
    """SQL 1：利用 PostGIS ST_Contains 判断 POI 所属武汉三镇片区与江岸分组."""
    sql = text(
        """
        SELECT zone_code, river_bank
        FROM wuhan_zones
        WHERE ST_Contains(geom, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326))
        LIMIT 1
        """
    )
    row = (await db.execute(sql, {"lng": lng, "lat": lat})).first()
    if row:
        return row.zone_code, row.river_bank
    return infer_wuhan_zone_fallback(lng, lat)


async def find_nearby_food_postgis(
    db: AsyncSession,
    anchor_lng: float,
    anchor_lat: float,
    meal_slot: str = "LUNCH",
    radius_m: int = 1000,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """SQL 2：1 km 缓冲区时段感知（过早/正餐）综合评分排序查询."""
    sql = text(
        """
        SELECT
            id, amap_poi_id, name, address, avg_cost, rating, tags, zone_code,
            ST_X(geom) AS lng, ST_Y(geom) AS lat,
            ROUND(ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography
            )) AS dist_m,
            (rating * 2.0 - ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography
            ) / 500.0) AS rec_score
        FROM wuhan_pois
        WHERE category IN ('FOOD', 'BREAKFAST')
          AND (:meal_slot != 'BREAKFAST' OR tags ? '过早' OR category = 'BREAKFAST')
          AND ST_DWithin(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography,
                :radius_m
              )
        ORDER BY rec_score DESC
        LIMIT :limit
        """
    )
    rows = (
        await db.execute(
            sql,
            {
                "anchor_lng": anchor_lng,
                "anchor_lat": anchor_lat,
                "meal_slot": meal_slot,
                "radius_m": radius_m,
                "limit": limit,
            },
        )
    ).mappings()
    return [dict(r) for r in rows]


async def find_nearby_by_category_postgis(
    db: AsyncSession,
    anchor_lng: float,
    anchor_lat: float,
    categories: List[str],
    radius_m: int = 1000,
    limit: int = 5,
    *,
    distance_first: bool = False,
) -> List[Dict[str, Any]]:
    """SQL 2b：按类目检索周边种子 POI（高德不可用时的回落数据源）.

    与 SQL 2 的区别：不区分过早/正餐，按评分优先 + 距离次之排序，
    用于酒店、景点等非餐饮类目的周边检索降级。
    """
    sql = text(
        """
        SELECT
            id, amap_poi_id, name, address, avg_cost, rating, zone_code, category, is_indoor,
            ST_X(geom) AS lng, ST_Y(geom) AS lat,
            ROUND(ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography
            )) AS dist_m
        FROM wuhan_pois
        WHERE category = ANY(:categories)
          AND ST_DWithin(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography,
                :radius_m
              )
        ORDER BY CASE WHEN :distance_first THEN 0 ELSE COALESCE(rating, 0) END DESC, dist_m ASC, id ASC
        LIMIT :limit
        """
    )
    rows = (
        await db.execute(
            sql,
            {
                "anchor_lng": anchor_lng,
                "anchor_lat": anchor_lat,
                "categories": categories,
                "radius_m": radius_m,
                "limit": limit,
                "distance_first": distance_first,
            },
        )
    ).mappings()
    return [dict(r) for r in rows]


async def find_centroid_hotels_postgis(
    db: AsyncSession,
    trip_id: int,
    max_hotel_price: float = 500.0,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """SQL 3：计算多日景点地理重心（ST_Centroid）并筛选距地铁 <= 600m 的酒店."""
    sql = text(
        """
        WITH centroid AS (
            SELECT ST_Centroid(ST_Collect(
                ST_SetSRID(ST_MakePoint(lng, lat), 4326)
            )) AS center_geom
            FROM trip_nodes
            WHERE trip_id = :trip_id AND node_type = 'SCENIC'
        )
        SELECT
            p.amap_poi_id, p.name, p.zone_code, p.address,
            p.avg_cost, p.rating, p.nearest_subway, p.subway_dist_m,
            ST_X(p.geom) AS lng, ST_Y(p.geom) AS lat,
            ROUND(ST_Distance(p.geom::geography, c.center_geom::geography)) AS dist_to_center_m
        FROM wuhan_pois p, centroid c
        WHERE p.category = 'HOTEL'
          AND p.subway_dist_m <= 600
          AND p.avg_cost <= :max_hotel_price
          AND c.center_geom IS NOT NULL
          AND ST_DWithin(p.geom::geography, c.center_geom::geography, 5000)
        ORDER BY dist_to_center_m ASC, p.rating DESC
        LIMIT :limit
        """
    )
    rows = (
        await db.execute(
            sql,
            {"trip_id": trip_id, "max_hotel_price": max_hotel_price, "limit": limit},
        )
    ).mappings()
    return [dict(r) for r in rows]


async def find_indoor_replacement_postgis(
    db: AsyncSession,
    orig_lng: float,
    orig_lat: float,
    target_zone: str,
    exclude_poi_ids: Optional[List[str]] = None,
    limit: int = 3,
) -> List[Dict[str, Any]]:
    """SQL 4：雨天同片区室内替补点 K 最近邻查询（走 GIST `<->` 运算符）."""
    sql = text(
        """
        SELECT amap_poi_id, name, zone_code, address, avg_cost, rating,
               ST_X(geom) AS lng, ST_Y(geom) AS lat
        FROM wuhan_pois
        WHERE category = 'SCENIC'
          AND is_indoor = TRUE
          AND zone_code = :target_zone
          AND NOT (amap_poi_id = ANY(:exclude_poi_ids))
        ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:orig_lng, :orig_lat), 4326)
        LIMIT :limit
        """
    )
    rows = (
        await db.execute(
            sql,
            {
                "orig_lng": orig_lng,
                "orig_lat": orig_lat,
                "target_zone": target_zone,
                "exclude_poi_ids": exclude_poi_ids or [],
                "limit": limit,
            },
        )
    ).mappings()
    return [dict(r) for r in rows]
