"""OpenAI 兼容协议大模型单轮结构化客户端与 AI 绘图扩展位（成员 B 负责）."""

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

    async def complete_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        """单轮结构化 JSON 输出调用（开启 JSON Mode，解析失败由调用方捕获降级）."""
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )
        resp = await client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        raw_text = resp.choices[0].message.content or "{}"
        return json.loads(raw_text)

    async def generate_ai_poster_url(self, title: str, highlights: List[str]) -> Optional[str]:
        """预留 AI 绘图扩展位：可接入文生图模型生成手绘风格武汉旅游封面海报."""
        # TODO(成员 B 可选拓展): 若有余力可对接通义万相/DALL-E 返回手绘海报 URL；默认使用内置矢量 SVG 成图
        _ = (title, highlights)
        return None
