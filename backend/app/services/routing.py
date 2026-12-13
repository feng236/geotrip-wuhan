"""Compute each leg of a day route, retaining fallback and source information."""
from typing import Any, Dict, List

from app.core.deeplink import build_amap_marker_uri
from app.schemas.spatial import AmapRouteRequest
from app.spatial_engine.amap_client import AmapClient
from app.spatial_engine.transport_estimate import estimate_transport_cost
from db.core.coord_transform import haversine_km
from db.core.poi_review import with_route_access
from db.core.seed_helper import load_seed_pois


def use_catalog_entrances(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    catalog = {p["amap_poi_id"]: p["poiFacts"] for p in load_seed_pois()}
    return [with_route_access(node, catalog[node["poiId"]]) if node.get("poiId") in catalog else node
            for node in nodes]


async def calculate_route(payload: AmapRouteRequest, amap: AmapClient) -> dict:
    nodes = use_catalog_entrances([n.model_dump() for n in payload.nodes])
    speed_kmh = {"walking": 4.5, "transit": 24.0, "driving": 32.0}.get(payload.transportMode, 24.0)

    out_nodes: List[Dict[str, Any]] = []
    total_distance_m = 0
    total_duration_min = 0
    amap_legs = 0
    fallback_legs = 0
    fallback_reasons: List[str] = []

    for i, node in enumerate(nodes):
        cur = dict(node)
        cur["sortOrder"] = i + 1
        cur["location"] = {"lng": node["lng"], "lat": node["lat"]}
        access = (cur.get("poiFacts") or {}).get("access")
        if access:
            cur["navUri"] = build_amap_marker_uri(node["lng"], node["lat"], access["label"])
        if i < len(nodes) - 1:
            nxt = nodes[i + 1]
            route = await amap.get_route(
                (node["lng"], node["lat"]),
                (nxt["lng"], nxt["lat"]),
                mode=payload.transportMode,
            )
            if route and route.get("polyline"):
                amap_legs += 1
                cur["nextRoute"] = {
                    "mode": payload.transportMode,
                    "distanceMeters": route["distanceMeters"],
                    "durationMin": route["durationMin"],
                    "durationSec": route["durationSec"],
                    "polyline": route["polyline"],
                    "pointCount": route.get("pointCount", 0),
                    "source": "amap",
                }
                if route.get("transit"):
                    cur["nextRoute"]["transit"] = route["transit"]
            else:
                fallback_legs += 1
                reason = amap.last_error or "AMAP_NO_ROUTE"
                if reason not in fallback_reasons:
                    fallback_reasons.append(reason)
                dist_km = haversine_km(node["lng"], node["lat"], nxt["lng"], nxt["lat"]) * 1.35
                cur["nextRoute"] = {
                    "mode": payload.transportMode,
                    "distanceMeters": int(dist_km * 1000),
                    "durationMin": max(3, int(dist_km / speed_kmh * 60)),
                    "durationSec": max(3, int(dist_km / speed_kmh * 60)) * 60,
                    "polyline": f"{node['lng']:.6f},{node['lat']:.6f};{nxt['lng']:.6f},{nxt['lat']:.6f}",
                    "pointCount": 2,
                    "source": "fallback",
                }
            total_distance_m += cur["nextRoute"]["distanceMeters"]
            total_duration_min += cur["nextRoute"]["durationMin"]
            transit = cur["nextRoute"].get("transit") or {}
            cur["nextRoute"].update(estimate_transport_cost(
                payload.transportMode, cur["nextRoute"]["distanceMeters"], payload.people, transit.get("cost")
            ))
            cur["nextRoute"]["costPeople"] = payload.people
        out_nodes.append(cur)

    return {
        "dayIndex": payload.dayIndex,
        "transportMode": payload.transportMode,
        "nodes": out_nodes,
        "routeSummary": {
            "totalDistanceMeters": total_distance_m,
            "totalDistanceKm": round(total_distance_m / 1000.0, 2),
            "totalDurationMin": total_duration_min,
            "legCount": amap_legs + fallback_legs,
            "amapLegCount": amap_legs,
            "fallbackLegCount": fallback_legs,
            "dataSource": "amap" if fallback_legs == 0 else ("fallback" if amap_legs == 0 else "mixed"),
            "fallbackReasons": fallback_reasons,
        },
    }
