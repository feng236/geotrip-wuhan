# 「智迹·武汉（GeoTrip-Wuhan）」完整工程与工作设计书

## 锁定技术栈：Python (FastAPI) + PostgreSQL / PostGIS + Vue 3 + 高德 LBS + AI 智能体

> [!NOTE]
> **文档定位与关系**：上一份开题方案 [01_完整项目方案书.md](./01_完整项目方案书.md) 定义了系统的业务需求、接口契约与四人职责；本文档在团队确认采用 **1. 全 Python (FastAPI) 后端 + 2. PostgreSQL 16 / PostGIS 3.4 空间数据库** 后，进一步细化为**可直接指导建目录、写代码、跑 SQL、联调、做量化实验与写个人报告**的工程实施蓝图。

---

## 一、锁定技术栈、Monorepo 仓库架构与协作规范

### 1.1 依赖清单与版本基线

#### 1. Python 后端依赖（`backend/requirements.txt`）

```text
# Web 框架与 ASGI 服务器
fastapi==0.115.6
uvicorn[standard]==0.32.1
pydantic==2.10.3
pydantic-settings==2.6.1

# 异步数据库与 PostGIS 空间扩展
sqlalchemy[asyncio]==2.0.36
asyncpg==0.30.0
psycopg2-binary==2.9.10
geoalchemy2==0.15.2
shapely==2.0.6
alembic==1.14.0

# 认证与安全
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.19

# 异步 HTTP 与 AI 智能体编排
httpx==0.28.1
openai==1.57.0
langgraph==0.2.55

# 空间排程算法与矩阵计算
numpy==2.1.3
scikit-learn==1.5.2

# 计划表导出（Excel / PDF）
openpyxl==3.1.5
reportlab==4.2.5

# 测试与压测
pytest==8.3.4
pytest-asyncio==0.24.0
```

#### 2. 前端依赖（`frontend/package.json` 核心包）

```json
{
  "dependencies": {
    "vue": "^3.5.12",
    "vue-router": "^4.4.5",
    "pinia": "^2.2.6",
    "element-plus": "^2.8.8",
    "@element-plus/icons-vue": "^2.3.1",
    "axios": "^1.7.7",
    "@amap/amap-jsapi-loader": "^1.0.1",
    "vuedraggable": "^4.1.0",
    "echarts": "^5.5.1",
    "qrcode": "^1.5.4"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.1.4",
    "vite": "^5.4.11"
  }
}
```

### 1.2 Monorepo 仓库结构（按人员严格划界，杜绝合并冲突）

全组使用同一个 Git 仓库 `geotrip-wuhan/`，每位成员在自己专属目录内编码，只通过冻结的 Schema 与函数接口交互：

