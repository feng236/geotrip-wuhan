from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ErrorCode:

    SUCCESS = 200
    BAD_REQUEST = 40001
    UNAUTHORIZED = 40101
    AMAP_RATE_LIMIT = 42901
    LLM_TIMEOUT = 50201


class BizException(Exception):

    def __init__(self, code: int, message: str, status_code: int = 200) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:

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
