# 「智迹·武汉（GeoTrip-Wuhan）」

> **《信息系统集成与管理》课程设计项目**：基于 AI 智能体（Tool-Calling Agent）、高德 LBS 与 PostgreSQL/PostGIS 的武汉空间感知旅游规划系统。

---

## 一、项目核心特色

1. **“两江三镇”防跨江约束空间算法**：针对武汉武昌、汉口、汉阳三镇隔江相望格局，在景点聚类中引入江岸惩罚权重与真实路网距离矩阵，结合单日 TSP（精确枚举 / 2-Opt）路径优化，消除无意义跨江折返。
2. **武汉本地 PostGIS 空间库 + 高德 LBS 双源融合**：沉淀武汉三镇边界多边形（`wuhan_zones`）与核心景区/过早/地铁/酒店空间底账（`wuhan_pois`），支持 `ST_Contains`、`ST_DWithin` 1 km 缓冲区、地理重心 `ST_Centroid` 及 `<->` 室内替补最近邻查询。
3. **武汉特色时空场景感知**：支持“过早”时段（07:00-09:30）优先挂载老字号早点，支持武汉实时天气联动雨天室内替补。
4. **真 AI 智能体 + 地图双向联动**：7 个标准工具调用 + 武汉高频简称消歧 + SSE 流式思考链卡片 + `map_actions` 地图自动联动 + 左侧时间轴拖拽 3 秒路径重算 + 多平台深链与 Excel/PDF 导出。

---

## 二、团队四人分工与独立代码边界

| 成员 | 角色定位 | 独占代码目录 | 核心交付与个人报告重点 |
|---|---|---|---|
| **成员 A** | 武汉空间数据库与排程算法 | `db/`、`backend/app/spatial_engine/`、`backend/app/routers/spatial.py` | 坐标纠偏（WGS84→GCJ02）、PostGIS 索引、防跨江聚类+TSP、1km 过早餐饮/重心地铁酒店推荐及对比实验 |
| **成员 B** | AI 智能体编排与游记抽取 | `backend/app/agent_service/`、`backend/app/routers/agent.py` | 7 个 Tool Schema、状态流转编排、SSE 推送、防空间幻觉 Grounding、游记实体抽取及 F1/准确率评测 |
| **成员 C** | 后端核心业务、集成与部署 | `backend/app/core/`、`backend/app/routers/auth.py` & `trips.py`、`docker/` | FastAPI 骨架、JWT 鉴权、CRUD、OTA 深链、Excel/PDF 中文导出、Docker Compose 与压测日志 |
| **成员 D** | WebGIS 地图与前端交互 | `frontend/` | Vue 3 分屏界面、高德 JS API 2.0 渲染、Pinia 双向拖拽同步、SSE 思考链与 `map_actions` 执行、预算图表与扫码导航 |

---

## 三、完整设计文档导航

- [01_完整项目方案书.md](./docs/01_完整项目方案书.md) —— 项目定位、工作流程、6大模块功能要求、库表与JSON格式规范、14个API契约与分工指南
- [02_Python_PostGIS_完整工作设计.md](./docs/02_Python_PostGIS_完整工作设计.md) —— Monorepo目录规范、PostGIS 建表 DDL 与空间 SQL 模板、跨江算法数学模型、Nginx防SSE缓冲、8阶段WBS与实验方案
- [03_六天冲刺分工与开发顺序指南.md](./docs/03_六天冲刺分工与开发顺序指南.md) —— 面向 12/10 DDL 的 6 大板块精准分工、功能先后开发顺序、每日进度表与 3 次前后端联调清单
- **四人独立个人任务书（各人直接按单勾选开发）**：
  - [成员A_数据采集与空间算法任务书.md](./docs/tasks/成员A_数据采集与空间算法任务书.md)
  - [成员B_AI智能体与游记抽取任务书.md](./docs/tasks/成员B_AI智能体与游记抽取任务书.md)
  - [成员C_业务后端与联调总控任务书.md](./docs/tasks/成员C_业务后端与联调总控任务书.md)
  - [成员D_前端WebGIS与交互任务书.md](./docs/tasks/成员D_前端WebGIS与交互任务书.md)

---

## 四、快速启动指南

### 方式 A：Docker Compose 一键启动（推荐部署与联调）

1. 复制环境变量并填写高德双密钥与大模型密钥：
   ```bash
   cp .env.example .env
   ```
2. 启动 PostGIS + FastAPI 后端 + Vue/Nginx 前端：
   ```bash
   docker compose -f docker/docker-compose.yml up -d --build
   ```
3. 导入武汉 5 片区边界与 30 个核心种子 POI（在宿主机或 backend 容器内执行）：
   ```bash
   docker compose -f docker/docker-compose.yml exec backend python /app/db/03_seed_wuhan_pois.py
   ```
4. 浏览器访问 `http://localhost`（接口文档：`http://localhost:8000/docs`）。

### 方式 B：无 Docker 本地开发模式（Windows / macOS）

1. **启动 PostgreSQL 16 + PostGIS 3.4**：本地新建数据库 `geotrip_wuhan`，依次执行 `db/01_init_schema.sql` 与 `db/02_seed_wuhan_zones.sql`。
2. **启动 Python 后端**（Python 3.11+）：
   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   cd ..
   python db/03_seed_wuhan_pois.py
   uvicorn app.main:app --app-dir backend --reload --port 8000
   ```
3. **启动 Vue 3 前端**（Node 20+）：
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
4. 访问 `http://localhost:5173`。

### 离线单元测试与实验预览（无需数据库与外网 Key）

```powershell
# 运行纯 Python 核心算法与工具单元测试
python -m unittest discover -s backend/tests -v

# 运行成员 A 武汉防跨江聚类对比基线实验
python experiments/exp_a_routing_benchmark.py
```

---

## 五、Git 协作规范

- `main`：稳定演示分支（通过 12 项全栈联调测试后合入）
- `dev`：团队集成联调分支
- 个人分支：`feat/a-spatial`、`feat/b-agent`、`feat/c-core-infra`、`feat/d-frontend`