```text
geotrip-wuhan/
├── .env.example                       # 环境变量模板（禁止提交真实 .env）          [C]
├── README.md                          # 团队快速启动指南                         [C]
├── docker/                            # 容器化编排与网关目录                      [C]
│   ├── docker-compose.yml             # postgis + backend + frontend 三服务编排 [C]
│   ├── backend.Dockerfile             # 含中文字体与 Python 依赖构建脚本          [C]
│   ├── frontend.Dockerfile            # Vite 构建 + Nginx 静态托管               [C]
│   └── nginx.conf                     # 反代 /api/ 并关闭 SSE 缓冲               [C]
├── db/                                # 数据库建表与武汉空间底账 ETL               [A & C]
│   ├── 01_init_schema.sql             # 7 张表完整 DDL + PostGIS 索引           [A & C]
│   ├── 02_seed_wuhan_zones.sql        # 武汉三镇与功能区 GeoJSON 入库脚本         [A]
│   ├── 03_seed_wuhan_pois.py          # 武汉 300~500 核心 POI + 地铁采集入库     [A]
│   └── coord_transform.py             # WGS-84 与 GCJ-02 精确互转工具           [A]
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                    # FastAPI 入口、CORS、异常处理器、路由挂载    [C]
│   │   ├── config.py                  # Pydantic Settings 读取 .env 配置         [C]
│   │   ├── database.py                # AsyncEngine 与 AsyncSession 依赖注入     [C]
│   │   ├── exceptions.py              # 统一业务异常与错误码（40001/40101等）      [C]
│   │   ├── core/                      # 基础设施、鉴权、深链与导出                [C]
│   │   │   ├── security.py            # JWT 签发校验 + bcrypt 密码哈希           [C]
│   │   │   ├── deeplink.py            # 高德 URI + 携程/美团/去哪儿/12306 拼接    [C]
│   │   │   ├── exporter_excel.py      # OpenPyXL 3-Sheet Excel 生成器           [C]
│   │   │   └── exporter_pdf.py        # ReportLab 中文排版 PDF 生成器            [C]
│   │   ├── models/                    # SQLAlchemy + GeoAlchemy2 ORM 实体       [A & C]
│   │   │   ├── user.py                # users                                  [C]
│   │   │   ├── spatial.py             # wuhan_zones, wuhan_pois                [A]
│   │   │   ├── trip.py                # trips, trip_nodes, wish_pool           [C]
│   │   │   └── agent.py               # agent_messages                         [B]
│   │   ├── schemas/                   # 全接口请求与响应 Pydantic 模型            [C 牵头定义]
│   │   │   ├── common.py              # ApiResponse[T] 统一包装                 [C]
│   │   │   ├── auth.py
│   │   │   ├── trip.py
│   │   │   ├── spatial.py
│   │   │   └── agent.py
│   │   ├── routers/                   # 路由层：按业务分文件，各自维护无冲突         [A/B/C]
│   │   │   ├── auth.py                # /api/auth/*                            [C]
│   │   │   ├── trips.py               # /api/trips/* 及 export                   [C]
│   │   │   ├── spatial.py             # /api/spatial/*                         [A]
│   │   │   └── agent.py               # /api/ai/*（含 SSE）                     [B]
│   │   ├── spatial_engine/            # 模块 A 核心领地：空间算法与高德 LBS 代理    [A]
│   │   │   ├── amap_client.py         # 高德异步客户端 + 令牌桶限流 + 二级缓存     [A]
│   │   │   ├── zone_service.py        # PostGIS 片区归属、重心酒店、室内替补查询   [A]
│   │   │   ├── scheduler.py           # 防跨江约束聚类 + 单日 TSP（2-Opt）        [A]
│   │   │   ├── recommender.py         # 时段感知（过早/午/晚）1km 餐饮挂载        [A]
│   │   │   └── metrics.py             # 优化前后里程、耗时、跨江次数对比计算器      [A]
│   │   └── agent_service/             # 模块 B 核心领地：AI 智能体与游记抽取        [B]
│   │       ├── llm_client.py          # OpenAI 协议异步客户端 + JSON 重试降级     [B]
│   │       ├── tools.py               # 7 个标准 Tool 的定义与执行分发            [B]
│   │       ├── graph.py               # 智能体多轮状态流转与局部修改路由器         [B]
│   │       ├── travelogue_extractor.py# 游记抽地名 + 武汉别名词典 + Grounding 校验 [B]
│   │       ├── sse_formatter.py       # SSE 5类事件流打包 + map_actions 构造器    [B]
│   │       └── prompts/               # 版本化提示词模板目录                     [B]
│   │           ├── system_agent.txt
│   │           └── extract_pois.txt
│   └── tests/                         # 各模块独立单元测试                        [A/B/C]
│       ├── test_spatial.py            #                                        [A]
│       ├── test_agent.py              #                                        [B]
│       └── test_core.py               #                                        [C]
├── frontend/                          # 模块 D 核心领地：Vue 3 WebGIS 前端         [D]
│   ├── package.json
│   ├── vite.config.js                 # 本地开发代理 /api 到 localhost:8000       [D]
│   └── src/
│       ├── api/                       # Axios 实例 + JWT 拦截器 + SSE fetch 封装  [D]
│       ├── stores/                    # Pinia：tripStore, mapStore, authStore   [D]
│       ├── components/
│       │   ├── map/                   # 高德 JS 2.0 容器、分日轨迹、专题图层开关  [D]
│       │   ├── timeline/              # 左侧可拖拽时间轴卡片、心愿地点池、搜点框  [D]
│       │   ├── chat/                  # AI 对话栏、SSE 思考链折叠卡、游记导入弹窗  [D]
│       │   └── budget/                # ECharts 预算看板、扫码导航、导出按钮组     [D]
│       └── views/                     # LoginView.vue, WorkspaceView.vue         [D]
└── experiments/                       # 个人报告专属定量实验脚本与评测集           [A/B/C]
    ├── datasets/                      # 10组武汉用例、15篇小红书游记、30条对话集    [A & B]
    ├── exp_a_routing_benchmark.py     # 成员 A：三镇防跨江算法 vs 基线对比实验      [A]
    ├── exp_b_travelogue_eval.py       # 成员 B：游记 F1 与智能体工具准确率评测      [B]
    └── exp_c_locustfile.py            # 成员 C：Locust 并发接口压测脚本           [C]
```

### 1.3 Git 分支协作与 `.env.example` 配置规范

- **分支策略**：
  - `main`：稳定演示分支（仅合入通过联调测试的代码）；
  - `dev`：日常集成联调分支；
  - 4 条个人开发分支：`feat/a-spatial`、`feat/b-agent`、`feat/c-core-infra`、`feat/d-frontend`，每次提交采用规范前缀（`feat(spatial): ...` / `fix(agent): ...`），每天下班前拉取 `dev` 更新契约，每周联调前通过 Pull Request 合并。

- **环境变量模板（`.env.example`）**：

```ini
# === 数据库配置（PostgreSQL + PostGIS） ===
POSTGRES_DB=geotrip_wuhan
POSTGRES_USER=geotrip
POSTGRES_PASSWORD=change_me_strong_password
DATABASE_URL=postgresql+asyncpg://geotrip:change_me_strong_password@localhost:5432/geotrip_wuhan

# === JWT 鉴权 ===
JWT_SECRET_KEY=replace_with_64_char_random_hex_string
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# === 高德地图双密钥 ===
AMAP_WEB_SERVICE_KEY=your_amap_web_service_key
AMAP_QPS_LIMIT=3
VITE_AMAP_JS_KEY=your_amap_js_api_key
VITE_AMAP_SECURITY_CODE=your_amap_js_security_code

# === 大模型 API（兼容 OpenAI 协议） ===
LLM_API_KEY=your_deepseek_or_qwen_api_key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL_NAME=deepseek-chat
LLM_TIMEOUT_SECONDS=25
```

---

## 二、PostgreSQL 16 + PostGIS 3.4 完整数据库与空间查询设计

### 2.1 可直接执行的 PostGIS 建表 DDL (`db/01_init_schema.sql`)

