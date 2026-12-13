# 智迹·武汉（GeoTrip-Wuhan）

武汉旅游行程规划系统。用户可输入出行需求或粘贴攻略，生成分日行程，在地图上查看路线、调整日程、核算费用并保存或导出行程。

## 项目入口

| 要查找的内容 | 入口 |
| --- | --- |
| 登录页与工作台 | [路由](frontend/src/router/index.js) · [登录页](frontend/src/views/LoginView.vue) · [工作台](frontend/src/views/WorkspaceView.vue) |
| 规划、日程与地图 | [规划面板](frontend/src/components/ai/AiPlannerPanel.vue) · [日程面板](frontend/src/components/trip/TripSchedulePanel.vue) · [地图](frontend/src/components/map/MapStage.vue) |
| 前端数据与地图 | [预设行程与图库](frontend/src/data/presets.js) · [交通枢纽](shared/transitHubs.json) · [内置地图](frontend/src/map/vectorMap.js) · [周边查询](frontend/src/api/nearbyPlaces.js) |
| 前端状态与请求 | [行程状态](frontend/src/stores/tripStore.js) · [日程编辑与费用计算](frontend/src/domain/tripEdits.js) · [行程操作](frontend/src/stores/trip/) · [行程请求](frontend/src/api/trips.js) · [HTTP 客户端](frontend/src/api/http.js) |
| 日程与地图交互 | [天气和室内备选](frontend/src/components/trip/useDayWeather.js) · [站间交通](frontend/src/components/trip/useLegOptions.js) · [周边地点](frontend/src/components/map/useNearbyPlaces.js) · [地图选点](frontend/src/components/map/useDayRoutePicker.js) |
| 登录与导出 | [风景画廊](frontend/src/views/useScenicGallery.js) · [导出与预览](frontend/src/views/useTripExport.js) |
| 后端接口 | [FastAPI 入口](backend/app/main.py) · [路由](backend/app/routers/) · [请求与响应模型](backend/app/schemas/) |
| 需求解析与行程生成 | [需求解析](backend/app/agent_service/intent_service.py) · [规划流程](backend/app/agent_service/planner_service.py) · [日程编排](backend/app/services/itinerary.py) |
| 空间分析与路径规划 | [空间调度](backend/app/spatial_engine/scheduler.py) · [路径查询](backend/app/services/routing.py) · [周边与室内备选](backend/app/services/nearby.py) · [高德服务](backend/app/spatial_engine/amap_client.py) |
| 行程保存与导出 | [行程接口](backend/app/routers/trips.py) · [行程服务](backend/app/services/trips.py) · [数据读写](backend/app/trip_repository.py) · [导出逻辑](backend/app/core/exporter.py) |
| 数据准备与部署 | [初始化脚本与数据](db/) · [Docker Compose](docker/docker-compose.yml) |

## 行程规划规则

- “晚上”从 18:00 开始。模型可结合游览和交通时间安排慢游，不因某天超过两站就舍弃整份草案。备用排程也保留用户指定的天次和时段。
- 从游记整理时，模型按正文提取天次、顺序、时段和停留分钟数。分日标题中的路线概览不重复计入日程。某一段徒步不改变全程交通方式。模型不可用时使用本地解析。

- 出行设置只对本次提交生效。手动填写的值优先于文字，生成成功后清空。打开存档不会把原行程的人数、日期和起点带入下一份规划。
- [交通枢纽](shared/transitHubs.json)由前端选站和后端起终点定位共用。地铁站支持全称和简称，例如“街道口地铁站”和“街道口站”。“江汉路”仍可作为游览地点。
- 用户明确需要住宿时，多日行程按晚在住宿页给出建议。默认按每两人一间估算，参考房价来自点位资料，实际价格及余房需另行确认。选择“住宿另算”时，房费单列。酒店不占用游览时间。

## 本地运行

以下命令均从仓库根目录执行。项目使用 Python、Node.js 和带 PostGIS 的 PostgreSQL。容器配置使用 Python 3.12、Node.js 22 和 PostgreSQL 16 / PostGIS 3.4。

