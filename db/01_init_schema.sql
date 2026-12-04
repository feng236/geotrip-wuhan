-- =====================================================================
-- 「智迹·武汉（GeoTrip-Wuhan）」PostgreSQL 16 + PostGIS 3.4 建表脚本
-- =====================================================================

-- 启用 PostGIS 空间扩展
CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. 用户表
CREATE TABLE IF NOT EXISTS users (
    id              BIGSERIAL PRIMARY KEY,
    username        VARCHAR(64)  NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    nickname        VARCHAR(64)  NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 2. 武汉三镇与功能片区边界表（空间多边形表）
CREATE TABLE IF NOT EXISTS wuhan_zones (
    id              SERIAL PRIMARY KEY,
    zone_code       VARCHAR(32)  NOT NULL UNIQUE, -- WUCHANG/HANKOU/HANYANG/EAST_LAKE/OPTICS_VALLEY
    zone_name       VARCHAR(64)  NOT NULL,
    river_bank      VARCHAR(16)  NOT NULL,        -- SOUTH_EAST / NORTH_WEST / WEST
    geom            GEOMETRY(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wuhan_zones_geom ON wuhan_zones USING GIST (geom);

-- 3. 武汉本地 POI 空间底账与高德缓存表
CREATE TABLE IF NOT EXISTS wuhan_pois (
    id              BIGSERIAL PRIMARY KEY,
    amap_poi_id     VARCHAR(64)  UNIQUE,
    name            VARCHAR(128) NOT NULL,
    category        VARCHAR(32)  NOT NULL,        -- SCENIC/FOOD/BREAKFAST/HOTEL/SUBWAY/FERRY
    zone_code       VARCHAR(32)  NOT NULL DEFAULT '',
    tags            JSONB        NOT NULL DEFAULT '[]'::jsonb,
    is_indoor       BOOLEAN      NOT NULL DEFAULT FALSE,
    avg_cost        NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    rating          NUMERIC(3,1) NOT NULL DEFAULT 4.5,
    open_hours      VARCHAR(64)  NOT NULL DEFAULT '',
    nearest_subway  VARCHAR(64)  NOT NULL DEFAULT '',
    subway_dist_m   INTEGER      NOT NULL DEFAULT 9999,
    address         VARCHAR(255) NOT NULL DEFAULT '',
    geom            GEOMETRY(Point, 4326) NOT NULL,
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_geom     ON wuhan_pois USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_category ON wuhan_pois (category);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_zone     ON wuhan_pois (zone_code);
CREATE INDEX IF NOT EXISTS idx_wuhan_pois_tags     ON wuhan_pois USING GIN (tags);

-- 4. 行程主表
CREATE TABLE IF NOT EXISTS trips (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title            VARCHAR(128)  NOT NULL,
    city             VARCHAR(32)   NOT NULL DEFAULT '武汉',
    days_count       INTEGER       NOT NULL CHECK (days_count BETWEEN 1 AND 7),
    total_budget     NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    estimated_cost   NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    preferences_json JSONB         NOT NULL DEFAULT '{}'::jsonb,
    metrics_json     JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_trips_user_id ON trips (user_id);

-- 5. 行程节点表
CREATE TABLE IF NOT EXISTS trip_nodes (
    id                  BIGSERIAL PRIMARY KEY,
    trip_id             BIGINT        NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    day_index           INTEGER       NOT NULL CHECK (day_index >= 1),
    sort_order          INTEGER       NOT NULL CHECK (sort_order >= 1),
    node_type           VARCHAR(24)   NOT NULL,     -- SCENIC/FOOD/HOTEL/TRANSPORT
    meal_slot           VARCHAR(24)   NOT NULL DEFAULT 'NONE', -- NONE/BREAKFAST/LUNCH/DINNER
    poi_id              VARCHAR(64)   NOT NULL DEFAULT '',
    name                VARCHAR(128)  NOT NULL,
    zone_code           VARCHAR(32)   NOT NULL DEFAULT '',
    address             VARCHAR(255)  NOT NULL DEFAULT '',
    lng                 NUMERIC(10,6) NOT NULL,    -- GCJ-02 经度
    lat                 NUMERIC(10,6) NOT NULL,    -- GCJ-02 纬度
    start_time          VARCHAR(16)   NOT NULL DEFAULT '09:00',
    duration_min        INTEGER       NOT NULL DEFAULT 90,
    estimated_cost      NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    booking_status      SMALLINT      NOT NULL DEFAULT 0,      -- 0 未订 / 1 已订
    nav_uri             VARCHAR(512)  NOT NULL DEFAULT '',
    booking_links_json  JSONB         NOT NULL DEFAULT '[]'::jsonb,
    next_route_json     JSONB         NOT NULL DEFAULT '{}'::jsonb,
    notes               TEXT          NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_trip_nodes_trip_day ON trip_nodes (trip_id, day_index, sort_order);

-- 6. 心愿地点池表
CREATE TABLE IF NOT EXISTS wish_pool (
    id              BIGSERIAL PRIMARY KEY,
    trip_id         BIGINT        NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    poi_id          VARCHAR(64)   NOT NULL DEFAULT '',
    name            VARCHAR(128)  NOT NULL,
    node_type       VARCHAR(24)   NOT NULL DEFAULT 'SCENIC',
    zone_code       VARCHAR(32)   NOT NULL DEFAULT '',
    lng             NUMERIC(10,6) NOT NULL,
    lat             NUMERIC(10,6) NOT NULL,
    source          VARCHAR(24)   NOT NULL DEFAULT 'MANUAL',   -- MANUAL / AI_EXTRACT
    is_scheduled    BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_wish_pool_trip_id ON wish_pool (trip_id);

-- 7. 智能体对话记忆表
CREATE TABLE IF NOT EXISTS agent_messages (
    id                  BIGSERIAL PRIMARY KEY,
    trip_id             BIGINT      NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    role                VARCHAR(16) NOT NULL,      -- user / assistant / tool
    content             TEXT        NOT NULL,
    tool_trace_json     JSONB       NOT NULL DEFAULT '[]'::jsonb,
    map_actions_json    JSONB       NOT NULL DEFAULT '[]'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_agent_messages_trip_id ON agent_messages (trip_id, created_at);
