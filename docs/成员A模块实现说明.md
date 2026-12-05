# 成员 A 模块实现说明（数据集成 · 空间算法 · 高德接口）

> 分支：`feat/a-spatial` ｜ 对应需求：总纲第 1、2、3 条 ｜ 对应接口：`/api/spatial/*`
> 本文只说明 A 的交付物与契约，B（AI）、C（前端）、D（底座/落库）的实现不在此列。

---

## 一、模块边界

**A 负责**

| 事项 | 落地位置 |
|---|---|
| 多源 POI 采集整理与空间节点标准化（50 条） | `db/03_seed_wuhan_pois.py` |
| 武汉片区边界面、两江水系、内置矢量底图 | `db/02_seed_wuhan_zones.sql`、`backend/app/spatial_engine/vector_map.py` |
| 坐标系纠偏与市域校验 | `db/coord_transform.py` |
| 内置多目标路径规划（打分 / 聚类 / TSP / 约束） | `backend/app/spatial_engine/scheduler.py` |
| 高德 Web 服务 API 封装与真实折线解析 | `backend/app/spatial_engine/amap_client.py` |
| 三个核心接口 | `backend/app/routers/spatial.py` |
| 接口入参模型 | `backend/app/schemas/spatial.py` |

**A 不负责**：AI 攻略与小红书成图（B）、前端页面与地图渲染（C）、JWT/建库/行程落库/导出（D）。

---

## 二、数据层交付物

### 2.1 空间节点标准格式

每个景点统一为 `[地理位置, 门票费, 预计游览时长, 攻略建议文字]`，另带推荐评分、偏好标签、来源平台：

```json
{
  "amap_poi_id": "WH_SEED_001",
  "name": "黄鹤楼公园",
  "category": "SCENIC",
  "tags": ["历史文化", "地标", "父母友好"],
  "source_platforms": ["高德", "携程", "美团"],
  "ticket_price": 70.0,
  "visit_duration_min": 120,
  "guide_text": "建议上午入园避开旅行团，西门进可乘电梯登楼……",
  "rating": 4.8,
  "is_indoor": false,
  "open_hours": "08:30-18:00",
  "nearest_subway": "司门口黄鹤楼站",
  "subway_dist_m": 420,
  "address": "武汉市武昌区蛇山西山坡特1号",
  "lng": 114.302556,
  "lat": 30.544639
}
```

**数据规模**：50 条（SCENIC 27 / FOOD 10 / BREAKFAST 6 / HOTEL 7）+ 攻略模板 6 条。
**坐标口径**：全系统统一 GCJ-02；新增点位坐标均经高德 `place/text` 接口逐条核验，未手填；入库时再由 `is_in_wuhan_bbox()` 做市域边界校验。

### 2.2 内置矢量地图

- 生成脚本：`python db/export_vector_map.py`
- 产物：`db/wuhan_vector_map.geojson`（57 个要素 = 5 片区面 + 2 条水系线 + 50 个点位）
- 片区：武昌古城 / 东湖生态风景 / 光谷 / 汉口租界江滩 / 汉阳古城
- **注意**：片区多边形为简化示意边界（用于离线成图与片区判定），非精确行政区划；报告表述应为「内置轻量矢量底图」。

---

## 三、接口契约

统一响应：`{ "code": 200, "message": "success", "data": {}, "requestId": "..." }`。三个接口均无需鉴权、不依赖数据库。

### 3.1 `GET /api/spatial/vector-map`

**用途**：内置矢量地图 + 空间节点 + 攻略模板一次取全，前端底图与候选点都从这里来。

```json
{ "data": {
  "geojson": { "type": "FeatureCollection", "features": [ ... ] },
  "pois": [ { ...50 条空间节点... } ],
  "guideTemplates": [ { "title": "...", "template_text": "...", "poi_ids_json": [...] } ]
} }
```

> 返回的是**数据**不是图片。要图有两条路：① `plan-route` 响应里的 `vectorMapSvg`；② 跑 `experiments/preview_vector_map.py` 生成 SVG。

### 3.2 `POST /api/spatial/plan-route`

**入参**