```sql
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
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           VARCHAR(128) NOT NULL,
    city            VARCHAR(32)  NOT NULL DEFAULT '武汉',
    days_count      INTEGER      NOT NULL CHECK (days_count BETWEEN 1 AND 7),
    total_budget    NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    estimated_cost  NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    preferences_json JSONB       NOT NULL DEFAULT '{}'::jsonb,
    metrics_json    JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_trips_user_id ON trips (user_id);

-- 5. 行程节点表
CREATE TABLE IF NOT EXISTS trip_nodes (
    id                  BIGSERIAL PRIMARY KEY,
    trip_id             BIGINT       NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    day_index           INTEGER      NOT NULL CHECK (day_index >= 1),
    sort_order          INTEGER      NOT NULL CHECK (sort_order >= 1),
    node_type           VARCHAR(24)  NOT NULL,     -- SCENIC/FOOD/HOTEL/TRANSPORT
    meal_slot           VARCHAR(24)  NOT NULL DEFAULT 'NONE', -- NONE/BREAKFAST/LUNCH/DINNER
    poi_id              VARCHAR(64)  NOT NULL DEFAULT '',
    name                VARCHAR(128) NOT NULL,
    zone_code           VARCHAR(32)  NOT NULL DEFAULT '',
    address             VARCHAR(255) NOT NULL DEFAULT '',
    lng                 NUMERIC(10,6) NOT NULL,    -- GCJ-02 经度
    lat                 NUMERIC(10,6) NOT NULL,    -- GCJ-02 纬度
    start_time          VARCHAR(16)  NOT NULL DEFAULT '09:00',
    duration_min        INTEGER      NOT NULL DEFAULT 90,
    estimated_cost      NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    booking_status      SMALLINT     NOT NULL DEFAULT 0,      -- 0 未订 / 1 已订
    nav_uri             VARCHAR(512) NOT NULL DEFAULT '',
    booking_links_json  JSONB        NOT NULL DEFAULT '[]'::jsonb,
    next_route_json     JSONB        NOT NULL DEFAULT '{}'::jsonb,
    notes               TEXT         NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_trip_nodes_trip_day ON trip_nodes (trip_id, day_index, sort_order);

-- 6. 心愿地点池表
CREATE TABLE IF NOT EXISTS wish_pool (
    id              BIGSERIAL PRIMARY KEY,
    trip_id         BIGINT       NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    poi_id          VARCHAR(64)  NOT NULL DEFAULT '',
    name            VARCHAR(128) NOT NULL,
    node_type       VARCHAR(24)  NOT NULL DEFAULT 'SCENIC',
    zone_code       VARCHAR(32)  NOT NULL DEFAULT '',
    lng             NUMERIC(10,6) NOT NULL,
    lat             NUMERIC(10,6) NOT NULL,
    source          VARCHAR(24)  NOT NULL DEFAULT 'MANUAL',   -- MANUAL / AI_EXTRACT
    is_scheduled    BOOLEAN      NOT NULL DEFAULT FALSE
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
```

### 2.2 四个核心 PostGIS 空间 SQL 查询模板

> [!TIP]
> 以下四条空间 SQL 直接支撑成员 A 的核心业务，使用 `::geography` 类型转换可精确按**椭球面米（m）**进行缓冲与距离度量，无需手工换算投影坐标系。

1. **SQL 1：判断任一 POI 所属武汉三镇片区与江岸分组**
```sql
SELECT zone_code, zone_name, river_bank
FROM wuhan_zones
WHERE ST_Contains(geom, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326))
LIMIT 1;
```

2. **SQL 2：1 km 缓冲区时段感知“过早”或正餐综合打分检索**
```sql
SELECT
    id, amap_poi_id, name, address, avg_cost, rating, tags,
    ST_X(geom) AS lng, ST_Y(geom) AS lat,
    ROUND(ST_Distance(
        geom::geography,
        ST_SetSRID(ST_MakePoint(:anchor_lng, :anchor_lat), 4326)::geography
    )) AS dist_m,
    -- 综合推荐分：高评分 + 距离越近分越高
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
LIMIT 5;
```

3. **SQL 3：计算多日景点地理重心并筛选距地铁 ≤ 600 m 酒店**
```sql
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
  AND ST_DWithin(p.geom::geography, c.center_geom::geography, 4000)
ORDER BY dist_to_center_m ASC, p.rating DESC
LIMIT 5;
```

4. **SQL 4：雨天同片区室内替补点 K 最近邻（走 GIST 索引 `<->` 运算符）**
```sql
SELECT amap_poi_id, name, zone_code, address, avg_cost, rating,
       ST_X(geom) AS lng, ST_Y(geom) AS lat
FROM wuhan_pois
WHERE category = 'SCENIC'
  AND is_indoor = TRUE
  AND zone_code = :target_zone
  AND amap_poi_id != ALL(:exclude_poi_ids)
ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:orig_lng, :orig_lat), 4326)
LIMIT 3;
```

### 2.3 武汉空间底账 ETL 采集方案 (`db/03_seed_wuhan_pois.py`)

