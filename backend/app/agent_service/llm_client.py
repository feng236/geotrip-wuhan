"""OpenAI 兼容协议大模型异步客户端（含 JSON Mode 与超时重试降级，成员 B 负责）."""

import json
from typing import Any, Dict, List, Optional

from app.config import get_settings


class LlmClient:
    """封装兼容 OpenAI 协议的大模型 API（DeepSeek / 通义千问 Qwen）."""

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.LLM_API_KEY
        self.base_url = settings.LLM_BASE_URL
        self.model = settings.LLM_MODEL_NAME
        self.timeout = settings.LLM_TIMEOUT_SECONDS

    def is_configured(self) -> bool:
        return bool(self.api_key and not self.api_key.startswith("your_"))

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        """调用大模型对话补全；超时或解析失败时抛出异常供上层降级."""
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        resp = await client.chat.completions.create(**kwargs)
        choice = resp.choices[0].message
        tool_calls = []
        if choice.tool_calls:
            for tc in choice.tool_calls:
                tool_calls.append(
                    {
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": json.loads(tc.function.arguments or "{}"),
                    }
                )
        return {
            "content": choice.content or "",
            "tool_calls": tool_calls,
        }