| 字段 | 类型 | 说明 |
|---|---|---|
| `daysCount` | int 1~7 | 天数 |
| `maxBudget` | float ≥0 | 总预算（门票+餐饮+住宿+交通） |
| `maxDailyVisitMin` | int 180~720，默认 540 | 单日可用时长（09:00–18:00 扣两餐） |
| `preferences` | string[] | 偏好标签，如 `["历史文化","过早","父母友好"]` |
| `avoidCrossRiver` | bool | 是否启用跨江软惩罚 |
| `transportMode` | transit/driving/walking | 交通方式 |
| `weights` | {distance,time,cost,preference} | 四维权重，各 0~1 |
| `pois` | 候选点数组 | 兼容驼峰与下划线两种命名 |

**出参（关键字段）**

| 字段 | 说明 |
|---|---|
| `days[].nodes[]` | 每日节点：`nodeType / ticketPrice / visitDurationMin / guideText / startTime / navUri / bookingLinks / nextRoute` |
| `days[].zoneSummary` | 中文片区摘要 + 当日跨江次数，如「武昌古城片区（0次跨江）」 |
| `days[].crossRiverCount` | 当日跨江次数 |
| `optimizationMetrics` | 优化前后里程、降幅、跨江次数对比 |
| `selectionSummary` | 约束求解摘要：每日配额、门票预算、超支额、预算建议 |
| `budgetSummary` | 门票/餐饮/住宿/交通明细与合计 |
| `vectorMapSvg` | 可直接打开的内置矢量路线成图 |
| **落库别名** | `estimatedCost`/`totalBudget`/`daysCount`/`planMode`/`metrics`/`savedMapSvg`/`nodes`（及下划线版本） |

**落库别名示例（供 D 直接保存）**

```json
{
  "estimatedCost": 957.8,
  "totalBudget": 2000.0,
  "daysCount": 3,
  "planMode": "spatial_algo",
  "metrics": { "naiveDistanceKm": 34.59, "optimizedDistanceKm": 30.66 },
  "savedMapSvg": "<svg ...>",
  "nodes": [ { "dayIndex": 1, "sortOrder": 1, "lng": 114.31, "lat": 30.55, "nextRoute": {} } ]
}
```

> `nodes` 已摊平：`location` → 顶层 `lng/lat`、末站 `nextRoute` 空值统一为 `{}`、补 `dayIndex`，可直接写入 `trip_nodes`。

### 3.3 `POST /api/spatial/amap-route`

**用途**：给定单日节点序列，调用高德返回真实道路折线。

```json
{ "dayIndex": 1, "transportMode": "transit",
  "nodes": [ {"name":"黄鹤楼公园","lng":114.302556,"lat":30.544639}, ... ] }
```

**出参关键**：`nodes[].nextRoute = { mode, distanceMeters, durationMin, durationSec, polyline, pointCount, source }`，
公交另有 `transit: { cost, lineSummary, walkingDistanceMeters, alternativeCount }`；
顶层 `routeSummary` 汇总 `totalDistanceMeters / totalDurationMin / amapLegCount / fallbackLegCount / dataSource / fallbackReasons`。

---

## 四、算法说明

### 4.1 四维打分（`score_and_filter_pois`）

`composite = w_pref × (0.5×rating/5 + 0.5×偏好匹配度) + w_cost × 成本得分 + w_time × 时长得分 + w_dist × 评分`

偏好匹配度 = 标签命中率；成本得分按门票相对预算占比衰减；时长得分随游览时长递减。

### 4.2 分天（聚类）

1. 以「测地线距离 × 1.35 道路系数」构建相异度矩阵；
2. `avoidCrossRiver=true` 时，跨江（不同江岸分组）再加 `15km × (0.7 + 距离权重)` 惩罚 —— **软约束**；
3. Average-Linkage 凝聚层次聚类到 K = 天数，再做簇规模均衡。

### 4.3 单日排序（开环 TSP）

点数 ≤7 精确枚举全排列；>7 用「最近邻 + 2-Opt」多起点改进。

### 4.4 约束求解（本次新增）

