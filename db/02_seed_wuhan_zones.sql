-- =====================================================================
-- 武汉五大片区（两江三镇）简化空间边界种子数据（GCJ-02 基准）
-- 说明：本脚本用于快速初始化 wuhan_zones 表支撑 ST_Contains 与跨江判定；
--       成员 A 后续可将阿里云 DataV / 纠偏后的精细行政边界替换此处几何。
-- =====================================================================

INSERT INTO wuhan_zones (zone_code, zone_name, river_bank, geom)
VALUES
(
    'WUCHANG',
    '武昌古城与高校片区',
    'SOUTH_EAST',
    ST_Multi(ST_GeomFromText('POLYGON((114.288 30.505, 114.375 30.505, 114.375 30.585, 114.325 30.585, 114.288 30.555, 114.288 30.505))', 4326))
),
(
    'EAST_LAKE',
    '东湖生态风景区',
    'SOUTH_EAST',
    ST_Multi(ST_GeomFromText('POLYGON((114.376 30.530, 114.480 30.530, 114.480 30.610, 114.376 30.610, 114.376 30.530))', 4326))
),
(
    'OPTICS_VALLEY',
    '光谷片区',
    'SOUTH_EAST',
    ST_Multi(ST_GeomFromText('POLYGON((114.376 30.440, 114.520 30.440, 114.520 30.529, 114.376 30.529, 114.376 30.440))', 4326))
),
(
    'HANKOU',
    '汉口租界与江滩片区',
    'NORTH_WEST',
    ST_Multi(ST_GeomFromText('POLYGON((114.180 30.566, 114.295 30.566, 114.340 30.600, 114.340 30.680, 114.180 30.680, 114.180 30.566))', 4326))
),
(
    'HANYANG',
    '汉阳古城与知音片区',
    'WEST',
    ST_Multi(ST_GeomFromText('POLYGON((114.180 30.500, 114.282 30.500, 114.282 30.565, 114.180 30.565, 114.180 30.500))', 4326))
)
ON CONFLICT (zone_code) DO UPDATE
SET zone_name = EXCLUDED.zone_name,
    river_bank = EXCLUDED.river_bank,
    geom = EXCLUDED.geom;