| 数据图层 | 数据来源与量级 | 坐标清洗与空间预处理 |
|---|---|---|
| `wuhan_zones`（5 个片区） | 从阿里云 DataV / OSM 提取武汉各区县边界，合并归类为 `WUCHANG`（武昌/洪山）、`HANKOU`（江岸/江汉/硚口）、`HANYANG`（汉阳）、`EAST_LAKE`（东湖生态风景区）、`OPTICS_VALLEY`（东湖高新） | 若来源于 WGS-84，脚本 `coord_transform.py` 自动遍历环顶点执行 `wgs84_to_gcj02` 纠偏后入库。 |
| `wuhan_pois`（景区、过早、室内、酒店） | 成员 A 调用高德文本搜索 API 分页抓取约 350 条（A级景区、博物馆、江滩、过早街区/老字号、各价位酒店）+ 人工标定 `is_indoor` 与“过早/赏樱”标签 | 全量通过 `ST_Contains` 写入 `zone_code`；批量匹配最近地铁站写入 `nearest_subway` 与 `subway_dist_m`；过滤掉不在武汉市域包络框（经度 `113.7~115.1`，纬度 `29.9~31.4`）的异常脏点。 |
| `SUBWAY` 站点（约 250 站） | 高德地铁 POI 检索武汉地铁 1/2/3/4/5/6/7/8/11 号线核心站点 | 仅作空间距离参照及前端专题图层展示，不混入景点聚类。 |

---

## 三、四大核心模块工程级详细设计

### 3.1 模块 A：武汉空间排程与高德 LBS 引擎（`backend/app/spatial_engine/`）

#### 1. 高德异步代理与三级防限流保护 (`amap_client.py`)
- 使用单实例 `httpx.AsyncClient(timeout=8.0)` 复用连接池；
- 引入基于 `asyncio.Semaphore` + 时间窗口的令牌桶限流器，严格控制向高德发起请求速率 $\le 3$ QPS，避免触发 `CUQPS_HAS_EXCEEDED_THE_LIMIT`；
- **二级查询缓存**：路径与距离矩阵优先查内存 `OrderedDict` LRU 缓存（按起终点经纬度保留 4 位小数做 Key），POI 查询优先查本地 `wuhan_pois`，未命中再穿透高德并将结果异步回填入库；
- **降级兜底**：当高德 API 返回错误或网络超时，自动切换到 PostGIS 球面距离 + 城市平均通行速度（步行 `4.5 km/h`、公交地铁 `24 km/h`、驾车 `32 km/h`）估算时间，保证核心链路不断。

#### 2. “两江三镇”防跨江聚类与单日 TSP 算法 (`scheduler.py`)

针对带规划点集 $P = \{p_1, p_2, \dots, p_n\}$ 与目标天数 $K$：

- **步骤 1（构建跨江惩罚相异度矩阵）**：对任意两点 $i, j$ 计算相异度：

$$
D_{ij} = d_{\text{road}}(i, j) + \lambda \cdot \mathbb{I}(\text{bank}_i \neq \text{bank}_j)
$$

其中 $d_{\text{road}}(i, j)$ 为两点高德真实路径里程（单位：km，降级时为测地线里程的 $1.35$ 倍），$\text{bank}_i \in \{\text{SOUTH\_EAST}, \text{NORTH\_WEST}, \text{WEST}\}$ 来自 `wuhan_zones.river_bank`，示性函数 $\mathbb{I}$ 在两点分属长江/汉江不同岸侧时取 $1$。默认跨江惩罚权重 $\lambda = 15.0\text{ km}$（若用户偏好“轮渡夜游”，则武昌中华路与汉口武汉关之间的 $\lambda$ 降至 $2.0$）。

- **步骤 2（带簇规模均衡的层次聚类分天）**：
  使用基于预计算相异度矩阵 $D$ 的 `AgglomerativeClustering(n_clusters=K, metric='precomputed', linkage='average')` 划分出 $K$ 天的候选簇。为避免出现某天 6 个景点、某天只有 1 个景点的失衡现象，后处理执行均衡微调：若某簇点数 $> \lceil n/K \rceil + 1$，将其边缘代价最小（同江岸优先）的点移入点数不足的邻近簇。

- **步骤 3（单日最短路径 TSP 求解）**：
  - 若单日景点数 $m \le 7$，直接对除去固定锚点（如早点起点）外的排列枚举（$m! \le 5040$ 次查表仅需 $< 5\text{ ms}$）求取全局精确最短路线；
  - 若 $m > 7$，采用**最近邻构造（Nearest Neighbor）+ 2-Opt 边交换局部搜索**求近似最优解。

- **步骤 4（算法对比指标采集 `metrics.py`）**：
  同时计算“按用户关键词原始顺序（或单纯按经纬度随机顺序）”作为基准 `naive` 方案，统计总里程、跨江次数及下降百分比，写入 `trips.metrics_json`。

#### 3. 时段感知吃住挂载 (`recommender.py`)
- 景点排定顺序后，从 `09:00` 起累加游览时长与高德通勤耗时，自动识别餐点窗口：
  - `07:30 - 09:00` 缺早餐时，围绕当日首站调用 SQL 2（`meal_slot='BREAKFAST'`）前插“过早”节点；
  - `11:30 - 13:30` 围绕上午结束节点挂载午餐节点；
  - `17:30 - 19:30` 围绕下午结束节点挂载晚餐节点；
- 最终调用 SQL 3 为整趟多日游推荐位于景点地理重心、且距地铁 $\le 600\text{ m}$ 的酒店。

---

### 3.2 模块 B：AI 智能体编排与游记知识抽取（`backend/app/agent_service/`）

#### 1. 智能体状态流转机 (`graph.py`)

