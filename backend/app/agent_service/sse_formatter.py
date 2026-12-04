"""SSE 流式思考链事件与前端地图联动指令（map_actions）格式化工具（成员 B 负责）."""

import json
from typing import Any, Dict, List


def format_sse_event(event: str, payload: Dict[str, Any]) -> str:
    """按标准 text/event-stream 格式编码单帧事件."""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def format_thought(step: int, text: str) -> str:
    return format_sse_event("thought", {"step": step, "text": text})


def format_tool_call(tool: str, args: Dict[str, Any]) -> str:
    return format_sse_event("tool_call", {"tool": tool, "args": args})


def format_tool_result(tool: str, summary: str) -> str:
    return format_sse_event("tool_result", {"tool": tool, "summary": summary})


def format_text_delta(delta: str) -> str:
    return format_sse_event("text_delta", {"delta": delta})


def format_map_actions(actions: List[Dict[str, Any]]) -> str:
    return format_sse_event("map_actions", {"actions": actions})
