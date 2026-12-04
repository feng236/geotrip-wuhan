"""JWT 安全鉴权与密码哈希工具（成员 C 负责）."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.exceptions import BizException, ErrorCode
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """对明文密码加盐 bcrypt 哈希."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """校验明文密码与存储哈希是否匹配."""
    return pwd_context.verify(plain_password, password_hash)


def create_access_token(user_id: int, username: str) -> str:
    """签发带过期时间的 JWT Access Token."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """解析请求头 Bearer Token 并返回当前登录用户."""
    if credentials is None or not credentials.credentials:
        raise BizException(ErrorCode.UNAUTHORIZED, "请先登录后再执行该操作", status_code=401)

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        user_id = int(payload.get("sub", "0"))
    except (JWTError, ValueError) as exc:
        raise BizException(ErrorCode.UNAUTHORIZED, "登录凭证无效或已过期", status_code=401) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise BizException(ErrorCode.UNAUTHORIZED, "用户不存在或已注销", status_code=401)
    return user