```mermaid
stateDiagram-v2
    [*] --> ReceiveInput
    ReceiveInput --> RouteIntent: "加载历史对话与当前行程快照"

    RouteIntent --> FullPlanFlow: "新需求生成多日游"
    RouteIntent --> LocalModifyFlow: "多轮追问或局部替换"
    RouteIntent --> TravelogueFlow: "游记长文本抽地名"

    state FullPlanFlow {
        [*] --> CallWeatherAndSearch
        CallWeatherAndSearch --> RunSpatialScheduler: "POI 全部经高德/本地库校验"
        RunSpatialScheduler --> MountFoodAndHotel
    }

    state LocalModifyFlow {
        [*] --> IdentifyAffectedDay
        IdentifyAffectedDay --> ReplaceAndRecalcDay: "只替换目标节点并重算当日"
    }

    state TravelogueFlow {
        [*] --> ExtractEntities
        ExtractEntities --> AliasAndAmapVerify: "武汉简称映射 + 高德校准"
    }

    FullPlanFlow --> ValidateAndFallback
    LocalModifyFlow --> ValidateAndFallback
    TravelogueFlow --> ValidateAndFallback

    ValidateAndFallback --> EmitSSEAndMapActions: "Pydantic 校验通过"
    ValidateAndFallback --> GracefulFallback: "重试 1 次仍超时/异常"
    EmitSSEAndMapActions --> [*]
    GracefulFallback --> [*]
```

#### 2. 七个标准 Tool 的 Python 接口契约 (`tools.py`)

| Tool 名称 | 核心入参（Pydantic 强类型） | 内部调用服务 | 返回摘要与传递给模型的信息 |
|---|---|---|---|
| `get_wuhan_weather` | `days: int` | `amap_client.get_weather("420100")` | 未来几日天气现象、气温、是否有雨提醒 (`has_rain_alert`) |
| `search_wuhan_poi` | `keywords: list[str], tags: list[str]` | `zone_service` + `amap_client` | 校验后的真实 POI 列表（含 `poi_id`, `name`, `zone_code`, `lng`, `lat`, `is_indoor`） |
| `extract_and_verify_pois` | `raw_text: str` | `travelogue_extractor` | 去重与消歧后的武汉有效候选点清单及未匹配提示 |
| `cluster_and_schedule` | `poi_ids: list[str], days: int, avoid_cross_river: bool, mode: str` | `scheduler.plan_multi_day()` | 分天结果、折线、总距离及优化前后对比指标 |
| `recommend_nearby_food` | `anchor_lng: float, anchor_lat: float, meal_slot: str, keywords: list[str]` | `recommender` + SQL 2 | 1 km 内按综合分排序的前 3 家餐厅（带人均价与招牌提示） |
| `recommend_centroid_hotel` | `trip_id: int, max_price: float` | `zone_service` + SQL 3 | 重心附近距地铁 $\le 600\text{ m}$ 的前 3 家推荐酒店 |
| `replace_trip_node` | `trip_id: int, day_index: int, old_node_id: int, requirement: str` | `zone_service` (SQL 4) + `scheduler.recalc_day()` | 替换后的新节点信息、更新后的单日折线与受影响区域 `map_actions` |

#### 3. 防空间幻觉与游记别名消歧 (`travelogue_extractor.py`)
- **System Prompt 五条红线**：① 严禁编造任何未从工具返回体中出现的景点、店铺名与经纬度；② 必须优先调用 `get_wuhan_weather`，遇雨天主动建议或切换室内馆；③ 尊重武汉三镇地理分隔，除用户指定轮渡外必须开启 `avoid_cross_river=True`；④ 局部修改禁止覆盖未提及的天次；⑤ 最终向前端附带结构化 `map_actions`。
- **武汉高频别名预处理词典**：在送入高德精确检索前，先做实体标准化映射，显著提升游记抽取召回率：
  - `"省博"` $\rightarrow$ `"湖北省博物馆"`
  - `"武大"` $\rightarrow$ `"武汉大学"`
  - `"汉口江滩"` / `"江滩"` $\rightarrow$ `"汉口江滩公园"`
  - `"粮道街"` / `"赵师傅"` $\rightarrow$ `"天天红油赵师傅热干面(粮道街店)"`
  - `"山海关路"` $\rightarrow$ `"山海关路过早美食街"`
  - `"东湖"` $\rightarrow$ `"东湖生态旅游风景区(听涛景区)"`

---

### 3.3 模块 C：FastAPI 核心业务、聚合深链、导出与 Docker 编排

#### 1. 应用中间件与依赖设计 (`main.py`, `security.py`)
- **请求上下文中间件**：为每个请求注入唯一 `X-Request-ID`，打印耗时日志；统一捕获 `BizException` 返回 `{code, message, data: null, requestId}`。
- **JWT 鉴权依赖**：`get_current_user` 解析 `Authorization: Bearer <token>`，提取 `user_id`；所有 `/api/trips/*` 与 `/api/ai/*` 操作校验 `trip.user_id == current_user.id` 防止越权访问。

#### 2. 多平台 OTA 深链与高德 URI 拼接规范 (`core/deeplink.py`)

所有中文参数统一经 `urllib.parse.quote(text, safe="")` 转义，零商业签约即可稳定直达：