| 约束 | 规则 | 效果（50 候选 / 3 天实测） |
|---|---|---|
| 单日时长 | 可用 540 − 95（两餐）= 445 min，除以平均「游览+通勤」得每日配额 | 默认 3 点/天；调 420 → 2 点/天 |
| 总预算 | 门票 + 餐饮(每天两餐) + 住宿(按夜) + 交通统一核算 | 预算 800 → 6 点 851 元（如实标注超支）<br>1000 → 8 点 997 元；1500+ → 9 点 1127 元 |
| 预算修复 | 超支时先换住得起的酒店，再逐个淘汰「分数低且开销高」的景点 | 自动收敛到预算内，或给出「建议把预算提高到 X 元」 |
| 吃住挂载 | 每天 1 个过早 + 1 顿正餐；非返程日末尾 1 个住宿节点（nights = days−1） | 预算中的餐饮/住宿不再是 0 |
| 池为空回落 | 餐饮/住宿候选为空时自动读内置 50 条库 | 前端只传景点也能挂上吃住，且不依赖 PostGIS |

### 4.5 优化指标

- 基线：入选景点按输入顺序均分到各天；
- 优化：聚类 + TSP 后的顺序；
- 里程按「测地线 × 1.35」累计，跨江次数按相邻节点江岸分组变化计数。
- 对比基准为**景点序列**（不含餐饮/住宿挂载），避免挂载节点污染里程对比。

---

## 五、高德接入

| 项 | 实现 |
|---|---|
| 端点 | 步行 `/v3/direction/walking`、驾车 `/v3/direction/driving`、公交 `/v3/direction/transit/integrated` |
| 折线解析 | 步行/驾车拼 `steps[].polyline`；公交在 `transits` 中按耗时择优后拼 步行段 + 乘车段 + 铁路段，相邻重复点去重 |
| 限流与缓存 | 令牌桶 3 QPS（`AMAP_QPS_LIMIT`）、512 条 LRU 缓存 |
| 降级 | 无 Key / 超时 / 非法 Key 时回退测地线估算，`source=fallback` 并在 `routeSummary.fallbackReasons` 记录原因 |
| 实测 | 黄鹤楼→省博：步行 7908m/105min/237 点；公交 14路 8452m/61min/289 点；驾车 9905m/30min/207 点 |

---

## 六、运行与自测

```bash
# 1. 装依赖（一次性）
cd backend && python -m venv .venv && .venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 一键自测（38 项，无需起服务、无需数据库）
backend/.venv/Scripts/python.exe experiments/smoke_test_a.py

# 3. 单元测试（23 例）
backend/.venv/Scripts/python.exe -m unittest discover -s backend/tests -v

# 4. 出图（报告插图 / 答辩演示）
backend/.venv/Scripts/python.exe experiments/preview_vector_map.py

# 5. 算法对比实验（10 组用例的底子）
backend/.venv/Scripts/python.exe experiments/exp_a_routing_benchmark.py

# 6. 起服务看 Swagger
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --port 8010 --reload
```

> 本地未建 PostGIS 时 `/api/health` 显示 `postgis unavailable` 属正常，A 的三个接口全部不依赖数据库。

---

## 七、已知限制

1. **跨江为软约束**（惩罚 + 聚类），不保证 0 次跨江；候选点跨三个江岸且天数不足时会如实返回 1~2 次。
2. 片区多边形是简化示意边界，非精确行政区划。
3. 营业时间 `open_hours` 已入库但尚未参与排程（可能出现闭馆日安排）。
4. 对比实验当前只有 3 组用例，12/9 需扩到 10 组。
5. 高德 QPS 限制 3，连续算多段路径会排队（有缓存，重复请求不受影响）。

---

## 八、联调注意事项

| 对接方 | 事项 |
|---|---|
| **D** | `plan-route` 响应已含 `estimatedCost / totalBudget / metrics / savedMapSvg / nodes` 别名，可直接喂 `SaveTripRequest`；`nodes` 已摊平 `lng/lat` 与 `dayIndex` |
| **C** | 底图与候选点统一从 `vector-map` 取；路线图直接用 `vectorMapSvg`；每日卡片用 `days[].nodes`，预算用 `budgetSummary.breakdown` |
| **B** | `spatial_algo` 模式请直接调 `plan_multi_day_trip()`（已内置约束求解与吃住挂载）；`/api/ai/generate-guide` 若要支持前端一键保存，需自行补一套与本文 3.2 相同的落库别名 |

---

## 九、验证记录

- 单元测试 23 例通过（含入参双命名兼容、跨江计数、约束求解、高德响应解析、落库契约）
- 一键自测 38 项全 PASS
- 对比实验 3 组：跨江 6→0 / 4→0 / 4→0，里程降幅 56.9% / 65.8% / 56.2%
