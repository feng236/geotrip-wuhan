# 成员 C 个人任务书：业务后端、深链导出与联调总控

> **DDL**：2026-12-10（下周四） | **你的角色**：整个系统的“核心骨架、业务大管家与全栈联调总控”
> **核心理念**：你稳则全组稳——负责打通认证、库表读写、拖拽保存、OTA 深链、计划表导出，并亲自把关周六、周日、周二 **3 次全组联调** 与代码合入 `main`。

---

## 一、你的专属 Git 分支与独占代码边界（防冲突红线）

- **你的分支**：`feat/c-core-infra`
- **你独占并负责修改的文件**：
  - `backend/app/main.py`、`config.py`、`database.py`、`exceptions.py`
  - `backend/app/core/` 下全部文件（`security.py`、`deeplink.py`、`exporter_excel.py`、`exporter_pdf.py`）
  - `backend/app/models/user.py` & `backend/app/models/trip.py`
  - `backend/app/schemas/`（牵头与全组冻结契约字段）
  - `backend/app/routers/auth.py` & `backend/app/routers/trips.py`（7 个业务接口）
  - `docker/`（编排配置留作架构交付；冲刺期优先用本地服务保联调效率）
  - `experiments/exp_c_locustfile.py`
- **禁止随意改动的区域**：`frontend/`（成员 D）、`backend/app/spatial_engine/`（成员 A）、`backend/app/agent_service/`（成员 B）。

---

## 二、你的上下游协作关系（谁依赖你 & 你零等待怎么开工）

1. **你需要交给全组/成员 B 的公共支撑**：
   - 本地 PostgreSQL + PostGIS 实例规范与 FastAPI `/docs` Swagger 接口契约页面
   - 在 `backend/app/routers/trips.py`（或单独 service 函数）封装好 `save_trip_with_nodes(db, user_id, trip_payload)`，让成员 B 生成行程后直接调用落库并返回真实 `tripId` / `nodeId`
2. **你需要交给成员 D（前端）的 7 个业务与导出接口**：
   - `POST /api/auth/register`、`POST /api/auth/login`
   - `GET /api/trips`、`POST /api/trips`、`GET /api/trips/{id}`、`DELETE /api/trips/{id}`
   - `PUT /api/trips/{id}/nodes/reorder`（拖拽顺序、停留时间、预订状态持久化）
   - `POST /api/trips/{id}/wish-pool` & `DELETE /api/trips/{id}/wish-pool/{wish_id}`
   - `GET /api/trips/{id}/export?format=pdf|xlsx`
3. **零等待开工保证**：周六上午不需要等 A 和 B 完成智能体，你直接基于建表 SQL 和 30 条种子数据写通注册登录、手动创建行程、增删心愿池、拖拽保存和 Excel/PDF 导出下载！

---

## 三、按先后顺序的 6 天逐日开发清单（打勾推进）

### 12/4（周五晚）—— 申请密钥、带大家点亮 `/api/health`
- [ ] 拉取仓库并切到分支 `feat/c-core-infra`
- [ ] 在高德开放平台申请两套 Key（`Web服务` Key + `Web端 JS API` Key 与安全密钥），整理 `.env` 模板发全组
- [ ] 本地配置 Python `.venv` 并安装 `backend/requirements.txt`
- [ ] 启动 `uvicorn app.main:app --app-dir backend --reload --port 8000`，验证 `http://localhost:8000/api/health` 返回 PostGIS 版本号且 `http://localhost:8000/docs` 打开正常

### 12/5（周六）—— 打通注册登录、行程/心愿池 CRUD 与存库助手
- [ ] **上午（认证与 CRUD 实测，P0）**：用 Swagger `/docs` 或 Apifox 逐个实测 `register`、`login`、带 JWT 访问 `POST /api/trips`、`GET /api/trips`、`GET /api/trips/{id}`、`wish-pool` 增删，确保所有读写真实落盘 PostgreSQL 且无 `500` 异常
- [ ] **下午（给 B 的持久化接口 + 默认演示数据，P0）**：编写 `save_trip_with_nodes()` 函数方便 B 在生成行程时直接写入 `trips` 和 `trip_nodes`；插入一条带真实节点的“默认演示行程”，方便 D 晚上联调一眼看到线路
- [ ] **21:00 主持第 1 次联调**：核对 C/A ↔ D 打通登录、列表切换、读库画武汉地图与三镇图层