| 目标平台 | 适用节点类型 | Deep Link 拼接模板 |
|---|---|---|
| **高德标记/导航** | 全部节点 | `https://uri.amap.com/marker?position={lng},{lat}&name={q_name}&src=GeoTripWuhan` |
| **高德路线导航** | 交通切换 | `https://uri.amap.com/navigation?to={lng},{lat},{q_name}&mode={walk\|bus\|car}` |
| **美团搜索** | 景点 / 过早 / 餐厅 | `https://www.meituan.com/s/%E6%AD%A6%E6%B1%89+{q_name}` |
| **携程景点** | `SCENIC` | `https://you.ctrip.com/globalsearch/?keyword={q_name}` |
| **携程酒店** | `HOTEL` | `https://hotels.ctrip.com/hotels/list?keyword=%E6%AD%A6%E6%B1%89+{q_name}` |
| **12306 / 去哪儿** | 枢纽 / 联程 | `https://www.12306.cn/index/` / `https://touch.qunar.com/h5/flight/` |

#### 3. Excel 与 PDF 导出工程防坑 (`exporter_excel.py`, `exporter_pdf.py`)
- **Excel 导出**：利用 `openpyxl` 在内存中写入 `BytesIO` 流直接响应 `StreamingResponse`；设置列宽自适应、表头加粗浅蓝填充（`#E6F7FF`）、冻结首行、预订状态用条件格式文本（“已预订 / 未预订”）。
- **PDF 导出**：Linux Docker 容器默认无中文字体，`ReportLab` 会把中文渲染为黑方块！必须将开源字体 `NotoSansSC-Regular.ttf` 打包进 `backend/assets/fonts/`，在启动时调用 `pdfmetrics.registerFont(TTFont('NotoSC', ...))` 全局注册，保证跨平台中文零乱码。

#### 4. Docker Compose 与 Nginx 防 SSE 缓冲配置 (`docker/`)

```yaml
# docker/docker-compose.yml 核心拓扑
services:
  postgis:
    image: postgis/postgis:16-3.4
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ../db/01_init_schema.sql:/docker-entrypoint-initdb.d/01_init_schema.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      retries: 10

  backend:
    build:
      context: ..
      dockerfile: docker/backend.Dockerfile
    env_file: ../.env
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgis:5432/${POSTGRES_DB}
    depends_on:
      postgis:
        condition: service_healthy
    ports:
      - "8000:8000"

  frontend:
    build:
      context: ..
      dockerfile: docker/frontend.Dockerfile
    depends_on:
      - backend
    ports:
      - "80:80"
```

> [!CAUTION]
> **SSE 联调关键避坑（`docker/nginx.conf`）**：Nginx 默认开启 `proxy_buffering on`，会导致 `/api/ai/chat` 的流式思考卡片攒满缓冲区才一次性吐给浏览器！必须在 `/api/ai/` 路由段显式关闭缓冲与分块超时限制：
> ```nginx
> location /api/ {
>     proxy_pass http://backend:8000/api/;
>     proxy_http_version 1.1;
>     proxy_set_header Connection "";
>     proxy_buffering off;
>     proxy_cache off;
>     proxy_read_timeout 120s;
> }
> ```

---

### 3.4 模块 D：Vue 3 WebGIS 地图与前端双向状态机设计（`frontend/`）

#### 1. 界面分屏架构与组件树
- **顶部导航栏（56 px）**：行程选择器、总预算徽章（含算法节省里程提示标签，如“已减少 42.7% 绕路”）、预算看板弹窗按钮、导出 Excel/PDF 按钮。
- **左侧工作区（固定 430 px，可折叠）**：3 个标签页切换：
  1. `AI 规划助手`：快速需求模板胶囊（如“武汉3日带父母过早”“武大赏樱1日”）+ 对话消息流 + 折叠式思考链卡片（`thought`/`tool_call`/`tool_result`）；
  2. `每日行程表`：按天折叠面板 + `VueDraggable` 拖拽节点卡片（含交通模式下拉切换、预订勾选、一键导航二维码、OTA 外链）；
  3. `心愿地点池`：高德 `AutoComplete` 搜点框 + “粘贴游记抽取”按钮 + 候选点列表 + 一键“防跨江智能排程”。
- **右侧地图区（自适应剩余宽度）**：高德地图 JS API 2.0 画布 + 右上角“专题图层开关”（武汉三镇片区底色、1 km 餐饮缓冲区圆、武汉地铁站分布）。

#### 2. Pinia 双 Store 状态同步与竞态处理
- **`useTripStore`**：维护权威行程对象 `currentTrip`、活跃天 `activeDayIndex`、高亮节点 `selectedNodeId` 及局部重算请求版本号 `reorderSeq`。
  - **拖拽重算防抖与竞态保护**：拖拽结束先乐观更新 UI 顺序，300 ms 防抖后发送 `PUT /api/trips/{id}/nodes/reorder`，请求携带自增序号 `seq`；返回时若 `seq < latestSeq` 直接丢弃旧响应，保证折线永远对应最新操作。
- **`useMapStore`**：按天维护独立的 `AMap.OverlayGroup`（`dayOverlayGroups[dayIndex]`）与专题图层组。
  - **双向定位联动**：点击左侧节点卡片 $\rightarrow$ `mapStore.focusNode(node)` 平滑 `setZoomAndCenter(15, [lng, lat])` 并弹开信息窗体；点击地图 Marker $\rightarrow$ `tripStore.selectNode(nodeId)` 触发左侧卡片 `scrollIntoView({ behavior: 'smooth', block: 'center' })` 并高亮边框 2 秒。
  - **5 日固定配色规范**：Day 1 `#1890FF`（珞珈蓝）、Day 2 `#52C41A`（东湖绿）、Day 3 `#FA8C16`（热干面橙）、Day 4 `#722ED1`（黄鹤紫）、Day 5 `#EB2F96`（樱花粉）。

