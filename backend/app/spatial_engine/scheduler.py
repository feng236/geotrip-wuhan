"""「两江三镇」多目标路径规划与防跨江 TSP 优化引擎（成员 A 负责）.

综合考量四个核心维度：
1. 距离成本（高德道路距离或 1.35 倍测地线 + 武汉两江三镇跨江惩罚权重）
2. 时间预算（游览时长 + 市内通勤时间）
3. 门票成本（ticketPrice / estimatedCost 约束）
4. 个人偏好与推荐程度（rating 评分与标签匹配度加权筛选）
"""

import itertools
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.coord_transform import haversine_km  # noqa: E402
from app.spatial_engine.metrics import build_optimization_metrics, split_naive_days  # noqa: E402
from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback  # noqa: E402


def score_and_filter_pois(
    pois: List[Dict[str, Any]],
    preferences: Optional[List[str]] = None,
    max_budget: float = 2000.0,
    weights: Optional[Dict[str, float]] = None,
    max_items: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """根据距离/时间/成本/个人偏好与推荐度四维权重，对候选景点进行综合打分排序."""
    if not pois:
        return []

    w = weights or {"distance": 0.35, "time": 0.25, "cost": 0.20, "preference": 0.20}
    pref_set = set(preferences or [])

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for p in pois:
        rating = float(p.get("rating", 4.5)) / 5.0
        tags = set(p.get("tags", []))
        pref_match = 1.0 if not pref_set else min(1.0, len(tags & pref_set) / max(len(pref_set), 1) + 0.35)
        cost = float(p.get("ticketPrice", p.get("ticket_price", p.get("estimatedCost", 0.0))))
        cost_score = max(0.0, 1.0 - cost / max(max_budget * 0.15, 100.0))
        duration = int(p.get("visitDurationMin", p.get("visit_duration_min", 90)))
        time_score = max(0.2, 1.0 - max(duration - 90, 0) / 240.0)

        composite = (
            w.get("preference", 0.2) * (0.5 * rating + 0.5 * pref_match)
            + w.get("cost", 0.2) * cost_score
            + w.get("time", 0.25) * time_score
            + w.get("distance", 0.35) * rating
        )
        item = dict(p)
        item["compositeScore"] = round(composite, 3)
        scored.append((composite, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    result = [item for _, item in scored]
    if max_items is not None and max_items > 0:
        return result[:max_items]
    return result


def _build_distance_matrix(
    pois: List[Dict[str, Any]],
    avoid_cross_river: bool = True,
    cross_river_penalty_km: float = 15.0,
    road_factor: float = 1.35,
) -> List[List[float]]:
    """构建 N x N 跨江惩罚相异度矩阵."""
    n = len(pois)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(pois[i]["lng"], pois[i]["lat"], pois[j]["lng"], pois[j]["lat"]) * road_factor
            if avoid_cross_river and pois[i]["riverBank"] != pois[j]["riverBank"]:
                d += cross_river_penalty_km
            matrix[i][j] = matrix[j][i] = d
    return matrix


def _agglomerative_cluster(dist_matrix: List[List[float]], k: int) -> List[List[int]]:
    """基于预计算相异度矩阵的 Average-Linkage 凝聚层次聚类."""
    n = len(dist_matrix)
    k = max(1, min(k, n))
    clusters: List[List[int]] = [[i] for i in range(n)]

    while len(clusters) > k:
        best_pair = (0, 1)
        best_dist = float("inf")
        c_len = len(clusters)
        for a in range(c_len):
            for b in range(a + 1, c_len):
                total = sum(dist_matrix[i][j] for i in clusters[a] for j in clusters[b])
                avg_d = total / (len(clusters[a]) * len(clusters[b]))
                if avg_d < best_dist:
                    best_dist = avg_d
                    best_pair = (a, b)
        a_idx, b_idx = best_pair
        merged = clusters[a_idx] + clusters[b_idx]
        clusters = [c for idx, c in enumerate(clusters) if idx not in (a_idx, b_idx)]
        clusters.append(merged)

    return clusters


def _balance_clusters(
    clusters: List[List[int]], dist_matrix: List[List[float]], total_n: int
) -> List[List[int]]:
    """簇规模均衡微调：防止出现单日过挤或仅 1 个点."""
    k = len(clusters)
    if k <= 1 or total_n <= k:
        return clusters

    max_size = math.ceil(total_n / k) + 1
    min_size = max(1, total_n // k)

    for _ in range(total_n):
        sizes = [len(c) for c in clusters]
        if max(sizes) <= max_size and min(sizes) >= min_size:
            break
        big_idx = sizes.index(max(sizes))
        small_idx = sizes.index(min(sizes))
        if big_idx == small_idx or len(clusters[big_idx]) <= min_size:
            break

        best_node = None
        best_cost = float("inf")
        for node in clusters[big_idx]:
            cost = sum(dist_matrix[node][t] for t in clusters[small_idx]) / max(len(clusters[small_idx]), 1)
            if cost < best_cost:
                best_cost = cost
                best_node = node
        if best_node is None:
            break
        clusters[big_idx].remove(best_node)
        clusters[small_idx].append(best_node)

    return clusters


def solve_day_tsp(indices: List[int], raw_dist: List[List[float]]) -> List[int]:
    """求解单日开环最短游览顺序（点数 <= 7 精确枚举，> 7 最近邻 + 2-Opt）."""
    m = len(indices)
    if m <= 2:
        return list(indices)

    def path_cost(seq: Tuple[int, ...] | List[int]) -> float:
        return sum(raw_dist[seq[i]][seq[i + 1]] for i in range(len(seq) - 1))

    if m <= 7:
        return list(min(itertools.permutations(indices), key=path_cost))

    best_route: List[int] = []
    best_cost = float("inf")
    for start in indices:
        unvisited = set(indices) - {start}
        route = [start]
        while unvisited:
            last = route[-1]
            nxt = min(unvisited, key=lambda x: raw_dist[last][x])
            route.append(nxt)
            unvisited.remove(nxt)
        improved = True
        while improved:
            improved = False
            for i in range(1, len(route) - 1):
                for j in range(i + 1, len(route)):
                    candidate = route[:i] + route[i : j + 1][::-1] + route[j + 1 :]
                    if path_cost(candidate) + 1e-6 < path_cost(route):
                        route = candidate
                        improved = True
        c = path_cost(route)
        if c < best_cost:
            best_cost = c
            best_route = route
    return best_route


def _enrich_zones(pois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """补全片区与江岸属性."""
    enriched: List[Dict[str, Any]] = []
    for poi in pois:
        item = dict(poi)
        if not item.get("zoneCode") or not item.get("riverBank"):
            z_code, r_bank = infer_wuhan_zone_fallback(float(item["lng"]), float(item["lat"]))
            item["zoneCode"] = item.get("zoneCode") or z_code
            item["riverBank"] = item.get("riverBank") or r_bank
        enriched.append(item)
    return enriched


def plan_multi_day_trip(
    pois: List[Dict[str, Any]],
    days: int,
    avoid_cross_river: bool = True,
    cross_river_penalty_km: float = 15.0,
    weights: Optional[Dict[str, float]] = None,
    preferences: Optional[List[str]] = None,
    max_budget: float = 2000.0,
) -> Dict[str, Any]:
    """执行多目标评分筛选 + 武汉防跨江聚类分天 + 单日 TSP 路径优化."""
    if not pois:
        return {"days": [], "optimizationMetrics": {}}

    # 若传入偏好或权重，对候选点做综合评分标注
    ranked = score_and_filter_pois(
        pois, preferences=preferences, max_budget=max_budget, weights=weights
    )
    enriched = _enrich_zones(ranked)
    days = max(1, min(days, len(enriched)))

    dist_weight = (weights or {}).get("distance", 0.35)
    # 距离权重较高时相应放大跨江约束尺度
    effective_penalty = cross_river_penalty_km * (0.7 + dist_weight)
    penalty_matrix = _build_distance_matrix(
        enriched,
        avoid_cross_river=avoid_cross_river,
        cross_river_penalty_km=effective_penalty,
    )
    raw_matrix = _build_distance_matrix(enriched, avoid_cross_river=False, cross_river_penalty_km=0.0)

    clusters = _agglomerative_cluster(penalty_matrix, days)
    clusters = _balance_clusters(clusters, penalty_matrix, len(enriched))

    ordered_days: List[List[Dict[str, Any]]] = []
    for cluster in clusters:
        tsp_order = solve_day_tsp(cluster, raw_matrix)
        ordered_days.append([enriched[idx] for idx in tsp_order])

    ordered_days.sort(key=lambda nodes: (nodes[0]["riverBank"], nodes[0]["lng"]))

    naive_days = split_naive_days(_enrich_zones(pois), days)
    metrics = build_optimization_metrics(
        naive_days,
        ordered_days,
        algorithm_name=(
            "MultiObjective + ZoneConstrained-TSP"
            if avoid_cross_river
            else "EuclideanClustering + 2Opt-TSP"
        ),
    )

    return {
        "days": ordered_days,
        "optimizationMetrics": metrics,
    }