### 12/6（周日）—— 打通拖拽重算落库与 OTA 聚合深链
- [ ] **上午（拖拽持久化 + 真实折线调用，P0）**：完善 `PUT /api/trips/{id}/nodes/reorder`，在保存新排序的同时调用成员 A 的路径计算函数更新每个节点的 `next_route_json`（折线、距离、耗时）和 `trips.estimated_cost` 总花费
- [ ] **下午（深链挂载校验，P1）**：检查 `_build_trip_payload` 返回的所有节点是否均完整附带 `navUri` 与 `bookingLinks`（美团/携程/12306），验证中文 URL 转义正确
- [ ] **21:00 主持第 2 次联调**：合并 `feat/*` 到 `dev` 分支，验证“AI 生成 $\rightarrow$ 落库 $\rightarrow$ 拖拽 3 秒重算”全链路

### 12/7（周一）—— 攻克 Excel 3-Sheet 与中文 PDF 导出器
- [ ] **上午（Excel 导出，P0）**：调用 `GET /api/trips/{id}/export?format=xlsx` 下载真实文件，用 Excel/WPS 打开核对 3 个工作表（行程总览、每日行程明细表、预算分类汇总表）中文、数值、算法降幅对比完全正确
- [ ] **下午（PDF 导出与预订勾选，P1）**：测试 `format=pdf`，确认 Windows/Linux 下字体注册加载成功，表格无黑方块乱码；完善单节点预订状态勾选（`bookingStatus: 0/1`）保存逻辑

### 12/8（周二）—— 主持全天魔鬼联调与代码封版
- [ ] 主持全组按 `docs/02_Python_PostGIS_完整工作设计.md` 的 **12 项必测 Checklist** 逐条走查并记录所有排查到的集成 Bug（CORS、下载头 `filename*=UTF-8''`、SSE 响应头、JWT 过期 `40101` 等）
- [ ] **22:00** 将验证稳定后的全组代码合并至 `main` 分支并打好演示基线 Tag

### 12/9（周三）—— 跑并发压测 + 统稿小组报告 + 写 C 个人报告
- [ ] **上午（压测出图）**：启动后端并运行 `locust -f experiments/exp_c_locustfile.py --host=http://localhost:8000`，模拟 10 / 30 / 50 并发采集 `GET /api/health`、`POST /api/spatial/optimize-trip`、`GET /api/trips/{id}` 与导出接口的 **P50 / P95 / P99 延迟与吞吐量图表**
- [ ] **下午**：
  1. 撰写 **成员 C 个人实习报告**（85% 篇幅聚焦：四异构子系统集成架构、7 张数据库 ER 与约束设计、JWT 安全链路、OTA Deep Link 拼接与 Excel/PDF 导出器技术细节、Locust 压测图表与系统联调排错日志）；
  2. **统筹汇总《小组公共实习报告》**（收集 A/B/D 的架构图、实验数据与联调截图合稿成最终版）。

### 12/10（周四 DDL）
- [ ] 上午组织全组彩排 2 遍答辩流程，核查 5 份报告封面信息与文件命名后准时提交。

---

## 四、个人自测与验证命令速查

```powershell
# 1. 校验核心后端与导出代码语法
python -m py_compile backend/app/main.py backend/app/core/*.py backend/app/routers/auth.py backend/app/routers/trips.py

# 2. 启动本地后端开发服务（自带 Swagger 文档 http://localhost:8000/docs）
uvicorn app.main:app --app-dir backend --reload --port 8000

# 3. 运行并发压测（需先启动后端）
locust -f experiments/exp_c_locustfile.py --host=http://localhost:8000
```
