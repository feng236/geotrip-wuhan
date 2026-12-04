"""AI 智能体生成、SSE 多轮对话与游记抽取路由（成员 B 负责）."""

from typing import Any, Dict, List
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.agent_service.graph import stream_agent_chat
from app.agent_service.travelogue_extractor import extract_alias_candidates_fallback
from app.schemas.agent import AgentChatRequest, ExtractPoisRequest, GenerateTripRequest
from app.schemas.common import ApiResponse
from app.spatial_engine.scheduler import plan_multi_day_trip

router = APIRouter(prefix="/api/ai", tags=["AI 智能体与游记解析"])

# 离线/无密钥状态下用于一键生成联调的武汉经典景点参考池
_DEFAULT_WUHAN_CANDIDATES: List[Dict[str, Any]] = [
    {"poiId": "WH_SEED_001", "name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_002", "name": "湖北省博物馆", "lng": 114.365310, "lat": 30.561220, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_011", "name": "东湖生态旅游风景区（听涛景区）", "lng": 114.388500, "lat": 30.568200, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_015", "name": "古德寺", "lng": 114.294312, "lat": 30.618450, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_016", "name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_017", "name": "江汉路步行街", "lng": 114.287500, "lat": 30.582100, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_024", "name": "晴川阁", "lng": 114.279800, "lat": 30.557200, "nodeType": "SCENIC"},
    {"poiId": "WH_SEED_025", "name": "归元禅寺", "lng": 114.263800, "lat": 30.548900, "nodeType": "SCENIC"},
]


@router.post("/generate-trip", response_model=ApiResponse[Dict[str, Any]])
async def generate_trip(payload: GenerateTripRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """一句话生成武汉多日游（骨架串联空间排程引擎；成员 B 后续接入完整 Tool-Calling）."""
    days = 2 if "2天" in payload.prompt or "两日" in payload.prompt else 3
    scheduled = plan_multi_day_trip(
        _DEFAULT_WUHAN_CANDIDATES,
        days=days,
        avoid_cross_river=payload.avoidCrossRiver,
    )
    return ApiResponse(
        data={
            "tripId": 1,
            "title": f"智迹·武汉 {days} 日定制行程",
            "city": "武汉",
            "daysCount": days,
            "prompt": payload.prompt,
            "optimizationMetrics": scheduled["optimizationMetrics"],
            "days": [
                {"dayIndex": i + 1, "nodes": day_nodes}
                for i, day_nodes in enumerate(scheduled["days"])
            ],
        },
        requestId=getattr(request.state, "request_id", ""),
    )


@router.post("/chat")
async def agent_chat(payload: AgentChatRequest) -> StreamingResponse:
    """SSE 流式多轮对话与局部重规划接口."""
    return StreamingResponse(
        stream_agent_chat(
            trip_id=payload.tripId,
            message=payload.message,
            current_day_focus=payload.currentDayFocus,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/extract-pois", response_model=ApiResponse[Dict[str, Any]])
async def extract_pois(payload: ExtractPoisRequest, request: Request) -> ApiResponse[Dict[str, Any]]:
    """接收小红书/游记文案抽取武汉地名并做别名消歧校验."""
    matched_names = extract_alias_candidates_fallback(payload.rawText)
    candidate_map = {item["name"]: item for item in _DEFAULT_WUHAN_CANDIDATES}
    verified = [candidate_map[name] for name in matched_names if name in candidate_map]
    return ApiResponse(
        data={
            "rawMatchedNames": matched_names,
            "verifiedPois": verified,
        },
        requestId=getattr(request.state, "request_id", ""),
    )
