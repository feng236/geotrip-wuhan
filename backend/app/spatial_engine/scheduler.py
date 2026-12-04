"""「两江三镇」防跨江约束空间聚类与单日 TSP 路径优化引擎（成员 A 负责）.

核心算法设计：
1. 相异度矩阵：D_ij = d_road(i, j) + lambda * I(bank_i != bank_j)
   其中 lambda 为跨江惩罚系数（默认 15.0 km），防止武昌/汉口/汉阳隔江点被误聚在同一天；
2. 凝聚层次聚类（Average Linkage）：基于预计算相异度矩阵合并最近簇至目标天数 K，并执行簇点数均衡微调；
3. 单日开环最短路径（TSP）：点位数 <= 7 时枚举求全局精确最优，> 7 时采用最近邻 + 2-Opt 局部搜索。
"""

import itertools
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.coord_transform import haversine_km  # noqa: E402
from app.spatial_engine.metrics import build_optimization_metrics, split_naive_days  # noqa: E402
from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback  # noqa: E402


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


def _agglomerative_cluster(
    dist_matrix: List[List[float]], k: int
) -> List[List[int]]:
    """基于预计算相异度矩阵的 Average-Linkage 凝聚层次聚类（零外部重型依赖）."""
    n = len(dist_matrix)
    k = max(1, min(k, n))
    clusters: List[List[int]] = [[i] for i in range(n)]

    while len(clusters) > k:
        best_pair = (0, 1)
        best_dist = float("inf")
        c_len = len(clusters)
        for a in range(c_len):
            for b in range(a + 1, c_len):
                # Average Linkage：两簇所有点对的平均相异度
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
    """簇规模均衡微调：防止出现某天点数过多而另一天仅 1 个点的极度失衡."""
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

        # 从大簇挑选到小簇平均相异度最小的点迁移过去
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
        best_seq = min(itertools.permutations(indices), key=path_cost)
        return list(best_seq)

    # 最近邻构造（尝试所有起点选最短开环路径）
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
        # 2-Opt 局部优化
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
    """补全缺失的武汉片区与江岸属性，避免入参未携带时报错."""
    enriched: List[Dict[str, Any]] = []
    for poi in pois:
        item = dict(poi)
        if not item.get("zoneCode") or not item.get("riverBank"):
            z_code, r_bank = infer_wuhan_zone_fallback(float(item["lng"]), float(item["lat"]))
            item.setdefault("zoneCode", z_code)
            item["riverBank"] = item.get("riverBank") or r_bank
            item["zoneCode"] = item["zoneCode"] or z_code
        enriched.append(item)
    return enriched


def plan_multi_day_trip(
    pois: List[Dict[str, Any]],
    days: int,
    avoid_cross_river: bool = True,
    cross_river_penalty_km: float = 15.0,
) -> Dict[str, Any]:
    """执行武汉防跨江聚类分天 + 单日 TSP 优化，并输出优化前后对比指标."""
    if not pois:
        return {"days": [], "optimizationMetrics": {}}

    enriched = _enrich_zones(pois)
    days = max(1, min(days, len(enriched)))

    penalty_matrix = _build_distance_matrix(
        enriched,
        avoid_cross_river=avoid_cross_river,
        cross_river_penalty_km=cross_river_penalty_km,
    )
    raw_matrix = _build_distance_matrix(enriched, avoid_cross_river=False, cross_river_penalty_km=0.0)

    clusters = _agglomerative_cluster(penalty_matrix, days)
    clusters = _balance_clusters(clusters, penalty_matrix, len(enriched))

    # 按每日首站经度或集群主流片区稳健排序
    ordered_days: List[List[Dict[str, Any]]] = []
    for cluster in clusters:
        tsp_order = solve_day_tsp(cluster, raw_matrix)
        ordered_days.append([enriched[idx] for idx in tsp_order])

    # 按天索引组装结构，尽量把武昌古城排在靠前天数便于演示一致性
    ordered_days.sort(key=lambda nodes: (nodes[0]["riverBank"], nodes[0]["lng"]))

    naive_days = split_naive_days(enriched, days)
    metrics = build_optimization_metrics(
        naive_days,
        ordered_days,
        algorithm_name=(
            "ZoneConstrainedClustering + 2Opt-TSP"
            if avoid_cross_river
            else "EuclideanClustering + 2Opt-TSP"
        ),
    )

    return {
        "days": ordered_days,
        "optimizationMetrics": metrics,
    }
