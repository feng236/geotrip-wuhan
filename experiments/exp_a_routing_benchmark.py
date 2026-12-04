"""成员 A 个人报告专属实验：武汉三镇防跨江聚类算法 vs 基线对比脚本.

运行命令：
    python experiments/exp_a_routing_benchmark.py
"""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.spatial_engine.scheduler import plan_multi_day_trip  # noqa: E402


def run_benchmark() -> None:
    dataset_path = ROOT_DIR / "experiments" / "datasets" / "wuhan_sample_cases.json"
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))

    print("=" * 86)
    print(f"{'用例ID':<12} {'基线里程(km)':<12} {'普通聚类(km)':<12} {'防跨江算法(km)':<14} {'里程降幅':<10} {'跨江次数(基线→优化)'}")
    print("-" * 86)

    for case in cases:
        pois = case["pois"]
        days = case["days"]
        euclid_res = plan_multi_day_trip(pois, days=days, avoid_cross_river=False)
        zoned_res = plan_multi_day_trip(pois, days=days, avoid_cross_river=True)

        m_euc = euclid_res["optimizationMetrics"]
        m_zon = zoned_res["optimizationMetrics"]

        print(
            f"{case['case_id']:<14} "
            f"{m_zon['naiveDistanceKm']:<15.2f} "
            f"{m_euc['optimizedDistanceKm']:<15.2f} "
            f"{m_zon['optimizedDistanceKm']:<16.2f} "
            f"{m_zon['distanceReductionPct']:<10.1f}% "
            f"{m_zon['naiveCrossRiverCount']} → {m_zon['optimizedCrossRiverCount']}"
        )
    print("=" * 86)


if __name__ == "__main__":
    run_benchmark()
