"""认证与登录路由（成员 C 负责）."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.exceptions import BizException, ErrorCode
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/api/auth", tags=["认证鉴权"])


@router.post("/register", response_model=ApiResponse[TokenResponse])
async def register(
    payload: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> ApiResponse[TokenResponse]:
    exists = (await db.execute(select(User).where(User.username == payload.username))).scalar_one_or_none()
    if exists:
        raise BizException(ErrorCode.BAD_REQUEST, "该用户名已被注册")

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        nickname=payload.nickname or payload.username,
    )
    db.add(user)
    await db.flush()
    token = create_access_token(user.id, user.username)
    return ApiResponse(
        data=TokenResponse(accessToken=token, username=user.username, nickname=user.nickname),
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(
    payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> ApiResponse[TokenResponse]:
    user = (await db.execute(select(User).where(User.username == payload.username))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise BizException(ErrorCode.UNAUTHORIZED, "用户名或密码错误", status_code=401)

    token = create_access_token(user.id, user.username)
    return ApiResponse(
        data=TokenResponse(accessToken=token, username=user.username, nickname=user.nickname),
        requestId=getattr(request.state, "request_id", ""),
    )
