"""「智迹·武汉（GeoTrip-Wuhan）」FastAPI 入口（成员 C 负责）."""

import time
import uuid
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.exceptions import register_exception_handlers
from app.routers import agent, auth, spatial, trips

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="基于 AI 智能体、高德 LBS 与 PostGIS 的武汉空间感知旅游规划系统",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
    request.state.request_id = request_id
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
    return response


register_exception_handlers(app)

app.include_router(auth.router)
app.include_router(trips.router)
app.include_router(spatial.router)
app.include_router(agent.router)


@app.get("/api/health", tags=["系统健康检查"])
async def health_check() -> dict:
    """检查服务存活与 PostGIS 连接状态."""
    postgis_version = "disconnected"
    try:
        async with AsyncSessionLocal() as session:
            row = await session.execute(text("SELECT PostGIS_Lib_Version()"))
            postgis_version = row.scalar_one()
    except Exception as exc:
        postgis_version = f"unavailable ({type(exc).__name__})"

    return {
        "code": 200,
        "message": "ok",
        "data": {
            "service": settings.APP_NAME,
            "postgisVersion": postgis_version,
        },
    }
