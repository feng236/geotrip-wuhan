"""AI 一句话生成攻略（双模式）与小红书文案成图编排服务（成员 B 负责）."""

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.seed_helper import load_seed_pois  # noqa: E402
from app.agent_service.llm_client import LlmClient  # noqa: E402
from app.agent_service.travelogue_extractor import extract_alias_candidates_fallback  # noqa: E402
from app.core.deeplink import build_amap_marker_uri, build_ota_booking_links  # noqa: E402
from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402
from app.spatial_engine.vector_map import DAY_COLORS, render_route_svg  # noqa: E402
from app.spatial_engine.wuhan_geo import build_zone_summary, count_cross_river  # noqa: E402


def _assemble_formatted_days(
    raw_days: List[List[Dict[str, Any]]], transport_mode: str = "transit"
) -> Dict[str, Any]:
    """统一将分天节点封装为包含门票、游览时长、攻略建议、高德链接与预算汇总的结构."""
    from db.coord_transform import haversine_km

    formatted_days: List[Dict[str, Any]] = []
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    summary_lines: List[str] = []
    speed_kmh = {"walking": 4.5, "transit": 24.0, "driving": 32.0}.get(transport_mode, 24.0)

    for d_idx, day_nodes in enumerate(raw_days, start=1):
        color = DAY_COLORS[(d_idx - 1) % len(DAY_COLORS)]
        out_nodes: List[Dict[str, Any]] = []
        current_min = 9 * 60
        day_names: List[str] = []

        for s_idx, node in enumerate(day_nodes, start=1):
            lng, lat = float(node["lng"]), float(node["lat"])
            ticket = float(node.get("ticket_price", node.get("ticketPrice", 0.0)))
            est = float(node.get("avg_cost", node.get("estimatedCost", ticket)))
            duration = int(node.get("visit_duration_min", node.get("visitDurationMin", 90)))
            guide = node.get("guide_text") or node.get("guideText") or "推荐按顺序游览，注意开放时间。"
            node_type = node.get("category") or node.get("nodeType", "SCENIC")
            if node_type == "BREAKFAST":
                node_type = "FOOD"

            if node_type == "FOOD":
                breakdown["food"] += est
            elif node_type == "HOTEL":
                breakdown["hotel"] += est
            else:
                breakdown["scenic"] += max(ticket, est)

            next_route = None
            if s_idx < len(day_nodes):
                nxt = day_nodes[s_idx]
                dist_km = haversine_km(lng, lat, float(nxt["lng"]), float(nxt["lat"])) * 1.35
                dur_min = max(4, int(dist_km / speed_kmh * 60))
                breakdown["transport"] += round(dist_km * 1.2, 1)
                next_route = {
                    "mode": transport_mode,
                    "distanceMeters": int(dist_km * 1000),
                    "durationMin": dur_min,
                    "polyline": f"{lng:.6f},{lat:.6f};{float(nxt['lng']):.6f},{float(nxt['lat']):.6f}",
                }

            start_str = f"{(current_min // 60) % 24:02d}:{current_min % 60:02d}"
            current_min += duration + (next_route["durationMin"] if next_route else 0)
            day_names.append(node["name"])

            out_nodes.append(
                {
                    "sortOrder": s_idx,
                    "poiId": node.get("amap_poi_id") or node.get("poiId", ""),
                    "nodeType": node_type,
                    "mealSlot": node.get("mealSlot", "NONE"),
                    "name": node["name"],
                    "zoneCode": node.get("zoneCode", ""),
                    "address": node.get("address", ""),
                    "location": {"lng": lng, "lat": lat},
                    "startTime": start_str,
                    "visitDurationMin": duration,
                    "ticketPrice": ticket,
                    "estimatedCost": est,
                    "guideText": guide,
                    "navUri": build_amap_marker_uri(lng, lat, node["name"]),
                    "bookingLinks": build_ota_booking_links(node["name"], node_type),
                    "nextRoute": next_route,
                }
            )

        zone_summary = build_zone_summary(out_nodes)
        summary_lines.append(f"【Day {d_idx} {zone_summary}】{' → '.join(day_names)}")
        formatted_days.append(
            {
                "dayIndex": d_idx,
                "dayColor": color,
                "zoneSummary": zone_summary,
                "crossRiverCount": count_cross_river(out_nodes),
                "nodes": out_nodes,
            }
        )

    total_est = round(sum(breakdown.values()), 2)
    return {
        "days": formatted_days,
        "summaryText": "\n".join(summary_lines),
        "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
        "estimatedTotalCost": total_est,
    }


