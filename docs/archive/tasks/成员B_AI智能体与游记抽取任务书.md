# 成员 B 个人任务书：AI 智能体编排与游记知识抽取

> **DDL**：2026-12-10（下周四） | **你的角色**：整个系统的“自然语言理解与不编造空间数据的 AI 大脑”
> **核心理念**：大模型只做两件事——**① 听懂人话并调度空间工具，② 从游记中精准抽取地名**；所有坐标、路线、餐厅和酒店全部通过工具做事实对齐（Grounding），彻底消灭“空间幻觉”。

---

## 一、你的专属 Git 分支与独占代码边界（防冲突红线）

- **你的分支**：`feat/b-agent`
- **你独占并负责修改的文件**：
  - `backend/app/models/agent.py`（`AgentMessage` 对话记忆 ORM）
  - `backend/app/agent_service/` 下全部文件（`llm_client.py`、`tools.py`、`graph.py`、`travelogue_extractor.py`、`sse_formatter.py`、`prompts/*`）
  - `backend/app/routers/agent.py`（`/api/ai/*` 3 个接口）
  - `experiments/exp_b_travelogue_eval.py`
- **禁止随意改动的区域**：`frontend/`（成员 D）、`backend/app/spatial_engine/` & `db/`（成员 A）、`backend/app/core/` & `auth.py`/`trips.py`（成员 C）。需要调用空间函数或存库函数时，直接导入 A 和 C 暴露好的方法即可。

---

## 二、你的上下游协作关系（谁依赖你 & 你零等待怎么开工）

1. **你需要交给成员 D（前端）的 3 个核心接口**：
   - `POST /api/ai/generate-trip`：输入自然语言需求，15 秒内返回并落库完整武汉多日行程
   - `POST /api/ai/extract-pois`：输入小红书/攻略长文本，返回消歧并校验坐标后的武汉 POI 列表
   - `POST /api/ai/chat`：SSE 流式多轮对话接口，依次吐出 `thought`、`tool_call`、`tool_result`、`text_delta`、`map_actions` 五类事件，重点支撑“第二天下午下雨改室内”局部重规划
2. **你需要调用的上游接口/函数**：
   - 调用 **成员 A** 的 5 个空间函数（天气、POI 校验、`plan_multi_day_trip`、周边餐饮、雨天室内替补）
   - 调用 **成员 C** 提供的 `save_trip_with_nodes(db, user_id, ...)` 将生成结果持久化并获得真实 `tripId`
3. **零等待开工保证**：周六上午不用等 A 抓完 150 个点和 C 写完存库！先用 `DEFAULT_WUHAN_CANDIDATES` 和仓库已有的 `plan_multi_day_trip` 调试大模型调用、JSON 强校验和游记抽取逻辑；晚上/周日直接把模拟数据源替换成 A 和 C 的函数。

---

## 三、按先后顺序的 6 天逐日开发清单（打勾推进）

### 12/4（周五晚）—— 通大模型 Key 与基础脚本
- [ ] 拉取仓库并切到分支 `feat/b-agent`
- [ ] 注册并获取 DeepSeek（或阿里云百炼通义千问）API Key，填入本地 `.env`（`LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL_NAME`）
- [ ] 运行一段测试调用验证 `LlmClient.chat_completion(..., json_mode=True)` 能稳定返回合法 JSON
- [ ] 运行 `python experiments/exp_b_travelogue_eval.py` 确认环境与离线测试正常

### 12/5（周六）—— 先通意图解析 JSON 与 7 个 Tool 路由分发
- [ ] **上午（LLM 容错与意图解析，P0）**：完善 `llm_client.py` 与 `prompts/system_agent.txt`，实现“自然语言 $\rightarrow$ `ParsedIntent` Pydantic 校验”；加入 **JSON 解析失败自动携带错误提示重试 1 次，超时返回错误码 `50201`** 的容错逻辑
- [ ] **下午（7 个 Tool 分发层，P0）**：在 `tools.py` 实现 `execute_tool(name, args, db)` 分发器，把 `AGENT_TOOLS` 中定义的 7 个 Tool 分别对接到 Python 函数（周六可先对未就绪的 DB 查询用种子数据兜底）

