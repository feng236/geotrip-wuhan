# 成员 A 个人任务书：数据采集 + 高德 LBS + 武汉空间算法

> **DDL**：2026-12-10（下周四） | **你的角色**：整个系统的“空间大脑与地理数据底座”
> **核心理念**：先把武汉真实点位采全入库，再把高德真实路线和防跨江算法接实，你做完的每个功能都直接决定项目在遥感/GIS 学院的含金量。

---

## 一、你的专属 Git 分支与独占代码边界（防冲突红线）

- **你的分支**：`feat/a-spatial`（每次先从 `dev` 拉取最新再编码，合入时通过 PR 或找成员 C 合入）
- **你独占并负责修改的文件**：
  - `db/coord_transform.py`（WGS-84 与 GCJ-02 互转）
  - `db/02_seed_wuhan_zones.sql`（武汉 5 大片区边界）
  - `db/03_seed_wuhan_pois.py`（武汉真实 POI 批量采集与入库脚本）
  - `backend/app/models/spatial.py`（`WuhanZone` / `WuhanPoi` ORM）
  - `backend/app/spatial_engine/` 下全部文件（`amap_client.py`、`zone_service.py`、`scheduler.py`、`recommender.py`、`metrics.py`、`wuhan_geo.py`）
  - `backend/app/routers/spatial.py`（`/api/spatial/*` 4 个接口）
  - `experiments/exp_a_routing_benchmark.py` & `experiments/datasets/wuhan_sample_cases.json`
- **禁止随意改动的区域**：`frontend/`（成员 D）、`backend/app/agent_service/`（成员 B）、`backend/app/core/` 与 `auth.py`/`trips.py`（成员 C）。需要新增公共 Schema 时提前在群里找成员 C 对齐 `schemas/spatial.py`。

---

## 二、你的上下游协作关系（谁依赖你 & 你零等待怎么开工）

1. **你需要交给成员 B（智能体）的 5 个核心 Python 函数**：
   - `AmapClient().get_weather("420100")`：获取武汉天气与降水预警
   - `AmapClient().search_poi(keywords, city="武汉")`：配合本地库校验游记/自然语言地名
   - `plan_multi_day_trip(pois, days, avoid_cross_river=True)`：防跨江聚类 + TSP 排程
   - `find_nearby_food_postgis(db, lng, lat, meal_slot, ...)` & `find_centroid_hotels_postgis(...)`：挂载过早/正餐与地铁酒店
   - `find_indoor_replacement_postgis(db, orig_lng, orig_lat, target_zone, exclude_poi_ids)`：雨天室内替补
2. **你需要交给成员 D（前端）的 4 个 REST 接口**：
   - `GET /api/spatial/wuhan-layers`（三镇边界 GeoJSON + 地铁点 + 实时天气）
   - `POST /api/spatial/optimize-trip`（心愿池一键智能排程）
   - `POST /api/spatial/optimize-day`（单日拖拽后重算真实高德折线与耗时）
   - `GET /api/spatial/nearby`（周边 1 km 餐饮/过早换一换）
3. **零等待开工保证**：你完全不依赖 B 和 D 才能干活！周六上午立刻抓数据灌库并单测高德 API；脚手架已自带 `scheduler.py` 离线核心算法和 30 条种子数据。

---

## 三、按先后顺序的 6 天逐日开发清单（打勾推进）

### 12/4（周五晚）—— 通环境、跑通种子库
- [ ] 拉取仓库并切到分支 `feat/a-spatial`
- [ ] 本地安装/启动 PostgreSQL 16 + PostGIS 3.4，新建库 `geotrip_wuhan`
- [ ] 依次执行 `db/01_init_schema.sql` 与 `db/02_seed_wuhan_zones.sql`，再用 `python db/03_seed_wuhan_pois.py` 写入 30 条种子数据
- [ ] 运行 `python -m unittest discover -s backend/tests -v` 确认基础 5 个测试全部 PASS

