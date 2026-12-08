from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Set, Tuple

from .models import Edge, HazardType, Node, RoutePlan, VehicleType, WeatherCell


def point_to_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """Return Euclidean distance from point (px, py) to line segment (x1,y1)-(x2,y2)."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def evaluate_network_hazards(
    nodes: Dict[str, Node],
    edges: List[Edge],
    weather_cells: List[WeatherCell],
) -> List[Tuple[Edge, bool, bool]]:
    """
    Update each edge's hazard_level, hazard_reason, and is_closed based on active weather cells.
    Returns list of (edge, newly_closed, newly_opened) transitions for Sentinel alerts.
    """
    transitions: List[Tuple[Edge, bool, bool]] = []

    for edge in edges:
        n1 = nodes[edge.source]
        n2 = nodes[edge.target]
        was_closed = edge.is_closed

        max_hazard = 0.0
        reason: Optional[str] = None

        for cell in weather_cells:
            dist = point_to_segment_distance(cell.x, cell.y, n1.x, n1.y, n2.x, n2.y)
            if dist <= cell.radius:
                falloff = 1.0 - (dist / cell.radius) * 0.65
                vulnerability = 1.0
                if edge.flood_prone and cell.hazard_type == HazardType.FLOOD:
                    vulnerability = 1.25
                elif edge.road_type == "BRIDGE" and cell.hazard_type in (
                    HazardType.FLOOD,
                    HazardType.BRIDGE_WASHOUT,
                ):
                    vulnerability = 1.35
                elif edge.road_type == "MOUNTAIN_PASS" and cell.hazard_type == HazardType.LANDSLIDE:
                    vulnerability = 1.4

                impact = min(1.0, cell.severity * falloff * vulnerability)
                if impact > max_hazard:
                    max_hazard = impact
                    reason = f"{cell.hazard_type.value.replace('_', ' ').title()}: {cell.name}"

        edge.hazard_level = round(max_hazard, 2)
        if edge.manual_closed:
            edge.is_closed = True
            edge.hazard_reason = "Manual Road Closure / Structural Inspection"
        elif max_hazard >= 0.68:
            edge.is_closed = True
            edge.hazard_reason = reason or "Severe Weather Impassable"
        else:
            edge.is_closed = False
            edge.hazard_reason = reason if max_hazard >= 0.25 else None

        newly_closed = (not was_closed) and edge.is_closed
        newly_opened = was_closed and (not edge.is_closed)
        if newly_closed or newly_opened:
            transitions.append((edge, newly_closed, newly_opened))

    return transitions


def edge_passable_for_vehicle(edge: Edge, vehicle_type: VehicleType) -> Tuple[bool, float]:
    """
    Determine if a vehicle type can traverse an edge and return (passable, speed_multiplier).
    """
    if edge.manual_closed:
        return False, 0.0

    if vehicle_type == VehicleType.CARGO_DRONE:
        # Drones bypass road flooding/landslides unless extreme cyclone wind
        if edge.hazard_reason and "CYCLONE" in edge.hazard_reason.upper() and edge.hazard_level >= 0.85:
            return False, 0.0
        return True, max(0.75, 1.0 - edge.hazard_level * 0.2)

    if edge.is_closed:
        # Amphibious 4x4 can ford moderate flood closures up to 0.78 unless bridge washout/landslide
        if (
            vehicle_type == VehicleType.AMPHIBIOUS_4X4
            and edge.hazard_level < 0.78
            and edge.road_type != "BRIDGE"
            and not (edge.hazard_reason and ("LANDSLIDE" in edge.hazard_reason.upper() or "WASHOUT" in edge.hazard_reason.upper()))
        ):
            return True, 0.48
        return False, 0.0

    # Open road with partial hazard
    if edge.hazard_level >= 0.45 and vehicle_type in (
        VehicleType.HEAVY_TRUCK,
        VehicleType.COLD_CHAIN_VAN,
    ):
        return False, 0.0

    if vehicle_type == VehicleType.AMPHIBIOUS_4X4:
        return True, max(0.55, 1.0 - edge.hazard_level * 0.45)

    return True, max(0.5, 1.0 - edge.hazard_level * 0.65)


def _build_adjacency(edges: List[Edge]) -> Dict[str, List[Edge]]:
    adj: Dict[str, List[Edge]] = {}
    for edge in edges:
        adj.setdefault(edge.source, []).append(edge)
        adj.setdefault(edge.target, []).append(edge)
    return adj


def _shortest_naive_edges(
    nodes: Dict[str, Node],
    adj: Dict[str, List[Edge]],
    start_id: str,
    end_id: str,
) -> Set[str]:
    """Compute naive shortest-distance path ignoring hazards (for detour comparison)."""
    dist: Dict[str, float] = {start_id: 0.0}
    prev_edge: Dict[str, Tuple[str, str]] = {}
    pq: List[Tuple[float, str]] = [(0.0, start_id)]

    while pq:
        d, u = heapq.heappop(pq)
        if u == end_id:
            break
        if d > dist.get(u, float("inf")):
            continue
        for edge in adj.get(u, []):
            v = edge.target if edge.source == u else edge.source
            nd = d + edge.distance_km
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev_edge[v] = (u, edge.id)
                heapq.heappush(pq, (nd, v))

    used: Set[str] = set()
    cur = end_id
    while cur in prev_edge:
        u, eid = prev_edge[cur]
        used.add(eid)
        cur = u
    return used


def find_safe_route(
    nodes: Dict[str, Node],
    edges: List[Edge],
    start_id: str,
    end_id: str,
    vehicle_type: VehicleType,
    vehicle_speed_kmh: float,
    weather_cells: Optional[List[WeatherCell]] = None,
) -> Optional[RoutePlan]:
    """
    Compute optimal safe route using risk-weighted Dijkstra/A*.
    For CARGO_DRONE, also evaluates direct air corridor if ground graph is severed or much slower.
    """
    if start_id == end_id:
        return RoutePlan(
            node_path=[start_id],
            edge_ids=[],
            total_km=0.0,
            eta_minutes=0.0,
            risk_score=0.0,
            rationale="Unit already staged at destination hub.",
        )

    adj = _build_adjacency(edges)
    edge_map = {e.id: e for e in edges}

    cost_map: Dict[str, float] = {start_id: 0.0}
    prev: Dict[str, Tuple[str, str, float, float]] = {}  # node -> (prev_node, edge_id, km, mins)
    pq: List[Tuple[float, float, str]] = [(0.0, 0.0, start_id)]

    while pq:
        _, cur_cost, u = heapq.heappop(pq)
        if u == end_id:
            break
        if cur_cost > cost_map.get(u, float("inf")):
            continue

        for edge in adj.get(u, []):
            passable, speed_mult = edge_passable_for_vehicle(edge, vehicle_type)
            if not passable:
                continue

            v = edge.target if edge.source == u else edge.source
            eff_speed = min(vehicle_speed_kmh, edge.base_speed_kmh) * speed_mult
            eff_speed = max(12.0, eff_speed)
            travel_mins = (edge.distance_km / eff_speed) * 60.0
            risk_penalty = 1.0 + (edge.hazard_level * 2.4)
            step_cost = travel_mins * risk_penalty

            # Admissible Euclidean heuristic toward destination
            n_v = nodes[v]
            n_end = nodes[end_id]
            h = (math.hypot(n_end.x - n_v.x, n_end.y - n_v.y) * 0.05) * 0.25

            new_cost = cur_cost + step_cost
            if new_cost < cost_map.get(v, float("inf")):
                cost_map[v] = new_cost
                prev[v] = (u, edge.id, edge.distance_km, travel_mins)
                heapq.heappush(pq, (new_cost + h, new_cost, v))

    # If drone and ground graph blocked or high risk, evaluate direct UAV air corridor
    if vehicle_type == VehicleType.CARGO_DRONE:
        n_start = nodes[start_id]
        n_end = nodes[end_id]
        air_km = round(math.hypot(n_end.x - n_start.x, n_end.y - n_start.y) * 0.14, 1)
        air_risk = 0.08
        if weather_cells:
            for cell in weather_cells:
                d = point_to_segment_distance(cell.x, cell.y, n_start.x, n_start.y, n_end.x, n_end.y)
                if d <= cell.radius and cell.hazard_type == HazardType.CYCLONE_WIND:
                    air_risk = max(air_risk, cell.severity * 0.75)
        if air_risk < 0.85:
            air_eta = round((air_km / max(45.0, vehicle_speed_kmh * (1.0 - air_risk * 0.3))) * 60.0, 1)
            # Drones prefer direct airlift when ground path is missing or slower
            if end_id not in prev:
                return RoutePlan(
                    node_path=[start_id, end_id],
                    edge_ids=[],
                    total_km=air_km,
                    eta_minutes=air_eta,
                    risk_score=round(air_risk, 2),
                    uses_air_corridor=True,
                    detour_avoided=["Ground Infrastructure Severed"],
                    rationale=f"Direct UAV air corridor ({air_km} km) bypassing severed ground network.",
                )

    if end_id not in prev:
        return None

    node_path: List[str] = []
    edge_ids: List[str] = []
    total_km = 0.0
    total_mins = 0.0
    max_risk = 0.0
    cur = end_id

    while cur in prev:
        node_path.append(cur)
        u, eid, km, mins = prev[cur]
        edge_ids.append(eid)
        total_km += km
        total_mins += mins
        max_risk = max(max_risk, edge_map[eid].hazard_level)
        cur = u

    node_path.append(start_id)
    node_path.reverse()
    edge_ids.reverse()

    naive_edges = _shortest_naive_edges(nodes, adj, start_id, end_id)
    chosen_set = set(edge_ids)
    avoided_names = [
        edge_map[eid].name
        for eid in naive_edges - chosen_set
        if edge_map[eid].is_closed or edge_map[eid].hazard_level >= 0.25
    ]

    if avoided_names:
        rationale = f"Safe detour bypassing {', '.join(avoided_names[:2])}."
    elif max_risk > 0.2:
        rationale = f"Cautious corridor selected (peak hazard {int(max_risk * 100)}%)."
    else:
        rationale = "Clear primary corridor with optimal travel time."

    return RoutePlan(
        node_path=node_path,
        edge_ids=edge_ids,
        total_km=round(total_km, 1),
        eta_minutes=round(total_mins, 1),
        risk_score=round(max_risk, 2),
        uses_air_corridor=False,
        detour_avoided=avoided_names,
        rationale=rationale,
    )
