-- =====================================================================
-- 「智迹·武汉（GeoTrip-Wuhan）」PostgreSQL 16 + PostGIS 3.4 建表脚本（6 张表）
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. 用户表
CREATE TABLE IF NOT EXISTS users (
    id              BIGSERIAL PRIMARY KEY,
    username        VARCHAR(64)  NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    nickname        VARCHAR(64)  NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 2. 武汉三镇与功能片区边界表（支撑内置矢量底图与防跨江判定）
CREATE TABLE IF NOT EXISTS wuhan_zones (
    id              SERIAL PRIMARY KEY,
    zone_code       VARCHAR(32)  NOT NULL UNIQUE,
    zone_name       VARCHAR(64)  NOT NULL,
    river_bank      VARCHAR(16)  NOT NULL,
    geom            GEOMETRY(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wuhan_zones_geom ON wuhan_zones USING GIST (geom);

-- 3. 武汉景点/餐饮/酒店空间节点表（地理位置 + 门票费 + 游览时长 + 攻略建议文字）
CREATE TABLE IF NOT EXISTS wuhan_pois (
    id                  BIGSERIAL PRIMARY KEY,
    amap_poi_id         VARCHAR(64)   UNIQUE,
    name                VARCHAR(128)  NOT NULL,
    category            VARCHAR(32)   NOT NULL,
    zone_code           VARCHAR(32)   NOT NULL DEFAULT '',
    tags                JSONB         NOT NULL DEFAULT '[]'::jsonb,
    source_platforms    JSONB         NOT NULL DEFAULT '["高德"]'::jsonb,
    ticket_price        NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    visit_duration_min  INTEGER       NOT NULL DEFAULT 90,
    guide_text          TEXT          NOT NULL DEFAULT '',
    avg_cost            NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    rating              NUMERIC(3,1)  NOT NULL DEFAULT 4.5,
    is_indoor           BOOLEAN       NOT NULL DEFAULT FALSE,
    open_hours          VARCHAR(64)   NOT NULL DEFAULT '',
    nearest_subway      VARCHAR(64)   NOT NULL DEFAULT '',
    subway_dist_m       INTEGER       NOT NULL DEFAULT 9999,
    address             VARCHAR(255)  NOT NULL DEFAULT '',
    geom                GEOMETRY(Point, 4326) NOT NULL,
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_geom     ON wuhan_pois USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_category ON wuhan_pois (category);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_zone     ON wuhan_pois (zone_code);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_tags     ON wuhan_pois USING GIN (tags);

-- 4. 武汉攻略模板表
CREATE TABLE IF NOT EXISTS guide_templates (
    id              SERIAL PRIMARY KEY,
    title           VARCHAR(128) NOT NULL UNIQUE,
    days_count      INTEGER      NOT NULL DEFAULT 3,
    target_audience VARCHAR(64)  NOT NULL DEFAULT '通用',
    template_text   TEXT         NOT NULL,
    poi_ids_json    JSONB        NOT NULL DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 5. 行程主表（含攻略全文与保存的内置矢量成图 SVG）
CREATE TABLE IF NOT EXISTS trips (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title            VARCHAR(128)  NOT NULL,
    city             VARCHAR(32)   NOT NULL DEFAULT '武汉',
    days_count       INTEGER       NOT NULL CHECK (days_count BETWEEN 1 AND 7),
    plan_mode        VARCHAR(32)   NOT NULL DEFAULT 'spatial_algo',
    total_budget     NUMERIC(10,2) NOT NULL DEFAULT 2000.00,
    estimated_cost   NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    summary_text     TEXT          NOT NULL DEFAULT '',
    metrics_json     JSONB         NOT NULL DEFAULT '{}'::jsonb,
    saved_map_svg    TEXT          NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_trips_user_id ON trips (user_id);

-- 6. 行程节点表
CREATE TABLE IF NOT EXISTS trip_nodes (
    id                  BIGSERIAL PRIMARY KEY,
    trip_id             BIGINT        NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    day_index           INTEGER       NOT NULL,
    sort_order          INTEGER       NOT NULL,
    node_type           VARCHAR(24)   NOT NULL,
    meal_slot           VARCHAR(24)   NOT NULL DEFAULT 'NONE',
    poi_id              VARCHAR(64)   NOT NULL DEFAULT '',
    name                VARCHAR(128)  NOT NULL,
    zone_code           VARCHAR(32)   NOT NULL DEFAULT '',
    address             VARCHAR(255)  NOT NULL DEFAULT '',
    lng                 NUMERIC(10,6) NOT NULL,
    lat                 NUMERIC(10,6) NOT NULL,
    start_time          VARCHAR(16)   NOT NULL DEFAULT '09:00',
    visit_duration_min  INTEGER       NOT NULL DEFAULT 90,
    ticket_price        NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    estimated_cost      NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    guide_text          TEXT          NOT NULL DEFAULT '',
    nav_uri             VARCHAR(512)  NOT NULL DEFAULT '',
    booking_links_json  JSONB         NOT NULL DEFAULT '[]'::jsonb,
    next_route_json     JSONB         NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_trip_nodes_trip_day ON trip_nodes (trip_id, day_index, sort_order);
