"""空间排程优化对比指标计算器（成员 A 负责）.

定量统计「未优化基线顺序」与「地理聚类 + TSP 优化后」的总路程（km）、
跨江总次数以及里程降幅百分比，直接写入 trips.metrics_json 与个人报告实验。
跨江次数仅作观测指标，不参与路径惩罚。
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from db.coord_transform import haversine_km  # noqa: E402


def compute_sequence_stats(
    days_pois: List[List[Dict[str, Any]]], road_factor: float = 1.35
) -> Dict[str, float]:
    """计算给定分天序列的总估算路程（km）和总跨江次数."""
    total_km = 0.0
    cross_river_count = 0

    for day_nodes in days_pois:
        for idx in range(len(day_nodes) - 1):
            a, b = day_nodes[idx], day_nodes[idx + 1]
            dist = haversine_km(a["lng"], a["lat"], b["lng"], b["lat"]) * road_factor
            total_km += dist
            if a.get("riverBank") and b.get("riverBank") and a["riverBank"] != b["riverBank"]:
                cross_river_count += 1

    return {
        "distance_km": round(total_km, 2),
        "cross_river_count": cross_river_count,
    }


def split_naive_days(pois: List[Dict[str, Any]], days: int) -> List[List[Dict[str, Any]]]:
    """构造未优化基线：按原始输入顺序直接均分为 K 天."""
    buckets: List[List[Dict[str, Any]]] = [[] for _ in range(days)]
    for idx, poi in enumerate(pois):
        day_idx = min(days - 1, idx * days // max(len(pois), 1))
        buckets[day_idx].append(poi)
    return [b for b in buckets if b]


def build_optimization_metrics(
    naive_days: List[List[Dict[str, Any]]],
    optimized_days: List[List[Dict[str, Any]]],
    algorithm_name: str = "ZoneConstrainedClustering + 2Opt-TSP",
) -> Dict[str, Any]:
    """对比基线方案与优化方案，生成标准 optimizationMetrics 字段."""
    naive = compute_sequence_stats(naive_days)
    opt = compute_sequence_stats(optimized_days)

    naive_km = naive["distance_km"]
    opt_km = opt["distance_km"]
    reduction = round(((naive_km - opt_km) / naive_km * 100.0), 1) if naive_km > 0 else 0.0

    return {
        "naiveDistanceKm": naive_km,
        "optimizedDistanceKm": opt_km,
        "distanceReductionPct": max(0.0, reduction),
        "naiveCrossRiverCount": naive["cross_river_count"],
        "optimizedCrossRiverCount": opt["cross_river_count"],
        "algorithm": algorithm_name,
    }
