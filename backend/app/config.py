"""全局配置加载模块（成员 C 负责）."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """系统运行期配置，自动从 .env 读取并校验."""

    APP_NAME: str = "智迹·武汉 GeoTrip-Wuhan API"
    APP_VERSION: str = "1.0.0"

    DATABASE_URL: str = (
        "postgresql+asyncpg://geotrip:change_me_strong_password@localhost:5432/geotrip_wuhan"
    )

    JWT_SECRET_KEY: str = "dev_only_replace_with_random_hex_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    AMAP_WEB_SERVICE_KEY: str = ""
    AMAP_QPS_LIMIT: int = 3

    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_MODEL_NAME: str = "deepseek-chat"
    LLM_TIMEOUT_SECONDS: int = 25

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """返回单例配置对象."""
    return Settings()