def _match_seed_pois(keywords: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """从内置武汉空间节点中按关键字匹配真实景点（含坐标、门票、时长与攻略文字）."""
    all_pois = load_seed_pois()
    scenic_pool = [p for p in all_pois if p.get("category") in ("SCENIC", "BREAKFAST")]
    if not keywords:
        return [p for p in all_pois if p.get("category") == "SCENIC"][:8]

    matched: List[Dict[str, Any]] = []
    seen = set()
    for kw in keywords:
        for p in scenic_pool:
            if kw in p["name"] or p["name"] in kw:
                if p["name"] not in seen:
                    seen.add(p["name"])
                    matched.append(p)
                    break
    return matched or [p for p in all_pois if p.get("category") == "SCENIC"][:6]


async def generate_guide_by_prompt(
    prompt: str,
    plan_mode: str = "spatial_algo",
    transport_mode: str = "transit",
    avoid_cross_river: bool = True,
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """一句话生成游玩攻略：支持 ai_direct（AI直接设路线）与 spatial_algo（调用空间算法规划）."""
    days = 2 if ("2天" in prompt or "两日" in prompt) else 3
    budget = 2000.0
    preferences: List[str] = []
    for tag in ("历史文化", "过早", "赏樱", "父母友好", "拍照", "夜景"):
        if tag in prompt or (tag == "父母友好" and "父母" in prompt):
            preferences.append(tag)

    llm = LlmClient()
    keywords: List[str] = []
    if llm.is_configured():
        try:
            sys_msg = (
                "你是武汉旅游规划专家，请解析用户需求输出 JSON："
                '{"days": 3, "budget": 2000, "keywords": ["黄鹤楼公园", "湖北省博物馆", ...], "preferences": ["过早"]}'
            )
            parsed = await llm.complete_json(sys_msg, prompt)
            days = int(parsed.get("days", days))
            budget = float(parsed.get("budget", budget))
            keywords = list(parsed.get("keywords", []))
            preferences = list(parsed.get("preferences", preferences))
        except Exception:
            pass

    if not keywords:
        # 根据关键词规则匹配本地高质量景点空间节点
        keywords = extract_alias_candidates_fallback(prompt)

    candidate_pois = _match_seed_pois(keywords)

    if plan_mode == "ai_direct":
        # 模式 A：由 AI/模板直接顺序切分路线（不启用防跨江聚类，方便与算法对比）
        buckets: List[List[Dict[str, Any]]] = [[] for _ in range(min(days, len(candidate_pois)))]
        for i, p in enumerate(candidate_pois):
            buckets[i % len(buckets)].append(p)
        raw_days = [b for b in buckets if b]
        metrics = {
            "naiveDistanceKm": 0.0,
            "optimizedDistanceKm": 0.0,
            "distanceReductionPct": 0.0,
            "naiveCrossRiverCount": 0,
            "optimizedCrossRiverCount": 0,
            "algorithm": "AI-Direct-Sequential",
        }
    else:
        # 模式 B：调用模块 2（内置多目标权重 + 防跨江聚类 TSP 算法）
        planned = plan_multi_day_trip(
            candidate_pois,
            days=days,
            avoid_cross_river=avoid_cross_river,
            weights=weights,
            preferences=preferences,
            max_budget=budget,
        )
        raw_days = planned["days"]
        metrics = planned["optimizationMetrics"]

    assembled = _assemble_formatted_days(raw_days, transport_mode=transport_mode)
    title = f"智迹·武汉 {len(assembled['days'])} 日游攻略（{plan_mode}）"
    svg_str = render_route_svg(assembled["days"], title=title)

    return {
        "title": title,
        "planMode": plan_mode,
        "summaryText": assembled["summaryText"],
        "optimizationMetrics": metrics,
        "budgetSummary": {
            "totalBudget": budget,
            "estimatedTotalCost": assembled["estimatedTotalCost"],
            "isOverBudget": assembled["estimatedTotalCost"] > budget,
            "breakdown": assembled["breakdown"],
        },
        "vectorMapSvg": svg_str,
        "days": assembled["days"],
    }


async def convert_xiaohongshu_to_map(
    raw_text: str,
    days_count: int = 2,
    transport_mode: str = "transit",
) -> Dict[str, Any]:
    """小红书文案成图：抽地名 -> 消歧校验 -> 空间排程 -> 生成表格/文本/矢量图/高德连接."""
    extracted_names = extract_alias_candidates_fallback(raw_text)
    llm = LlmClient()
    if llm.is_configured():
        try:
            sys_msg = (
                "从以下小红书武汉攻略文本中抽取具体景点或过早店名称，输出 JSON："
                '{"places": ["黄鹤楼公园", "湖北省博物馆"]}'
            )
            parsed = await llm.complete_json(sys_msg, raw_text)
            for name in parsed.get("places", []):
                if name not in extracted_names:
                    extracted_names.append(name)
        except Exception:
            pass

    matched_pois = _match_seed_pois(extracted_names)
    planned = plan_multi_day_trip(matched_pois, days=days_count, avoid_cross_river=True)
    assembled = _assemble_formatted_days(planned["days"], transport_mode=transport_mode)
    title = f"小红书提取 · 武汉 {len(assembled['days'])} 日成图"
    svg_str = render_route_svg(assembled["days"], title=title)

    return {
        "title": title,
        "planMode": "xiaohongshu",
        "extractedNames": extracted_names,
        "summaryText": assembled["summaryText"],
        "optimizationMetrics": planned["optimizationMetrics"],
        "budgetSummary": {
            "totalBudget": 2000.0,
            "estimatedTotalCost": assembled["estimatedTotalCost"],
            "isOverBudget": False,
            "breakdown": assembled["breakdown"],
        },
        "vectorMapSvg": svg_str,
        "days": assembled["days"],
    }
