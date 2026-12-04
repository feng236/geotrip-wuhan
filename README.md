# 「智迹·武汉（GeoTrip-Wuhan）」

> **《信息系统集成与管理》课程设计项目（DDL：2026-12-10）**：基于**数据集成（内置矢量地图）+ 多目标路径规划 + 高德地图 API + AI 攻略与小红书文案成图**的武汉空间感知旅游规划系统。

---

## 一、核心权威文档（所有需求、分工、表结构、接口以此为准）

- **[项目总设计与分工规范.md](./docs/项目总设计与分工规范.md)** —— 一站式包含：
  1. 团队定稿的 6 项核心需求（数据集成与内置矢量地图 / 多目标路径规划 / 高德路线 API / AI 双模式攻略与小红书成图 / 前端排布保存 / 前后端联调修补）
  2. **四人「3+1」明确分工表**与 12/4～12/10 错峰排期
  3. 精确到文件的完整工程目录树
  4. **6 张 PostgreSQL + PostGIS 数据库表结构**（`users`、`wuhan_zones`、`wuhan_pois`、`guide_templates`、`trips`、`trip_nodes`）
  5. **10 个冻结的核心接口名字**与标准 JSON 契约

---

## 二、四人「3+1」分工速查

| 成员 | 分支 | 独占模块 | 交付验收 |
|---|---|---|---|
| **成员 A** | `feat/a-spatial` | `db/*`、`spatial_engine/*`、`routers/spatial.py` | 50 条空间节点 + 内置矢量地图 + 多目标防跨江算法 + 高德真实路线接口 |
| **成员 B** | `feat/b-agent` | `agent_service/*`、`routers/ai.py` | 一句话生成攻略（双模式）+ 小红书文案成图 + AI 绘图扩展位 |
| **成员 C** | `feat/c-core-infra` | `frontend/*` | 登录页 + 左控右图工作台 + 高德/矢量图切换 + 三格式导出交互 |
| **成员 D** | `feat/d-integration` | `main.py`、`core/*`、`models/*`、`schemas/*`、`auth.py`、`trips.py` | 后端底座 + JWT/保存/三格式导出 + 全栈联调修补 + 报告统稿与交卷 |

---

## 三、本地快速启动与验证

```powershell
# 1. 初始化 PostgreSQL + PostGIS（6 张表）与武汉 5 片区边界
# 依次执行 db/01_init_schema.sql 与 db/02_seed_wuhan_zones.sql
python db/03_seed_wuhan_pois.py
python db/export_vector_map.py

# 2. 启动 Python FastAPI 后端（接口文档 http://localhost:8000/docs）
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt
cd ..; uvicorn app.main:app --app-dir backend --reload --port 8000

# 3. 启动 Vue 3 前端（访问 http://localhost:5173）
cd frontend; npm install; npm run dev

# 4. 离线单元测试与空间算法对比实验（无需数据库与外网 Key）
python -m unittest discover -s backend/tests -v
python experiments/exp_a_routing_benchmark.py
```
