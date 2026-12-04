# 「智迹·武汉（GeoTrip-Wuhan）」——简化冲刺版

> **《信息系统集成与管理》课程设计项目（DDL：2026-12-10）**：基于**单轮结构化大模型（AI 防幻觉）+ 高德 LBS + PostgreSQL/PostGIS** 的武汉空间感知旅游规划系统。
> 专为 **6 天冲刺** 精简设计：**6 大核心功能 · 5 张 PostGIS 表 · 8 个普通 JSON 接口 · 全本地直跑**。

---

## 一、核心功能与亮点（答辩 3 分钟稳妥演示）

1. **账号登录与行程保存**：JWT 注册登录，支持行程一键保存、历史列表切换与删除。
2. **AI 一句话生成武汉防跨江多日游**：输入“武汉 3 天、带父母、预算 2000、想吃地道过早”，AI 提取需求后通过本地库与高德校验真实坐标，调用 **“两江三镇”跨江惩罚聚类 + 单日 TSP** 排程，并挂载 08:00 过早、1 km 餐厅与重心近地铁酒店。
3. **小红书/游记文案“抄作业”一键成图**：粘贴攻略自动抽取消歧（`省博`、`武大`、`赵师傅` 等简称标准化）并排成连贯路线。
4. **左表右图双向联动与按钮微调**：左侧按天卡片支持 **【上移 / 下移 / 删除 / 换一家周边餐厅】**，调整完点【重新算路】刷新高德真实道路折线；地图与卡片支持互相点击高亮定位。
5. **预算汇总 + 高德/美团/携程纯超链接**：左侧统计预估花销与预算对比；每个节点附带【高德导航】和【美团/携程查看】直达链接。
6. **一键导出单表 Excel**：下载中文无乱码 `.xlsx` 行程计划表（PDF 可直接用浏览器打印存 PDF）。

---

## 二、团队四人简化分工速查表

| 成员 | 负责内容（分支） | 独占目录/文件 | 交付结果 |
|---|---|---|---|
| **成员 A** | **数据采集（50条）+ 高德 API + 防跨江算法**（`feat/a-spatial`） | `db/*`、`backend/app/models/spatial.py`、`backend/app/spatial_engine/*`、`backend/app/routers/spatial.py` | 50 条武汉 POI 入库 + 真实折线代理 + `POST /api/spatial/optimize` & `GET /api/spatial/nearby` |
| **成员 B** | **单轮结构化 AI + 游记抽地名**（`feat/b-agent`） | `backend/app/agent_service/*`、`backend/app/routers/agent.py` | `POST /api/ai/generate-trip` & `POST /api/ai/extract-pois`（防幻觉校验） |
| **成员 C** | **业务后端 + CRUD + Excel 导出 + 联调总控**（`feat/c-core-infra`） | `backend/app/main.py`、`core/*`、`schemas/*`、`routers/auth.py` & `trips.py` | 5 张表服务 + JWT 登录 + 行程保存/删除 + 单表 Excel 导出 + 组织周日/周二 2 次联调 |
| **成员 D** | **Vue 3 登录页与左表右图工作台**（`feat/d-frontend`） | `frontend/` 全部文件 | 登录页 + 左表右图工作台 + 高德分日彩色折线 + 上下移/重算/预算/导出页面 |

---

## 三、设计文档导航（以简化版为准）

- **[01_简化版_系统设计文档.md](./docs/01_简化版_系统设计文档.md)** —— 6 大功能、8 项砍掉的过度设计、5 张 PostGIS 建表 DDL、3 条空间 SQL、8 个普通 JSON 接口与数据结构
- **[02_简化版_四人分工与6天排期.md](./docs/02_简化版_四人分工与6天排期.md)** —— 四人包圆责任表、12/4~12/10 逐日分工排期、各自勾选任务单、6 项最终验收与报告切分
- *前期全量扩展参考版已归档至 [`docs/archive/`](./docs/archive/)，供报告架构部分参考，冲刺开发请严格遵循上述两份简化版文档。*

---

## 四、本地开发快速启动（推荐无 Docker 直跑）

1. **准备 PostgreSQL 16 + PostGIS 3.4**：新建数据库 `geotrip_wuhan`，依次执行 `db/01_init_schema.sql` 与 `db/02_seed_wuhan_zones.sql`。
2. **配置环境变量**：复制 `.env.example` 为 `.env`，填入数据库连接、高德双 Key 与 DeepSeek/通义千问 Key。
3. **启动 Python 后端**（Python 3.11+）：
   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   cd ..
   python db/03_seed_wuhan_pois.py
   uvicorn app.main:app --app-dir backend --reload --port 8000
   ```
4. **启动 Vue 3 前端**（Node 20+）：
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
5. 访问 `http://localhost:5173`（后端 Swagger 接口文档：`http://localhost:8000/docs`）。

### 离线单元测试与算法实验

```powershell
python -m unittest discover -s backend/tests -v
python experiments/exp_a_routing_benchmark.py
```