#### 3. `fetch` + `ReadableStream` SSE 客户端与 `map_actions` 执行器
浏览器原生 `EventSource` **不支持 `POST` 请求体与自定义 `Authorization` 请求头**。前端必须在 `src/api/sse.js` 中使用 `fetch` 流式读取响应体，按双换行 `\n\n` 切分帧，分别派发处理：
- 收到 `thought` / `tool_call` / `tool_result` $\rightarrow$ 追加进当前消息的折叠思考步骤列表；
- 收到 `text_delta` $\rightarrow$ 实时逐字拼接进 AI 气泡正文；
- 收到 `map_actions` $\rightarrow$ 调用 `mapStore.executeMapActions(actions)` 执行 `clear_layers`、`draw_day_route`、`draw_buffer`（绘制半透明 `AMap.Circle` 演示 1 km 缓冲）、`highlight_poi` 与 `fit_bounds`。

---

## 四、四周精细化工作排期（WBS）与全栈联调检查清单

### 4.1 8 阶段（每半周检查点）四人并行工作表

| 周期 | 检查节点 | 成员 A（空间/算法） | 成员 B（AI 智能体） | 成员 C（核心业务/部署） | 成员 D（WebGIS 前端） |
|---|---|---|---|---|---|
| **W1 前半** | 环境就绪 | 启动本地 PostGIS 容器，测试 `coord_transform.py` 精度 | 调试通 DeepSeek/Qwen SDK 与 JSON Mode | 初始化 Git Monorepo、`docker-compose.yml`、写完 `01_init_schema.sql` | 初始化 Vue 3 工程，配通高德 JS 2.0 密钥与武汉底图展示 |
| **W1 后半** | **契约冻结日** | 导入 `wuhan_zones` 与首版 300+ `wuhan_pois` 数据 | 锁定 7 个 Tool Schema 与游记抽取输出字段 | 在 Apifox 锁定 14 个接口、`schemas/*.py` 与错误码规范 | 搭好左右分屏骨架、Pinia Store 与 Mock 数据联调 |
| **W2 前半** | 核心编码 I | 完成 `amap_client` 限流缓存 + 4 个核心 PostGIS 查询 | 完成 7 个 Tool 分发层与 Prompt V1，接 Mock 空间返回 | 完成 JWT 鉴权、行程/心愿池 CRUD 接口与深链生成器 | 完成时间轴 `VueDraggable`、分日彩色轨迹与双向高亮 |
| **W2 后半** | **Mock 验收日** | 完成跨江惩罚聚类 + TSP 算法，跑通单元对比测试 | 完成游记别名消歧 + SSE 流式生成器与重试降级 | 完成 Excel 3-Sheet 与 PDF 中文字体导出并自测下载 | 完成 SSE 流式思考链卡片 + `map_actions` 解析与图层开关 |
| **W3 前半** | 核心集成联调 | 对接成员 B 的 Tool 调用与成员 D 的 `optimize-day` 联调 | 接入成员 A 真实工具跑通“一句话生成”与“雨天局部替换” | 组织前后端全链路接口贯通测试与权限拦截验证 | 对接真实 `/api/auth`、`/api/trips`、`/api/ai/chat` 与拖拽重算 |
| **W3 后半** | **全链路冻结日** | 调优跨江惩罚权重 $\lambda$ 与 1 km 过早推荐质量 | 修复长链路超时降级与 30 条指令鲁棒性边界问题 | 启动全套 Docker Compose（含 Nginx 反代）排查跨域与 SSE 缓冲 | 完善 ECharts 预算看板、扫码导航二维码弹窗与响应式细节 |
| **W4 前半** | 实验与压测 | 运行 `exp_a_routing_benchmark.py` 产出对比数据图表 | 运行 `exp_b_travelogue_eval.py` 产出 F1 与准确率报表 | 运行 `exp_c_locustfile.py` 并发压测并收集 P95 指标与排错日志 | 采集前端重绘耗时、拖拽重算延迟测试与多分辨率截图 |
| **W4 后半** | 封版与答辩 | 撰写 A 个人报告 + 准备演示快照兜底 | 撰写 B 个人报告 + 沉淀 Prompt 文档 | 撰写 C 个人报告 + 统筹小组公共报告与 Docker 一键脚本 | 撰写 D 个人报告 + 录制完整答辩高清演示视频与 PPT |

### 4.2 全栈联调 12 项必测 Checklist

