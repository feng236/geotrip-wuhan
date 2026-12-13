import itertools
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.spatial_engine.coord_transform import haversine_km
from app.spatial_engine.metrics import build_optimization_metrics, split_naive_days
from app.spatial_engine.transport_estimate import estimate_transport_cost
from app.spatial_engine.wuhan_geo import infer_wuhan_zone_fallback


def score_and_filter_pois(
    pois: List[Dict[str, Any]],
    preferences: Optional[List[str]] = None,
    max_budget: float = 2000.0,
    weights: Optional[Dict[str, float]] = None,
    max_items: Optional[int] = None,
) -> List[Dict[str, Any]]:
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
    road_factor: float = 1.35,
) -> List[List[float]]:
    n = len(pois)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(pois[i]["lng"], pois[i]["lat"], pois[j]["lng"], pois[j]["lat"]) * road_factor
            matrix[i][j] = matrix[j][i] = d
    return matrix


def _agglomerative_cluster(dist_matrix: List[List[float]], k: int) -> List[List[int]]:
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


def _size_bounds(total_n: int, k: int) -> Tuple[int, int]:
    if k <= 0:
        return (1, max(total_n, 1))
    return (max(1, total_n // k), math.ceil(total_n / k) + 1)


def _balance_clusters(
    clusters: List[List[int]], dist_matrix: List[List[float]], total_n: int
) -> List[List[int]]:
    k = len(clusters)
    if k <= 1 or total_n <= k:
        return clusters

    min_size, max_size = _size_bounds(total_n, k)

    for _ in range(total_n):
        sizes = [len(c) for c in clusters]
        if max(sizes) <= max_size and min(sizes) >= min_size:
            break
        big_idx = sizes.index(max(sizes))
        small_idx = sizes.index(min(sizes))
        if big_idx == small_idx or len(clusters[big_idx]) <= min_size:
            break

        best_node = None
        best_delta = float("inf")
        for node in clusters[big_idx]:
            leave = sum(dist_matrix[node][t] for t in clusters[big_idx] if t != node)
            join = sum(dist_matrix[node][t] for t in clusters[small_idx])
            delta = join - leave
            if delta < best_delta:
                best_delta = delta
                best_node = node
        if best_node is None:
            break
        clusters[big_idx].remove(best_node)
        clusters[small_idx].append(best_node)

    return clusters


def _cluster_path_cost(nodes: List[int], dist_matrix: List[List[float]]) -> float:
    m = len(nodes)
    if m <= 1:
        return 0.0
    if m <= 5:
        return min(
            sum(dist_matrix[seq[i]][seq[i + 1]] for i in range(m - 1))
            for seq in itertools.permutations(nodes)
        )
    seq = solve_day_tsp(nodes, dist_matrix, exact_limit=5)
    return sum(dist_matrix[seq[i]][seq[i + 1]] for i in range(len(seq) - 1))


def _refine_clusters(
    clusters: List[List[int]],
    dist_matrix: List[List[float]],
    min_size: int,
    max_size: int,
    max_passes: int = 12,
) -> List[List[int]]:
    out = [list(c) for c in clusters]
    k = len(out)
    if k <= 1:
        return out

    cache: Dict[Tuple[int, ...], float] = {}

    def cost(nodes: List[int]) -> float:
        key = tuple(sorted(nodes))
        if key not in cache:
            cache[key] = _cluster_path_cost(nodes, dist_matrix)
        return cache[key]

    base = [cost(c) for c in out]

    for _ in range(max_passes):
        best_gain = 1e-9
        best_move: Optional[Tuple[str, int, int, int, Optional[int]]] = None

        for a in range(k):
            for b in range(k):
                if a == b or len(out[a]) - 1 < min_size or len(out[b]) + 1 > max_size:
                    continue
                for x in out[a]:
                    na = [t for t in out[a] if t != x]
                    nb = out[b] + [x]
                    gain = base[a] + base[b] - cost(na) - cost(nb)
                    if gain > best_gain:
                        best_gain = gain
                        best_move = ("move", a, b, x, None)

        for a in range(k):
            for b in range(a + 1, k):
                for x in out[a]:
                    for y in out[b]:
                        na = [y if t == x else t for t in out[a]]
                        nb = [x if t == y else t for t in out[b]]
                        gain = base[a] + base[b] - cost(na) - cost(nb)
                        if gain > best_gain:
                            best_gain = gain
                            best_move = ("swap", a, b, x, y)

        if best_move is None:
            break

        kind, a, b, x, y = best_move
        out[a].remove(x)
        if kind == "move":
            out[b].append(x)
        else:
            out[b].remove(y)
            out[b].append(x)
            out[a].append(y)
        base[a] = cost(out[a])
        base[b] = cost(out[b])

    return out


def solve_day_tsp(
    indices: List[int], raw_dist: List[List[float]], exact_limit: int = 7
) -> List[int]:
    m = len(indices)
    if m <= 2:
        return list(indices)

    def path_cost(seq: Tuple[int, ...] | List[int]) -> float:
        return sum(raw_dist[seq[i]][seq[i + 1]] for i in range(len(seq) - 1))

    if m <= exact_limit:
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
    enriched: List[Dict[str, Any]] = []
    for poi in pois:
        item = dict(poi)
        if not item.get("zoneCode") or not item.get("riverBank"):
            z_code, r_bank = infer_wuhan_zone_fallback(float(item["lng"]), float(item["lat"]))
            item["zoneCode"] = item.get("zoneCode") or z_code
            item["riverBank"] = item.get("riverBank") or r_bank
        enriched.append(item)
    return enriched


def order_fixed_stops(nodes, origin=None, destination=None):
    if not nodes:
        return []
    def distance(a, b):
        return haversine_km(float(a["lng"]), float(a["lat"]), float(b["lng"]), float(b["lat"]))
    def cost(route):
        return (sum(distance(a, b) for a, b in zip(route, route[1:]))
                + (distance(origin, route[0]) if origin else 0)
                + (distance(route[-1], destination) if destination else 0))
    if len(nodes) <= 7:
        return list(min(itertools.permutations(nodes), key=cost))
    route = list(nodes)
    for _ in range(3):
        for i in range(len(route) - 1):
            for j in range(i + 2, len(route) + 1):
                candidate = route[:i] + list(reversed(route[i:j])) + route[j:]
                if cost(candidate) < cost(route):
                    route = candidate
    return route


def _constrain_days(ordered, days, constraints, origin, destination, transport_mode, visit_limit):
    groups = [list(day) for day in ordered]
    def proximity(day, anchor):
        return min(haversine_km(float(anchor["lng"]), float(anchor["lat"]),
                               float(n["lng"]), float(n["lat"])) for n in day)
    if origin and groups:
        first = min(range(len(groups)), key=lambda i: proximity(groups[i], origin))
        groups.insert(0, groups.pop(first))
    groups.extend([] for _ in range(days - len(groups)))
    candidates = [i for i in range(1, len(groups)) if groups[i]]
    if destination and candidates:
        last = min(candidates, key=lambda i: proximity(groups[i], destination))
        groups.append(groups.pop(last))
    settings = {c["dayIndex"]: c for c in constraints or []}
    def minutes(value):
        hour, minute = map(int, value.split(":"))
        return hour * 60 + minute
    carry, result = [], []
    for index, group in enumerate(groups):
        setting = settings.get(index + 1, {})
        mode = setting.get("transportMode") or transport_mode
        speed = {"walking": 4.5, "transit": 24, "driving": 32}[mode]
        start = minutes(setting.get("availableFrom") or (origin.get("departureTime", "09:00")
                        if index == 0 and origin else "09:00"))
        finish = minutes(setting.get("availableUntil") or "18:00")
        end = destination if index == days - 1 else None
        if end and end.get("arriveBy"):
            finish = min(finish, minutes(end["arriveBy"]))
        previous = origin if index == 0 else None
        route = order_fixed_stops(carry + group, previous, end)
        carry, kept, visit = [], [], 0
        cursor = start
        def travel(a, b):
            return math.ceil(haversine_km(float(a["lng"]), float(a["lat"]),
                float(b["lng"]), float(b["lat"])) * 1.35 / speed * 60) if a and b else 0
        for node in route:
            duration = _visit_minutes(node)
            arrival = cursor + travel(previous, node)
            if cursor < 12 * 60 + 30 and arrival + duration > 12 * 60 + 30 and start < 11 * 60 + 45:
                arrival = max(cursor, 11 * 60 + 45) + 35 + travel(previous, node)
            if arrival + duration + travel(node, end) <= finish and visit + duration <= visit_limit:
                kept.append(node)
                cursor, previous, visit = arrival + duration, node, visit + duration
            else:
                carry.append(node)
        result.append(kept)
    return result, carry


def plan_multi_day_trip(
    pois: List[Dict[str, Any]],
    days: int,
    weights: Optional[Dict[str, float]] = None,
    preferences: Optional[List[str]] = None,
    max_budget: float = 2000.0,
    max_daily_visit_min: int = 540,
    mount_meals: bool = True,
    transport_mode: str = "transit",
    people: int = 1,
    include_hotel_in_budget: bool = True,
    day_constraints: Optional[List[Dict[str, Any]]] = None,
    origin: Optional[Dict[str, Any]] = None,
    destination: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not pois:
        return {"days": [], "optimizationMetrics": {}, "selectionSummary": {}}

    scenic_pool, breakfast_pool, food_pool, hotel_pool = _split_kinds(pois)

    ranked = score_and_filter_pois(
        scenic_pool, preferences=preferences, max_budget=max_budget, weights=weights
    )
    enriched_pool = _enrich_zones(ranked)

    day_cap = _cap_per_day(enriched_pool, max_daily_visit_min)
    kept, ticket_used, ticket_budget = _select_within_budget(
        enriched_pool, days, day_cap, max_budget, breakfast_pool, food_pool, hotel_pool,
        people=people, transport_mode=transport_mode, include_hotel=include_hotel_in_budget,
        mount_meals=mount_meals, day_constraints=day_constraints,
    )
    if not kept:
        kept = enriched_pool[: max(days, 1)]
        ticket_used = sum(_ticket_price(p) for p in kept)
    days = days if day_constraints or origin or destination else max(1, min(days, len(kept)))

    min_keep = max(days, 1)

    def build(selected: List[Dict[str, Any]]) -> Dict[str, Any]:
        penalty_matrix = _build_distance_matrix(selected)
        clusters = _agglomerative_cluster(penalty_matrix, min(days, len(selected)))
        clusters = _balance_clusters(clusters, penalty_matrix, len(selected))
        min_size, max_size = _size_bounds(len(selected), len(clusters))
        clusters = _refine_clusters(clusters, penalty_matrix, min_size, max_size)
        clusters = _enforce_daily_cap(clusters, days, day_cap, selected, penalty_matrix)
        kept_n = sum(len(c) for c in clusters)
        lo, hi = _size_bounds(kept_n, len(clusters))
        clusters = _refine_clusters(clusters, penalty_matrix, lo, hi)

        ordered: List[List[Dict[str, Any]]] = []
        for cluster in clusters:
            ordered.append([selected[i] for i in solve_day_tsp(cluster, penalty_matrix)])
        ordered = [d for d in ordered if d]
        ordered.sort(key=lambda nodes: (nodes[0].get("riverBank", ""), nodes[0]["lng"]))
        omitted = []
        if day_constraints or origin or destination:
            ordered, omitted = _constrain_days(ordered, days, day_constraints, origin, destination,
                                               transport_mode, max_daily_visit_min)

        meals_est = _estimate_fixed_cost(len(ordered), breakfast_pool, food_pool, None,
                                         people=people, transport_mode=transport_mode, mount_meals=mount_meals,
                                         day_constraints=day_constraints)
        hotel_pick = _pick_hotel(
            hotel_pool,
            ordered,
            days=len(ordered),
            max_budget=max_budget,
            meal_total=meals_est["mealTotal"],
            transport_total=meals_est["transportTotal"],
        )
        mounted = [
            _mount_day_extras(
                day_nodes,
                breakfast_pool,
                food_pool,
                hotel_pick,
                idx == len(ordered) - 1,
                mount_meals,
            )
            for idx, day_nodes in enumerate(ordered)
        ]
        return {
            "days": mounted,
            "ordered_days": ordered,
            "hotel": hotel_pick,
            "omitted": omitted,
            "cost": _trip_cost(mounted, transport_mode=transport_mode, people=people,
                               include_hotel=include_hotel_in_budget, day_constraints=day_constraints),
        }

    built = build(kept)
    guard = 0
    while built["cost"]["total"] > float(max_budget) and len(kept) > min_keep and guard < 60:
        costly = [
            p for p in kept
            if _ticket_price(p) > 0 or _node_cost(p) > 0
        ]
        drop = min(
            costly or kept,
            key=lambda p: (
                float(p.get("compositeScore", 0.0)),
                -(_ticket_price(p) + _node_cost(p)),
            ),
        )
        kept = [p for p in kept if p is not drop]
        built = build(kept)
        guard += 1

    with_extras = built["days"]
    ordered_days = built["ordered_days"]
    scheduled_names = {node["name"] for day in ordered_days for node in day}
    kept = [node for node in kept if node["name"] in scheduled_names]
    hotel = built["hotel"]
    cost = built["cost"]

    naive_days = split_naive_days(_enrich_zones(kept), len(ordered_days))
    metrics = build_optimization_metrics(
        naive_days,
        ordered_days,
        algorithm_name="MultiObjective + EuclideanClustering-TSP",
    )

    fixed = _estimate_fixed_cost(len(ordered_days), breakfast_pool, food_pool, hotel,
                                 people=people, transport_mode=transport_mode, mount_meals=mount_meals,
                                 include_hotel=include_hotel_in_budget, day_constraints=day_constraints)
    estimated_total = cost["total"]
    over = round(max(0.0, estimated_total - float(max_budget)), 2)

    return {
        "days": with_extras,
        "optimizationMetrics": metrics,
        "selectionSummary": {
            "candidateCount": len(pois),
            "selectedScenicCount": len(kept),
            "pointsPerDayCap": day_cap,
            "maxDailyVisitMin": int(max_daily_visit_min),
            "dailyAveragePoints": round(len(kept) / max(len(ordered_days), 1), 1),
            "ticketBudget": ticket_budget,
            "ticketUsed": cost["breakdown"]["scenic"],
            "estimatedFixedCost": fixed,
            "estimatedTotalCost": estimated_total,
            "maxBudget": float(max_budget),
            "isWithinBudget": over <= 0,
            "overBudget": over,
            "budgetAdvice": (
                ""
                if over <= 0
                else f"已知费用超预算约 {over:.2f} 元。可减少收费景点、调整出行方式或提高预算。"
            ),
            "hotel": (hotel or {}).get("name", ""),
            "unscheduledPlaces": [{"name": n["name"], "reason": "到达、返程或每日可用时段内无法安排"}
                                  for n in built["omitted"]],
            "mealNodeCount": cost["mealNodeCount"],
        },
    }


DAY_START_MIN = 9 * 60
DEFAULT_TRANSIT_MIN = 22
MEAL_BREAKFAST_MIN = 40
MEAL_LUNCH_MIN = 55
DEFAULT_BREAKFAST_COST = 25.0
DEFAULT_LUNCH_COST = 60.0
DEFAULT_HOTEL_COST = 300.0
DEFAULT_DAILY_TRANSPORT_COST = 45.0


def _kind(node: Dict[str, Any]) -> str:
    kind = str(node.get("nodeType") or node.get("category") or "SCENIC").upper()
    return "FOOD" if kind == "BREAKFAST" else kind


def _ticket_price(node: Dict[str, Any]) -> float:
    evidence = (node.get("poiFacts") or {}).get("ticket") or {}
    if evidence.get("status") in {"verified", "free", "reference", "not_applicable", "unknown"}:
        return float(evidence.get("amount") or 0.0)
    return float(node.get("ticketPrice", node.get("ticket_price", 0.0)) or 0.0)


def _visit_minutes(node: Dict[str, Any]) -> int:
    return int(node.get("visitDurationMin", node.get("visit_duration_min", 90)) or 90)


def _node_cost(node: Dict[str, Any]) -> float:
    estimate = float(node.get("avg_cost", node.get("estimatedCost", 0.0)) or 0.0)
    evidence = (node.get("poiFacts") or {}).get("ticket") or {}
    recorded_ticket = float(node.get("ticket_price", node.get("ticketPrice", 0.0)) or 0.0)
    if evidence.get("status") in {"verified", "free", "reference"} and math.isclose(estimate, recorded_ticket):
        return _ticket_price(node)
    return estimate


def _split_kinds(
    pois: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    scenic: List[Dict[str, Any]] = []
    breakfasts: List[Dict[str, Any]] = []
    foods: List[Dict[str, Any]] = []
    hotels: List[Dict[str, Any]] = []
    for p in pois:
        raw = str(p.get("nodeType") or p.get("category") or "SCENIC").upper()
        if raw == "HOTEL":
            hotels.append(p)
        elif raw == "BREAKFAST":
            breakfasts.append(p)
        elif raw == "FOOD":
            foods.append(p)
        else:
            scenic.append(p)

    if not (breakfasts and foods and hotels):
        try:
            from app.services.pois import load_seed_pois

            seed = load_seed_pois()
            if not breakfasts:
                breakfasts = [p for p in seed if p.get("category") == "BREAKFAST"]
            if not foods:
                foods = [p for p in seed if p.get("category") == "FOOD"]
            if not hotels:
                hotels = [p for p in seed if p.get("category") == "HOTEL"]
        except Exception:
            pass

    return (scenic or list(pois), breakfasts, foods, hotels)


def _cap_per_day(scenic: List[Dict[str, Any]], max_daily_visit_min: int) -> int:
    usable = max(180, int(max_daily_visit_min) - MEAL_BREAKFAST_MIN - MEAL_LUNCH_MIN)
    if not scenic:
        return 3
    avg_slot = sum(_visit_minutes(p) + DEFAULT_TRANSIT_MIN for p in scenic) / len(scenic)
    return max(2, int(usable / max(avg_slot, 30.0) + 0.25))


def _median(values: List[float], default: float) -> float:
    clean = sorted(v for v in values if v > 0)
    if not clean:
        return default
    mid = len(clean) // 2
    return clean[mid] if len(clean) % 2 else (clean[mid - 1] + clean[mid]) / 2


def _select_within_budget(
    ranked: List[Dict[str, Any]],
    days: int,
    day_cap: int,
    max_budget: float,
    breakfasts: List[Dict[str, Any]],
    foods: List[Dict[str, Any]],
    hotels: List[Dict[str, Any]],
    *, people: int = 1, transport_mode: str = "transit", include_hotel: bool = True,
    mount_meals: bool = True,
    day_constraints: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], float, float]:
    quota = max(days * day_cap, days)
    fixed = _estimate_fixed_cost(days, breakfasts, foods, _pick_hotel(hotels, [], days),
                                 people=people, transport_mode=transport_mode, include_hotel=include_hotel,
                                 mount_meals=mount_meals, day_constraints=day_constraints)
    ticket_budget = max(float(max_budget) - fixed["mealTotal"] - fixed["hotelTotal"]
                        - fixed["transportTotal"], 0.0)

    kept: List[Dict[str, Any]] = []
    spent = 0.0
    for poi in ranked[:quota]:
        price = _ticket_price(poi) * people
        if price <= 0 or spent + price <= ticket_budget:
            kept.append(poi)
            spent += price
    if len(kept) < days:
        kept = ranked[:days]
        spent = sum(_ticket_price(p) * people for p in kept)
    return kept, spent, round(ticket_budget, 2)


def _enforce_daily_cap(
    clusters: List[List[int]],
    days: int,
    cap: int,
    scenic: List[Dict[str, Any]],
    dist_matrix: Optional[List[List[float]]] = None,
) -> List[List[int]]:
    out = [list(c) for c in clusters]
    while len(out) < days:
        out.append([])

    for _ in range(len(scenic) * 2):
        over = [i for i, c in enumerate(out) if len(c) > cap]
        if not over:
            break
        big = max(over, key=lambda i: len(out[i]))
        worst = min(out[big], key=lambda i: float(scenic[i].get("compositeScore", 0.0)))
        candidates = [i for i in range(len(out)) if i != big and len(out[i]) < cap]
        if not candidates:
            out[big].remove(worst)
            continue
        if dist_matrix is not None:
            target = min(
                candidates,
                key=lambda i: (
                    sum(dist_matrix[worst][t] for t in out[i]) / max(len(out[i]), 1),
                    len(out[i]),
                ),
            )
        else:
            target = min(candidates, key=lambda i: len(out[i]))
        out[big].remove(worst)
        out[target].append(worst)
    return [c for c in out if c]


def _estimate_fixed_cost(
    days: int,
    breakfasts: List[Dict[str, Any]],
    foods: List[Dict[str, Any]],
    hotel: Optional[Dict[str, Any]],
    *, people: int = 1, transport_mode: str = "transit", include_hotel: bool = True,
    mount_meals: bool = True,
    day_constraints: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, float]:
    breakfast_unit = _median([_node_cost(b) for b in breakfasts], DEFAULT_BREAKFAST_COST)
    lunch_unit = _median([_node_cost(f) for f in foods], DEFAULT_LUNCH_COST)
    meal_per_day = (breakfast_unit + lunch_unit) * people if mount_meals else 0
    hotel_unit = _node_cost(hotel) if hotel else DEFAULT_HOTEL_COST
    nights = max(days - 1, 0)
    modes = {c["dayIndex"]: c.get("transportMode") or transport_mode for c in day_constraints or []}
    return {
        "mealPerDay": round(meal_per_day, 2),
        "mealTotal": round(meal_per_day * days, 2),
        "hotelPerNight": round(hotel_unit, 2),
        "hotelNights": nights,
        "hotelTotal": round(hotel_unit * nights * math.ceil(people / 2), 2) if include_hotel else 0,
        "transportTotal": round(sum(_estimated_daily_transport(modes.get(i, transport_mode), 1, people)
                                    for i in range(1, days + 1)), 2),
    }


def _estimated_daily_transport(mode, days, people):
    if mode == "walking":
        return 0.0
    return round(estimate_transport_cost(mode, 5000, people)["estimatedCost"] * 2 * days, 2)


def _trip_cost(
    days: List[List[Dict[str, Any]]],
    road_factor: float = 1.35,
    *, transport_mode: str = "transit", people: int = 1, include_hotel: bool = True,
    day_constraints: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    breakdown = {"scenic": 0.0, "food": 0.0, "hotel": 0.0, "transport": 0.0}
    meal_nodes = 0
    charged_hotels = set()
    day_modes = {c["dayIndex"]: c.get("transportMode") or transport_mode for c in day_constraints or []}
    for day_index, day in enumerate(days, 1):
        for idx, node in enumerate(day):
            kind = _kind(node)
            ticket = _ticket_price(node)
            est = _node_cost(node) or ticket
            if kind in {"FOOD", "BREAKFAST"}:
                breakdown["food"] += est * people
                meal_nodes += 1
            elif kind == "HOTEL":
                key = node.get("poiId") or node.get("amap_poi_id") or node.get("name")
                if include_hotel and key not in charged_hotels:
                    breakdown["hotel"] += est * math.ceil(people / 2) * max(0, len(days) - 1)
                    charged_hotels.add(key)
            else:
                breakdown["scenic"] += max(ticket, est) * people
            if idx < len(day) - 1:
                nxt = day[idx + 1]
                dist = haversine_km(
                    float(node["lng"]), float(node["lat"]),
                    float(nxt["lng"]), float(nxt["lat"]),
                ) * road_factor
                breakdown["transport"] += estimate_transport_cost(
                    day_modes.get(day_index, transport_mode), dist * 1000, people
                )["estimatedCost"]
    return {
        "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
        "total": round(sum(breakdown.values()), 2),
        "mealNodeCount": meal_nodes,
    }


def _pick_hotel(
    hotels: List[Dict[str, Any]],
    ordered_days: List[List[Dict[str, Any]]],
    days: int = 1,
    max_budget: Optional[float] = None,
    meal_total: float = 0.0,
    transport_total: float = 0.0,
) -> Optional[Dict[str, Any]]:
    if not hotels or days <= 1:
        return None

    nights = days - 1
    price_cap: Optional[float] = None
    if max_budget is not None:
        price_cap = (float(max_budget) - meal_total - transport_total) / nights

    def unit(h: Dict[str, Any]) -> float:
        return _node_cost(h) or DEFAULT_HOTEL_COST

    pool = sorted(hotels, key=unit)
    banks: Dict[str, int] = {}
    for day in ordered_days:
        for node in day:
            bank = node.get("riverBank", "")
            banks[bank] = banks.get(bank, 0) + 1
    main_bank = max(banks, key=lambda b: banks[b]) if banks else ""
    same_bank = [
        h for h in pool
        if infer_wuhan_zone_fallback(float(h["lng"]), float(h["lat"]))[1] == main_bank
    ]

    for candidate_pool in (same_bank, pool):
        affordable = [h for h in candidate_pool if price_cap is None or unit(h) <= price_cap]
        if affordable:
            return affordable[0]
    return pool[0] if pool else None


def _pick_nearest(
    pool: List[Dict[str, Any]],
    anchor: Dict[str, Any],
    used: set,
) -> Optional[Dict[str, Any]]:
    if not pool:
        return None
    best: Optional[Dict[str, Any]] = None
    best_dist = float("inf")
    for item in pool:
        if item.get("name") in used:
            continue
        dist = haversine_km(
            float(anchor["lng"]), float(anchor["lat"]), float(item["lng"]), float(item["lat"])
        )
        if dist < best_dist:
            best_dist = dist
            best = item
    return best


def _mount_day_extras(
    day_nodes: List[Dict[str, Any]],
    breakfasts: List[Dict[str, Any]],
    foods: List[Dict[str, Any]],
    hotel: Optional[Dict[str, Any]],
    is_last_day: bool,
    mount_meals: bool,
) -> List[Dict[str, Any]]:
    nodes = [dict(n) for n in day_nodes]
    if not nodes:
        return nodes

    used = {n.get("name") for n in nodes}
    if mount_meals:
        breakfast = _pick_nearest(breakfasts, nodes[0], used)
        if breakfast:
            bf = dict(breakfast)
            bf["mealSlot"] = "BREAKFAST"
            bf["startTime"] = "08:00"
            nodes.insert(0, bf)
            used.add(bf.get("name"))

        lunch_anchor = nodes[len(nodes) // 2]
        lunch = _pick_nearest(foods, lunch_anchor, used)
        if lunch:
            ln = dict(lunch)
            ln["mealSlot"] = "LUNCH"
            nodes.insert(len(nodes) // 2 + 1, ln)
            used.add(ln.get("name"))

    if hotel and not is_last_day:
        hd = dict(hotel)
        hd["mealSlot"] = "NONE"
        hd["guide_text"] = hd.get("guide_text") or "今晚入住，便于次日就近出发。"
        nodes.append(hd)
    return nodes
