"""AI 智能体多轮编排与局部修改状态流（成员 B 负责）."""

import asyncio
from typing import AsyncGenerator, Dict, Any

from app.agent_service.llm_client import LlmClient
from app.agent_service.sse_formatter import (
    format_map_actions,
    format_text_delta,
    format_thought,
    format_tool_call,
    format_tool_result,
)


async def stream_agent_chat(
    trip_id: int,
    message: str,
    current_day_focus: int | None = None,
) -> AsyncGenerator[str, None]:
    """执行多轮对话智能体并产生 SSE 事件流.

    当检测到未配置 LLM_API_KEY 时，自动演示标准 Tool-Calling 思考链与联动帧，
    方便组员在拿到真实 API Key 前即可完成前端 SSE 与地图联动联调。
    """
    client = LlmClient()

    yield format_thought(1, f"已接收指令（行程 #{trip_id}）：「{message}」，正在分析武汉三镇空间上下文与天气状态...")
    await asyncio.sleep(0.15)

    # 识别是否包含雨天/室内局部替换关键词，演示局部重规划路径
    if "雨" in message or "室内" in message or "换" in message:
        day_idx = current_day_focus or 2
        yield format_tool_call(
            "replace_trip_node",
            {"trip_id": trip_id, "day_index": day_idx, "requirement": "同片区雨天室内场馆替补"},
        )
        await asyncio.sleep(0.2)
        yield format_tool_result(
            "replace_trip_node",
            f"已将第 {day_idx} 天户外节点替换为同片区室内场馆【湖北省博物馆】，其他天数行程保持不变。",
        )
        yield format_text_delta(
            f"检测到天气或室内调整诉求，已为您仅局部更新第 {day_idx} 天行程为【湖北省博物馆】（室内恒温、近地铁），"
            "并自动重算当日路径耗时，其余日期的日程保持原样。"
        )
        yield format_map_actions(
            [
                {"type": "draw_day_route", "dayIndex": day_idx, "color": "#52C41A", "fitView": True},
                {"type": "draw_buffer", "center": [114.365310, 30.561220], "radiusMeters": 1000, "label": "省博 1km 餐饮圈"},
                {"type": "fit_bounds", "padding": [40, 40, 40, 40]},
            ]
        )
        return

    if not client.is_configured():
        yield format_tool_call("get_wuhan_weather", {"days": 3})
        await asyncio.sleep(0.15)
        yield format_tool_result("get_wuhan_weather", "武汉未来 3 日多云为主，适宜户外游览。")
        yield format_text_delta(
            "当前运行在离线演示模式（未配置真实 LLM_API_KEY）。"
            "在左侧“每日行程表”拖拽调整顺序即可体验实时路径重算，或在 .env 填入 DeepSeek/通义千问 Key 启用完整大模型推理。"
        )
        yield format_map_actions([{"type": "fit_bounds", "padding": [40, 40, 40, 40]}])
        return

    # TODO(成员 B): 接入完整 Tool-Calling 循环调用 LlmClient.chat_completion(messages, tools=AGENT_TOOLS)
    yield format_text_delta("大模型已连接，请完善 tools.py 的数据库上下文分发器完成全链路问答。")