| 编号 | 测试项 | 涉及成员 | 预期验证结果 |
|---|---|---|---|
| 1 | PostGIS 空间索引验证 | A, C | 执行 `EXPLAIN ANALYZE` 运行 SQL 2 与 SQL 4，确认查询计划走 `Index Scan using idx_wuhan_pois_geom` |
| 2 | 坐标零偏移验证 | A, D | 把黄鹤楼、古德寺、湖北省博物馆叠加到高德底图，标记点精确落在建筑物轮廓上（误差 $< 15\text{ m}$） |
| 3 | 防跨江聚类验证 | A, B | 输入“武汉3天玩黄鹤楼、省博、古德寺、汉口江滩、东湖、晴川阁”，武昌、汉口、汉阳自动分天不乱跳江 |
| 4 | 过早时段感知验证 | A, B | Day 1 早晨 `08:00` 优先挂载粮道街/山海关路等带“过早”标签点位，而非午晚餐大馆子 |
| 5 | 雨天局部修改验证 | B, D | 对话输入“第二天下午下雨改室内”，仅第 2 天下午节点被替换为省博/美术馆等，第 1/3 天 ID 与顺序完全不变 |
| 6 | 游记“抄作业”验证 | B, A, D | 粘贴一段含简称（“省博”“江滩”“赵师傅”）的小红书游记，正确消歧并全部落入地图与心愿池 |
| 7 | Nginx SSE 不缓冲验证 | C, D | 通过 Docker `http://localhost:80` 访问时，思考链卡片按秒级逐条实时弹出而非卡死 10 秒后一次性出现 |
| 8 | 拖拽 3 秒重算验证 | D, A, C | 拖动左侧任意节点松手后，3 秒内右侧折线、序号与总耗时刷新完成，刷新网页顺序保持持久化 |
| 9 | 竞态保护验证 | D | 快速连续拖动两次节点，页面最终展示的是第二次拖动后的路线，不被先发后至的旧响应覆盖 |
| 10 | 扫码与深链验证 | C, D | 手机扫描弹窗二维码准确拉起高德地图定位；携程/美团按钮打开目标搜索页且中文无乱码 |
| 11 | Excel / PDF 导出验证 | C, D | 下载后的 Excel 三张 Sheet 完整，PDF 中文字体清晰无黑块/乱码，金额与界面完全吻合 |
| 12 | 限流与超时降级验证 | A, B, C | 人为配置无效 `LLM_API_KEY` 或模拟高德限流，系统返回 `50201` / 走缓存兜底，前端弹窗可切换手动模式不白屏 |

---

## 五、四人个人报告专属量化实验设计（可直接复现）

为保障个人实习报告有硬核数据和图表支撑，每位成员在 `experiments/` 目录下独立完成各自实验并产出对应章节内容：

| 成员 | 实验脚本与数据集 | 对比基线与变量设置 | 核心定量指标与推荐报告图表 |
|---|---|---|---|
| **成员 A** | `exp_a_routing_benchmark.py`<br>10 组真实武汉 3 日游景点组合（每组 8~12 点） | ① 原始输入/随机顺序<br>② 普通欧氏距离 K-Means<br>③ 本系统三镇跨江惩罚聚类 + TSP；<br>外加 GIST 空间索引开启/关闭对比 | **总行驶距离（km）**、**跨江总次数**、**通勤耗时（min）**下降百分比；**PostGIS 空间检索毫秒耗时对比柱状图** |
| **成员 B** | `exp_b_travelogue_eval.py`<br>15 篇小红书武汉攻略（人工标注约 120 个地名）+ 30 条多轮旅游测试指令 | ① 正则/关键词基线 vs 本系统抽取+Grounding；<br>② 消融实验（有无别名词典、有无 JSON Schema 重试） | 游记实体抽取 **Precision / Recall / F1** 表格；Agent **工具选择准确率、JSON 合法率、空间幻觉拦截率**统计图 |
| **成员 C** | `exp_c_locustfile.py`<br>Locust 压测脚本（模拟 10 / 30 / 50 并发用户） | 分别测试高德代理缓存命中前后的响应延迟；测试详情查询、拖拽保存、PDF 导出接口吞吐量 | **平均响应时间、P95 / P99 延迟（ms）、QPS 吞吐曲线**；容器化联调故障定位与解决复盘表 |
| **成员 D** | 前端 Chrome Performance / Console 埋点统计（20 次真实交互样本） | 全量清除重载地图 vs 按天 `OverlayGroup` 局部增量重绘；不同点位规模（10 点 vs 40 点）渲染对比 | **地图重绘耗时（ms）折线图**；**拖拽重算端到端耗时分布箱线图**（验证全部 $\le 3\text{ s}$）；多分辨率适配截图对比 |

---

## 六、Day 1 团队启动清单（今晚就能动手的 5 步）

1. **申请并分发 3 组密钥**（全组共享 `.env`）：由成员 C 牵头注册高德开放平台（分别创建 `Web服务` Key 与 `Web端 JS API` Key+安全密钥）及 DeepSeek / 阿里云百炼大模型 API Key。
2. **创建 Git 仓库并拉通 4 人分支**：成员 C 初始化 `geotrip-wuhan` 骨架与 `docker-compose.yml` 并推送至 Gitee/GitHub，其他三人立刻拉取仓库切出 `feat/a-*`、`feat/b-*`、`feat/d-*`。
3. **拉起 PostGIS 并跑通建表**：本地启动 Docker `postgis:16-3.4` 容器，执行 `db/01_init_schema.sql`，用 DBeaver / pgAdmin 连上确认 `SELECT PostGIS_Full_Version();` 返回正常。
4. **先灌入 30 个核心武汉种子 POI**：成员 A 先手动/脚本导入首批覆盖三镇的 30 个典型点位（黄鹤楼、粮道街、省博、东湖绿道、古德寺、汉口江滩、晴川阁、归元寺、光谷广场、代表性过早店与地铁站），立刻解除 B 与 D 的数据等待阻塞。
5. **跑通 Hello-WebGIS 最小闭环**：第 2 天内实现后端 `/api/health` 返回 PostGIS 连接成功，前端页面能在浏览器 `localhost:5173` 正常渲染出武汉三镇高德底图。
