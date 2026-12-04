"""统一 RESTful API 响应结构（成员 C 负责）."""

from typing import Generic, Optional, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """全局统一响应包装 `{ code, message, data, requestId }`."""

    code: int = 200
    message: str = "success"
    data: Optional[T] = None
    requestId: str = ""
