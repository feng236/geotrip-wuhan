"""兼容 OpenAI 协议的结构化客户端，校验后返回，有限重试。"""

import asyncio
import json
import time
from typing import Any, Callable, Dict, List, Optional
from app.config import get_settings


class LlmUnavailableError(RuntimeError):
    pass


class LlmClient:
    def __init__(self):
        settings = get_settings()
        self.api_key = settings.LLM_API_KEY
        self.base_url = settings.LLM_BASE_URL
        self.model = settings.LLM_MODEL_NAME
        # 两个阶段共同留在前端现有25秒超时内，路由另有整体截止时间。
        self.timeout = min(float(settings.LLM_TIMEOUT_SECONDS), 10.0)

    def is_configured(self):
        return bool(self.api_key and not self.api_key.startswith("your_"))

    async def complete_json(self, system_prompt: str, user_prompt: str,
                            *, validator: Optional[Callable] = None) -> Dict[str, Any]:
        from openai import AsyncOpenAI, OpenAIError
        deadline = time.monotonic() + self.timeout
        messages = [{"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}]
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                async with asyncio.timeout(remaining):
                    async with AsyncOpenAI(api_key=self.api_key, base_url=self.base_url,
                                           timeout=remaining, max_retries=0) as client:
                        response = await client.chat.completions.create(
                            model=self.model, messages=messages, temperature=0.2,
                            response_format={"type": "json_object"})
                content = response.choices[0].message.content
                if not content:
                    raise ValueError("模型响应为空")
                data = json.loads(content)
                if not isinstance(data, dict):
                    raise ValueError("响应必须为JSON对象")
                if validator:
                    validator(data)
                return data
            except (ValueError, IndexError, OpenAIError, TimeoutError):
                if attempt == 0:
                    messages.append({"role": "user", "content":
                        "上次响应未通过结构校验。请严格按要求只输出合法JSON对象，字段类型和取值必须符合约束。"})
        raise LlmUnavailableError("大模型超时或结构化校验失败，已停止重试")

    async def generate_ai_poster_url(self, title: str, highlights: List[str]) -> Optional[str]:
        """AI绘图扩展位；默认交付内置SVG，不虚构图片URL。"""
        return None