### 1. 安装依赖并配置环境

激活项目的 Python 虚拟环境，在 PowerShell 中运行以下命令。已有的 `.env` 会保留。

```powershell
python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

按 [.env.example](.env.example) 配置数据库连接、登录签名密钥、高德地图和大模型服务。高德在线底图使用浏览器端 JS API 配置，后端路线查询使用 Web 服务配置。不要将后端密钥写入以 `VITE_` 开头的变量。

### 2. 初始化数据库

已有可用数据库时，可跳过此步骤。首次运行时，先创建目标数据库，在该库中按顺序执行以下脚本。

1. [01_init_schema.sql](db/01_init_schema.sql) 启用 PostGIS 并建表。
2. [02_seed_wuhan_zones.sql](db/02_seed_wuhan_zones.sql) 写入旅游片区。
3. [03_seed_wuhan_pois.py](db/03_seed_wuhan_pois.py) 导入点位和攻略模板。相同编号的点位会更新原记录。

后端从根目录的 `.env` 加载配置，点位导入脚本直接读取进程环境变量 `DATABASE_URL`。请确保当前终端已设置该变量，并与目标数据库一致，再执行导入。

```powershell
python db/03_seed_wuhan_pois.py
```

新增点位时，先修改[点位清单](db/pois.json)，再同步数据库。[攻略模板](db/guide_templates.json)按地点编号引用点位。后端部分功能通过 [点位服务](backend/app/services/pois.py) 直接读取清单，仅修改数据库不会更新这些功能。

点位复核资料保存在 [poi_review.json](db/poi_review.json)。在仓库根目录运行 `python backend/tests/audits/audit_poi_facts.py` 可列出待核实的景点。工作台根据点位实时生成内置地图。如需单独导出，运行 `python backend/scripts/export_vector_map.py`，结果写入 `backend/exports/wuhan_vector_map.geojson`，不纳入版本控制。

门票按普通成人单人价记录。免费入园、无门票项、限时参考价和未定价分别标注。更新票价时同步核对 `pois.json` 中的门票与人均费用，并在 `poi_review.json` 记录来源、核对日期和适用期限。年度价格表到期后需重新核对。更新后重启后端，刷新票价缓存。

### 3. 启动服务

在两个终端分别启动后端和前端。

```powershell
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

```powershell
npm --prefix frontend run dev
```

打开[工作台](http://127.0.0.1:5173/)，未登录时会进入登录页。可通过[健康检查](http://127.0.0.1:8000/api/health)核对数据库连接和 PostGIS 版本。

本机开发环境的默认测试账号为 `whu_student`，密码为 `123456`。新数据库不会自动创建该账号，首次使用时请在[登录页](http://127.0.0.1:5173/login)选择“新用户注册”。仅限本机测试，勿在公开部署中使用。

## 验证

| 检查项 | 在仓库根目录执行 |
| --- | --- |
| 前端自动化测试 | `npm --prefix frontend test` |
| 后端自动化测试 | `python -m pytest -q backend/tests` |
| 前端生产构建 | `npm --prefix frontend run build` |

浏览器测试和批量审查需要单独运行。以下命令从仓库根目录执行。

| 用途 | 命令 |
| --- | --- |
| 500 条用户输入 | `python backend/tests/audits/user_cases.py --output .venv/run/user-cases` |
| 2000 条离线规划与预算用例 | `python backend/tests/audits/review_planning.py --node node --output .venv/run/review` |
| 工作台布局和操作 | `python frontend/tests/browser/workspace.py` |
| 登录状态与会话过期 | `python frontend/tests/browser/session.py` |
| 每日餐饮和住宿 | `python frontend/tests/browser/meals_lodging.py` |
| 地图选点与路线 | `python frontend/tests/browser/map_selection.py` |

浏览器测试依赖本地前后端、Edge 和 Python 的 `websockets` 包。可通过 `EDGE_BINARY` 指定浏览器路径。地图测试可能请求高德服务。[意图审查](backend/tests/audits/live_intent.py)和[浏览器测试目录](frontend/tests/browser/)中的在线用例可能消耗服务额度。
