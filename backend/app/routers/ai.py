import asyncio
from typing import Any, Dict
from fastapi import APIRouter, Request

from app.agent_service.planner_service import convert_xiaohongshu_to_map, generate_guide_by_prompt
from app.schemas.ai import GenerateGuideRequest, XiaohongshuToMapRequest
from app.schemas.common import ApiResponse
from app.agent_service.intent_service import UnsupportedDestinationError, TravelConstraintError

router = APIRouter(prefix="/api/ai", tags=["AI 攻略生成与小红书成图"])
REQUEST_TIMEOUT_SECONDS = 55


async def _run(operation, request):
    request_id = getattr(request.state, "request_id", "")
    try:
        result = await asyncio.wait_for(operation, timeout=REQUEST_TIMEOUT_SECONDS)
        return ApiResponse(data=result, requestId=request_id)
    except TimeoutError:
        return ApiResponse(code=50201, message="AI处理超时，请缩短攻略或稍后重试。", requestId=request_id)
    except (UnsupportedDestinationError, TravelConstraintError) as error:
        return ApiResponse(code=40001, message=str(error), requestId=request_id)
    except ValueError:
        return ApiResponse(code=40001, message="需求或模型结果不合法，请检查天数、人数、金额和日期。", requestId=request_id)


@router.post("/generate-guide", response_model=ApiResponse[Dict[str, Any]])
async def generate_guide(
    payload: GenerateGuideRequest, request: Request
) -> ApiResponse[Dict[str, Any]]:
    return await _run(generate_guide_by_prompt(
        prompt=payload.prompt,
        plan_mode=payload.planMode,
        transport_mode=payload.transportMode,
        transport_override=payload.transportMode if "transportMode" in payload.model_fields_set else None,
        total_budget=payload.totalBudget,
        people=payload.people,
        weights=payload.weights.model_dump(),
        start_date=payload.startDate,
        origin=payload.origin,
        destination=payload.destination,
        day_constraints=payload.dayConstraints,
    ), request)


@router.post("/xiaohongshu-to-map", response_model=ApiResponse[Dict[str, Any]])
async def xiaohongshu_to_map(
    payload: XiaohongshuToMapRequest, request: Request
) -> ApiResponse[Dict[str, Any]]:
    return await _run(convert_xiaohongshu_to_map(
        raw_text=payload.rawText,
        days_count=payload.daysCount,
        transport_mode=payload.transportMode,
        transport_override=payload.transportMode if "transportMode" in payload.model_fields_set else None,
        total_budget=payload.totalBudget,
        people=payload.people,
        start_date=payload.startDate,
        origin=payload.origin,
        destination=payload.destination,
        day_constraints=payload.dayConstraints,
    ), request)