### 12/6（周日）—— 攻克“一句话生成”与“游记抄作业抽取”
- [ ] **上午（一句话生成全链路，P0）**：改造 `routers/agent.py` 的 `POST /api/ai/generate-trip`：
  1. LLM 解析需求提取 `days`、`budget`、`companion`、`must_visit_keywords`、`food_preferences`、`avoid_cross_river`；
  2. 调用成员 A 查询武汉天气 + 校验并补充候选景点 POI；
  3. 调用 `plan_multi_day_trip()` 分天排程并挂载过早/餐饮/重心酒店；
  4. 调用成员 C 的入库函数写入 `trips` 与 `trip_nodes`，返回含真实 `tripId` 和 `nodeId` 的完整响应。
- [ ] **下午（游记抽取流水线，P0）**：完善 `travelogue_extractor.py`：先用 `prompts/extract_pois.txt` 调大模型抽地名 $\rightarrow$ 过 `normalize_wuhan_place_name` 武汉高频别名词典（顺便把“古德寺”“晴川阁”等高频点补齐到词典） $\rightarrow$ 调高德/本地库校验落点 $\rightarrow$ 打通 `POST /api/ai/extract-pois`。
- [ ] **21:00 第 2 次联调**：配合 A、C、D 测通一句话生成落库与粘贴游记落图。

### 12/7（周一）—— 攻克多轮对话 SSE 与“第二天下午下雨换室内”局部重规划
- [ ] **全天（核心 AI 亮点，P0）**：完善 `graph.py` 中的 `stream_agent_chat`：
  1. 从 `agent_messages` 表读写该 `trip_id` 的历史对话上下文，并在结束时落库；
  2. 重点打通 **局部修改链路**：当用户说“第二天下午下雨了，把户外换成室内场馆”或“把某景点换成附近喝茶”，Agent 通过 Tool-Calling 调用 `replace_trip_node` + 成员 A 的 SQL 4（同片区室内 KNN）仅修改第 2 天受影响节点并重算当日路线，**保持第 1/3 天完全不变**；
  3. 同步通过 `sse_formatter.py` 依次吐出 `thought`、`tool_call`、`tool_result`、`text_delta` 和 `map_actions`（含 `draw_day_route`、`draw_buffer`、`fit_bounds`）。

### 12/8（周二）—— 30 条测试指令压力排查与降级打磨
- [ ] 全天参与第 3 次全栈联调，重点测：长游记文本抽取、多轮连续追问、以及故意写错 `LLM_API_KEY` 模拟超时是否优雅触发 `50201` 降级提示而不让后端 500 崩溃。

### 12/9（周三）—— 跑专属量化实验 + 写 B 个人报告
- [ ] **上午（出硬核数据表）**：
  1. 收集 **15 篇真实小红书武汉旅游攻略**（覆盖三镇、赏樱、过早），人工标注标准地名集；运行 `exp_b_travelogue_eval.py` 对比“纯正则/关键词基线 vs 别名词典+LLM+高德 Grounding”的 **Precision / Recall / F1**；
  2. 构造 **30 条武汉多轮旅游测试指令**（涵盖常规生成、过早、雨天换室内、局部修改），统计 **工具选择准确率、JSON 输出合法率、空间幻觉拦截率**。
- [ ] **下午**：撰写 **成员 B 个人实习报告**（85% 篇幅聚焦：Tool-Calling 7 工具与状态流转设计、Prompt 迭代与消除“空间幻觉”Grounding 架构、游记实体消歧与上述两项定量实验对比表）。

### 12/10（周四 DDL）
- [ ] 上午参与全组 2 遍答辩演示彩排，核对文档排版后提交全部材料。

---

## 四、个人自测与验证命令速查

```powershell
# 1. 校验智能体代码语法
python -m py_compile backend/app/agent_service/*.py backend/app/routers/agent.py backend/app/models/agent.py

# 2. 运行游记评测与核心单元测试
python experiments/exp_b_travelogue_eval.py
python -m unittest discover -s backend/tests -v
```
