"""统一业务异常与错误码规范（成员 C 负责）."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ErrorCode:
    """全系统标准错误码常量."""

    SUCCESS = 200
    BAD_REQUEST = 40001       # 参数校验失败（天数越界、坐标不合法等）
    UNAUTHORIZED = 40101      # Token 缺失或过期
    AMAP_RATE_LIMIT = 42901   # 高德 Web 服务 QPS 限流触发
    LLM_TIMEOUT = 50201       # 大模型超时或结构化校验失败


class BizException(Exception):
    """可控业务异常，由全局处理器包装为标准 JSON 响应."""

    def __init__(self, code: int, message: str, status_code: int = 200) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """挂载统一异常处理器到 FastAPI 实例."""

    @app.exception_handler(BizException)
    async def biz_exception_handler(request: Request, exc: BizException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "data": None,
                "requestId": request_id,
            },
        )
