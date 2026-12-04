"""AI 一句话生成攻略（双模式）与小红书文案成图路由（成员 B 负责）."""

from typing import Any, Dict
from fastapi import APIRouter, Request

from app.agent_service.planner_service import convert_xiaohongshu_to_map, generate_guide_by_prompt
from app.schemas.ai import GenerateGuideRequest, XiaohongshuToMapRequest
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/api/ai", tags=["AI 攻略生成与小红书成图"])


@router.post("/generate-guide", response_model=ApiResponse[Dict[str, Any]])
async def generate_guide(
    payload: GenerateGuideRequest, request: Request
) -> ApiResponse[Dict[str, Any]]:
    """一句话生成游玩攻略：支持 ai_direct（AI 直接排线）与 spatial_algo（内置算法排线）."""
    result = await generate_guide_by_prompt(
        prompt=payload.prompt,
        plan_mode=payload.planMode,
        transport_mode=payload.transportMode,
        avoid_cross_river=payload.avoidCrossRiver,
        weights=payload.weights.model_dump(),
    )
    return ApiResponse(
        data=result,
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/xiaohongshu-to-map", response_model=ApiResponse[Dict[str, Any]])
async def xiaohongshu_to_map(
    payload: XiaohongshuToMapRequest, request: Request
) -> ApiResponse[Dict[str, Any]]:
    """小红书文案成图：抽取地名 + 消歧校验 + 排程 + 输出表格/文本/内置矢量图与高德连接."""
    result = await convert_xiaohongshu_to_map(
        raw_text=payload.rawText,
        days_count=payload.daysCount,
        transport_mode=payload.transportMode,
    )
    return ApiResponse(
        data=result,
        requestId=getattr(request.state, "request_id", ""),
    )
