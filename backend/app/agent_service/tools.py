"""AI 智能体 7 个标准空间与 LBS 工具 Schema 注册与分发器（成员 B 负责）."""

from typing import Any, Dict, List

AGENT_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_wuhan_weather",
            "description": "查询武汉市未来几日实时天气预报，判断是否需要启用雨天室内备选景点策略",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "minimum": 1, "maximum": 7, "default": 3}
                },
                "required": ["days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_wuhan_poi",
            "description": "从武汉本地 PostGIS 空间库与高德地图检索并校验真实景点、过早老字号或室内场馆坐标",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["keywords"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extract_and_verify_pois",
            "description": "从用户粘贴的小红书或游记文案中抽取武汉地名并经高德地理编码校验",
            "parameters": {
                "type": "object",
                "properties": {
                    "raw_text": {"type": "string", "description": "原始游记或攻略长文本"}
                },
                "required": ["raw_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cluster_and_schedule",
            "description": "对已校验的武汉景点 POI 执行防跨江空间聚类分天与单日 TSP 路径优化",
            "parameters": {
                "type": "object",
                "properties": {
                    "poi_ids": {"type": "array", "items": {"type": "string"}},
                    "days": {"type": "integer", "minimum": 1, "maximum": 7},
                    "avoid_cross_river": {"type": "boolean", "default": True},
                    "transport_mode": {
                        "type": "string",
                        "enum": ["transit", "driving", "walking"],
                        "default": "transit",
                    },
                },
                "required": ["poi_ids", "days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_nearby_food",
            "description": "围绕锚点景点周边 1km 缓冲区推荐符合用餐时段（如武汉过早/正餐）的高分餐厅",
            "parameters": {
                "type": "object",
                "properties": {
                    "anchor_lng": {"type": "number"},
                    "anchor_lat": {"type": "number"},
                    "meal_slot": {"type": "string", "enum": ["BREAKFAST", "LUNCH", "DINNER"]},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "radius_meters": {"type": "integer", "default": 1000},
                },
                "required": ["anchor_lng", "anchor_lat", "meal_slot"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_centroid_hotel",
            "description": "基于多日景点地理重心筛选距地铁站 <= 600m 且符合预算的住宿酒店",
            "parameters": {
                "type": "object",
                "properties": {
                    "trip_id": {"type": "integer"},
                    "max_price": {"type": "number", "default": 500.0},
                },
                "required": ["trip_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "replace_trip_node",
            "description": "在多轮对话中局部替换某一天的某个节点（如雨天改同片区室内馆）并仅重算该日路线",
            "parameters": {
                "type": "object",
                "properties": {
                    "trip_id": {"type": "integer"},
                    "day_index": {"type": "integer", "minimum": 1},
                    "old_node_id": {"type": "integer"},
                    "requirement": {"type": "string", "description": "替换要求，如 '雨天室内' 或 '同片区咖啡馆'"},
                },
                "required": ["trip_id", "day_index", "old_node_id", "requirement"],
            },
        },
    },
]
