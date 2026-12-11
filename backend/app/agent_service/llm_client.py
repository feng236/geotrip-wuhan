"""兼容 OpenAI 协议的结构化客户端，校验后返回，有限重试。"""

import asyncio
import json
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit
from app.config import get_settings


class LlmUnavailableError(RuntimeError):
    MESSAGES = {
        "LLM_RATE_LIMIT": "模型服务限流或额度不足",
        "LLM_AUTH": "模型服务鉴权失败",
        "LLM_NETWORK": "后端无法连接模型服务",
        "LLM_TIMEOUT": "模型服务响应超时",
        "LLM_SERVICE_UNAVAILABLE": "模型服务暂不可用",
        "LLM_INVALID_RESPONSE": "模型未返回通过校验的结果",
        "LLM_NOT_CONFIGURED": "未配置模型服务",
    }

    def __init__(self, reason="LLM_INVALID_RESPONSE"):
        self.reason = reason if reason in self.MESSAGES else "LLM_INVALID_RESPONSE"
        super().__init__(self.MESSAGES[self.reason])


def llm_failure_reason(error) -> str:
    return error.reason if isinstance(error, LlmUnavailableError) else "LLM_INVALID_RESPONSE"


def llm_failure_label(error) -> str:
    return LlmUnavailableError.MESSAGES[llm_failure_reason(error)]


class LlmClient:
    def __init__(self):
        settings = get_settings()
        self.api_key = settings.LLM_API_KEY
        self.base_url = settings.LLM_BASE_URL
        self.model = settings.LLM_MODEL_NAME
        # 每次结构化调用及其重试共用配置时限；路由另有整体截止时间。
        self.timeout = float(settings.LLM_TIMEOUT_SECONDS)

    def is_configured(self):
        return bool(self.api_key and not self.api_key.startswith("your_"))

    def structured_request(self, schema=None):
        endpoint = urlsplit(self.base_url)
        if schema is None or endpoint.scheme != "https" or endpoint.netloc != "api.deepseek.com":
            return self.base_url, {"response_format": {"type": "json_object"}}
        return "https://api.deepseek.com/beta", {
            "tools": [{"type": "function", "function": {
                "name": "submit_travel_intent", "strict": True, "parameters": schema}}],
            "tool_choice": {"type": "function", "function": {"name": "submit_travel_intent"}},
        }

    @staticmethod
    def response_content(response, options):
        message = response.choices[0].message
        if "tools" not in options:
            return message.content
        calls = message.tool_calls or []
        if len(calls) != 1 or calls[0].function.name != "submit_travel_intent":
            raise ValueError("意图响应未返回指定的结构化结果")
        return calls[0].function.arguments

    async def complete_json(self, system_prompt: str, user_prompt: str,
                            *, validator: Optional[Callable] = None, schema=None) -> Dict[str, Any]:
        from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI, OpenAIError
        if not self.is_configured():
            raise LlmUnavailableError("LLM_NOT_CONFIGURED")
        deadline = time.monotonic() + self.timeout
        messages = [{"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}]
        reason = "LLM_TIMEOUT"
        endpoint, options = self.structured_request(schema)
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                async with asyncio.timeout(remaining):
                    async with AsyncOpenAI(api_key=self.api_key, base_url=endpoint,
                                           timeout=remaining, max_retries=0) as client:
                        response = await client.chat.completions.create(
                            model=self.model, messages=messages, temperature=0.2,
                            **options)
                content = self.response_content(response, options)
                if not content:
                    raise ValueError("模型响应为空")
                data = json.loads(content)
                if not isinstance(data, dict):
                    raise ValueError("响应必须为JSON对象")
                if validator:
                    validator(data)
                return data
            except (APITimeoutError, TimeoutError):
                reason = "LLM_TIMEOUT"
                break
            except APIConnectionError:
                reason = "LLM_NETWORK"
                break
            except APIStatusError as error:
                if error.status_code in (401, 403, 429):
                    reason = "LLM_RATE_LIMIT" if error.status_code == 429 else "LLM_AUTH"
                    break
                reason = "LLM_SERVICE_UNAVAILABLE"
                if error.status_code < 500:
                    break
            except OpenAIError:
                reason = "LLM_SERVICE_UNAVAILABLE"
                break
            except (ValueError, TypeError, IndexError, AttributeError):
                reason = "LLM_INVALID_RESPONSE"
                if attempt == 0:
                    messages.append({"role": "user", "content":
                        "上次响应未通过结构校验。请严格按要求只输出合法JSON对象，字段类型和取值必须符合约束。"})
        raise LlmUnavailableError(reason)

    async def generate_ai_poster_url(self, title: str, highlights: List[str]) -> Optional[str]:
        """AI绘图扩展位；默认交付内置SVG，不虚构图片URL。"""
        return None