### 12/5（周六）—— 先抓真实数据，再接通高德代理与图层接口
- [ ] **上午（数据采集，P0）**：在 `db/03_seed_wuhan_pois.py` 中补充高德批量检索入库脚本（或高德 API 拉取+人工校对），把 `wuhan_pois` 扩充到 **120~150 条**真实数据（必须涵盖三镇核心景点、粮道街/山海关路等**过早老字号**、雨天可用**室内场馆**、近地铁舒适**酒店**、以及 1/2/4/5/6 号线主要**地铁站**），全部经 `is_in_wuhan_bbox` 校验后写入 `zone_code` 与最近地铁站距离
- [ ] **下午（高德代理完善，P0）**：在 `amap_client.py` 完善 `get_route()` 返回结果提取逻辑，使其统一返回 `{ "distanceMeters": int, "durationMin": int, "polyline": "lng,lat;..." }`，确认每秒限流 QPS $\le 3$ 与 LRU 缓存有效；若高德超时/无配额无缝降级为测地线估算
- [ ] **21:00 第 1 次联调**：配合成员 D 调通 `GET /api/spatial/wuhan-layers`，确保高德地图上叠加武汉三镇片区与地铁站无 300 m 坐标偏移

### 12/6（周日）—— 攻克真实路径重算与过早/餐饮/酒店挂载
- [ ] **上午（单日重算与排程，P0）**：升级 `routers/spatial.py` 中的 `POST /api/spatial/optimize-day`，让相邻节点真实调用 `AmapClient.get_route()` 获取高德真折线和耗时（供前端拖拽 3 秒重算）
- [ ] **下午（吃住挂载，P0）**：完善 `recommender.py`，在每日 `08:00` 前插“过早”节点、中午/傍晚挂载 1 km 缓冲餐厅；实现 `recommend_trip_hotel()` 并确保即使部分新点不在本地库也能用高德 `search_around()` 补全
- [ ] **21:00 第 2 次联调**：配合 B、C、D 联调 `POST /api/spatial/optimize-trip` 与拖拽重算真折线显示

### 12/7（周一）—— 雨天室内 KNN 替补与跨江参数调优
- [ ] **上午**：联合成员 B 测试 `find_indoor_replacement_postgis`（SQL 4）与 `search_wuhan_poi`，确保输入任意武昌/汉口户外景点都能精准返回同江岸的室内备选（如省博/美术馆/江汉关）
- [ ] **下午**：精细调整跨江惩罚系数 `cross_river_penalty_km`（默认 `15.0`），检验常见 3 日游用例下既不乱跨江、天数点数又均衡

### 12/8（周二）—— 全栈联调修 Bug 与防断网兜底
- [ ] 全天参与第 3 次全栈联调，排查坐标偏移、高德 QPS 限流和异常边界数据
- [ ] 为答辩现场准备 2 份高德缓存快照（导出一份高德折线缓存或确保所有热门点位本地已有数据），做到现场断网也能演示

### 12/9（周三）—— 跑专属量化实验 + 写 A 个人报告
- [ ] **上午（出硬核数据图表）**：
  1. 把 `experiments/datasets/wuhan_sample_cases.json` 从 3 组扩充到 **10 组真实武汉 3 日游景点组合**；
  2. 运行 `python experiments/exp_a_routing_benchmark.py`，截图或整理生成柱状图（对比“基线顺序 vs 普通聚类 vs 防跨江算法”的总里程、跨江次数、耗时降幅）；
  3. 在 PostgreSQL 中执行 `EXPLAIN ANALYZE` 对比开启/关闭 `idx_wuhan_pois_geom` GIST 索引前后 `ST_DWithin` 的毫秒级查询耗时。
- [ ] **下午**：撰写 **成员 A 个人实习报告**（85% 篇幅聚焦：坐标纠偏 `wgs84_to_gcj02`、PostGIS 空间库与 GIST 索引、跨江惩罚矩阵数学模型与 TSP 算法、上述两组定量对比实验图表）。

### 12/10（周四 DDL）
- [ ] 上午参与全组 2 遍答辩演示彩排，核对文档排版后提交全部材料。

---

## 四、个人自测与验证命令速查

```powershell
# 1. 一键校验你的文件语法
python -m py_compile db/coord_transform.py db/03_seed_wuhan_pois.py backend/app/spatial_engine/*.py backend/app/routers/spatial.py

# 2. 运行零依赖核心单元测试
python -m unittest discover -s backend/tests -v

# 3. 跑你的量化基准对比实验
python experiments/exp_a_routing_benchmark.py
```
