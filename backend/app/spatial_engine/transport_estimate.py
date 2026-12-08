"""交通费用规划口径。金额为行程估算，不是运营方报价。"""

from math import ceil, isfinite


def estimate_transport_cost(mode: str, distance_meters: float, people: int = 1,
                            provider_fare=None) -> dict:
    km = max(0.0, distance_meters / 1000)
    if mode == "walking" or km == 0:
        return {"estimatedCost": 0.0, "costStatus": "free", "costNote": "步行无交通票价"}
    if mode == "transit":
        try:
            fare = float(provider_fare or 0)
        except (TypeError, ValueError):
            fare = 0
        if isfinite(fare) and fare > 0:
            return {"estimatedCost": round(fare * people, 2), "costStatus": "provider_estimate",
                    "costNote": "按高德返回的单人公交方案参考价乘人数"}
        unit = 2 + ceil(max(0.0, km - 4) / 6)
        return {"estimatedCost": float(unit * people), "costStatus": "estimate",
                "costNote": "无方案票价，按距离分档估算公交费用，不代表实际票价"}
    vehicles = ceil(people / 4)
    fare = 10 + max(0.0, km - 3) * 2
    return {"estimatedCost": round(fare * vehicles, 2), "costStatus": "estimate",
            "costNote": f"按 {vehicles} 辆车的打车参考模型估算，不含停车、过路费或临时溢价"}
