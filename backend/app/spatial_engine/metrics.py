import sys
from pathlib import Path
from typing import Any, Dict, List

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.spatial_engine.coord_transform import haversine_km


def compute_sequence_stats(
    days_pois: List[List[Dict[str, Any]]], road_factor: float = 1.35
) -> Dict[str, float]:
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
