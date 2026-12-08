from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .models import (
    AgentMessage,
    AgentRole,
    DemandZone,
    Edge,
    Node,
    OrderStatus,
    ReliefOrder,
    RoutePlan,
    SupplierDepot,
    SupplyType,
    Urgency,
    Vehicle,
    VehicleStatus,
    VehicleType,
    WeatherCell,
)
from .routing import evaluate_network_hazards, find_safe_route

URGENCY_WEIGHT = {
    Urgency.CRITICAL: 4,
    Urgency.HIGH: 3,
    Urgency.MODERATE: 2,
    Urgency.STABILIZED: 1,
}


class MultiAgentCoordinator:
    """
    Orchestrates 5 collaborative AI agents:
    1. SENTINEL: Weather/hazard tracking & corridor closure alerts
    2. SCOUT: Demand shortage detection & regional supplier allocation
    3. PATHFINDER: Dynamic safe-route computation & mid-transit rerouting
    4. DISPATCHER: Optimal vehicle-to-mission assignment & capacity matching
    5. COORDINATOR: End-to-end conflict resolution, dispatch approval & audit trace
    """

    def __init__(self) -> None:
        self._msg_seq = 0
        self._order_seq = 0

    def _emit(
        self,
        messages: List[AgentMessage],
        tick: int,
        sim_time_str: str,
        sender: AgentRole,
        recipient: str,
        message_type: str,
        summary: str,
        order_id: Optional[str] = None,
        severity: str = "INFO",
    ) -> None:
        self._msg_seq += 1
        messages.append(
            AgentMessage(
                id=f"MSG-{self._msg_seq:04d}",
                tick=tick,
                timestamp=sim_time_str,
                sender=sender,
                recipient=recipient,
                message_type=message_type,
                summary=summary,
                order_id=order_id,
                severity=severity,
            )
        )
        if len(messages) > 120:
            del messages[: len(messages) - 120]

    def run_cycle(
        self,
        tick: int,
        sim_time_str: str,
        autonomous_mode: bool,
        nodes_by_id: Dict[str, Node],
        edges: List[Edge],
        weather_cells: List[WeatherCell],
        suppliers: List[SupplierDepot],
        demand_zones: List[DemandZone],
        vehicles: List[Vehicle],
        orders: List[ReliefOrder],
        messages: List[AgentMessage],
    ) -> None:
        # 1. SENTINEL: Monitor weather & road hazards
        reroute_needed = self._run_sentinel(
            tick, sim_time_str, nodes_by_id, edges, weather_cells, suppliers, messages
        )

        # 2. PATHFINDER (Reactive): Re-evaluate in-transit routes if corridors changed or every 4 ticks
        if reroute_needed or tick % 4 == 0:
            self._check_active_convoys(
                tick, sim_time_str, nodes_by_id, edges, weather_cells, vehicles, orders, messages
            )

        # 3. SCOUT: Scan demand zones for shortages & match regional suppliers
        self._run_scout(
            tick, sim_time_str, nodes_by_id, edges, weather_cells, suppliers, demand_zones, orders, messages
        )

        # 4. PATHFINDER + DISPATCHER + COORDINATOR: Route, assign fleet, and dispatch orders
        self._run_dispatch_pipeline(
            tick,
            sim_time_str,
            autonomous_mode,
            nodes_by_id,
            edges,
            weather_cells,
            suppliers,
            demand_zones,
            vehicles,
            orders,
            messages,
        )

    def _run_sentinel(
        self,
        tick: int,
        sim_time_str: str,
        nodes_by_id: Dict[str, Node],
        edges: List[Edge],
        weather_cells: List[WeatherCell],
        suppliers: List[SupplierDepot],
        messages: List[AgentMessage],
    ) -> bool:
        transitions = evaluate_network_hazards(nodes_by_id, edges, weather_cells)
        corridor_changed = False

        for edge, newly_closed, newly_opened in transitions:
            corridor_changed = True
            if newly_closed:
                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.SENTINEL,
                    AgentRole.PATHFINDER.value,
                    "CORRIDOR_BLOCKED",
                    f"{edge.name} closed ({edge.hazard_reason or 'High hazard'}). Requesting safe detours.",
                    severity="CRITICAL",
                )
            elif newly_opened:
                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.SENTINEL,
                    AgentRole.PATHFINDER.value,
                    "CORRIDOR_CLEARED",
                    f"{edge.name} reopened for transit; hazard level subsided to {int(edge.hazard_level * 100)}%.",
                    severity="SUCCESS",
                )

        # Update supplier isolation/low stock status
        adj_open: Dict[str, int] = {nid: 0 for nid in nodes_by_id}
        for edge in edges:
            if not edge.is_closed:
                adj_open[edge.source] = adj_open.get(edge.source, 0) + 1
                adj_open[edge.target] = adj_open.get(edge.target, 0) + 1

        for sup in suppliers:
            total_avail = sum(max(0, sup.inventory[s] - sup.reserved.get(s, 0)) for s in SupplyType)
            if adj_open.get(sup.node_id, 0) == 0:
                sup.status = "ISOLATED"
            elif total_avail < 250:
                sup.status = "LOW_STOCK"
            else:
                sup.status = "OPERATIONAL"

        return corridor_changed

    def _check_active_convoys(
        self,
        tick: int,
        sim_time_str: str,
        nodes_by_id: Dict[str, Node],
        edges: List[Edge],
        weather_cells: List[WeatherCell],
        vehicles: List[Vehicle],
        orders: List[ReliefOrder],
        messages: List[AgentMessage],
    ) -> None:
        from .routing import edge_passable_for_vehicle

        edge_lookup: Dict[Tuple[str, str], Edge] = {}
        for e in edges:
            edge_lookup[(e.source, e.target)] = e
            edge_lookup[(e.target, e.source)] = e

        order_map = {o.id: o for o in orders}

        for v in vehicles:
            if v.status not in (VehicleStatus.EN_ROUTE_SUPPLIER, VehicleStatus.EN_ROUTE_DELIVERY):
                continue
            if not v.route_nodes or v.route_index >= len(v.route_nodes) - 1:
                continue

            # Check remaining edges in vehicle's route
            compromised_edge: Optional[Edge] = None
            for idx in range(v.route_index, len(v.route_nodes) - 1):
                u = v.route_nodes[idx]
                w = v.route_nodes[idx + 1]
                edge = edge_lookup.get((u, w))
                if edge is not None:
                    ok, _ = edge_passable_for_vehicle(edge, v.vehicle_type)
                    if not ok:
                        compromised_edge = edge
                        break

            if compromised_edge is None:
                continue

            dest_node = v.route_nodes[-1]
            # Reroute from the next node if already past start of current edge, else current node
            start_reroute_node = (
                v.route_nodes[v.route_index + 1]
                if v.edge_progress > 0.35 and (v.route_index + 1) < len(v.route_nodes)
                else v.route_nodes[v.route_index]
            )
            # Ensure the immediate edge isn't blocked if rerouting from next node
            cur_edge = edge_lookup.get((v.route_nodes[v.route_index], v.route_nodes[v.route_index + 1]))
            if cur_edge and cur_edge.id == compromised_edge.id and v.edge_progress <= 0.35:
                start_reroute_node = v.route_nodes[v.route_index]
                v.edge_progress = 0.0

            new_plan = find_safe_route(
                nodes_by_id,
                edges,
                start_reroute_node,
                dest_node,
                v.vehicle_type,
                v.speed_kmh,
                weather_cells,
            )

            order = order_map.get(v.assigned_order_id or "")
            if new_plan:
                if start_reroute_node != v.route_nodes[v.route_index]:
                    v.route_nodes = [v.route_nodes[v.route_index]] + new_plan.node_path
                    v.route_index = 0
                else:
                    v.route_nodes = new_plan.node_path
                    v.route_index = 0
                    v.edge_progress = 0.0
                v.reroutes_count += 1
                if order:
                    order.route_plan = new_plan
                    order.eta_minutes = new_plan.eta_minutes
                    order.decision_trace.append(
                        f"T+{tick}: PATHFINDER rerouted {v.callsign} around {compromised_edge.name}."
                    )
                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.PATHFINDER,
                    AgentRole.COORDINATOR.value,
                    "DYNAMIC_REROUTE",
                    f"Rerouted {v.callsign} bypassing {compromised_edge.name} -> new ETA {new_plan.eta_minutes}m.",
                    order_id=v.assigned_order_id,
                    severity="WARN",
                )
            else:
                v.status = VehicleStatus.HOLD
                if order:
                    order.decision_trace.append(
                        f"T+{tick}: {v.callsign} holding at safe staging point — all routes compromised."
                    )
                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.PATHFINDER,
                    AgentRole.COORDINATOR.value,
                    "CONVOY_HOLD",
                    f"{v.callsign} placed on safety HOLD: {compromised_edge.name} severed with no clear detour.",
                    order_id=v.assigned_order_id,
                    severity="CRITICAL",
                )

    def _run_scout(
        self,
        tick: int,
        sim_time_str: str,
        nodes_by_id: Dict[str, Node],
        edges: List[Edge],
        weather_cells: List[WeatherCell],
        suppliers: List[SupplierDepot],
        demand_zones: List[DemandZone],
        orders: List[ReliefOrder],
        messages: List[AgentMessage],
    ) -> None:
        # Avoid duplicate active orders for the same (demand_zone, supply_type)
        active_pairs = {
            (o.demand_zone_id, o.supply_type)
            for o in orders
            if o.status not in (OrderStatus.DELIVERED,)
        }

        # Prioritize most urgent zones first
        sorted_zones = sorted(
            demand_zones,
            key=lambda z: (URGENCY_WEIGHT[z.urgency], z.population),
            reverse=True,
        )

        created_this_tick = 0
        for zone in sorted_zones:
            if created_this_tick >= 2:
                break

            # Pick the most depleted supply type relative to target
            deficits: List[Tuple[float, SupplyType, int]] = []
            for stype in SupplyType:
                cur = zone.stock.get(stype, 0)
                tgt = zone.target_stock.get(stype, 100)
                if tgt <= 0:
                    continue
                ratio = cur / tgt
                if ratio < 0.52 and (zone.id, stype) not in active_pairs:
                    needed = max(20, min(95, tgt - cur))
                    deficits.append((ratio, stype, needed))

            if not deficits:
                continue

            deficits.sort(key=lambda item: item[0])
            ratio, stype, needed_qty = deficits[0]

            # Find best supplier with available stock and reachable path
            best_supplier: Optional[SupplierDepot] = None
            best_score = float("inf")
            dz_node = nodes_by_id[zone.node_id]

            for sup in suppliers:
                avail = sup.inventory.get(stype, 0) - sup.reserved.get(stype, 0)
                if avail < 15:
                    continue
                if stype == SupplyType.MEDICAL and not sup.cold_chain_ready and zone.facility_type == "HOSPITAL":
                    continue
                s_node = nodes_by_id[sup.node_id]
                dist = math.hypot(dz_node.x - s_node.x, dz_node.y - s_node.y)
                penalty = 400.0 if sup.status == "ISOLATED" else 0.0
                score = dist + penalty
                if score < best_score:
                    best_score = score
                    best_supplier = sup

            self._order_seq += 1
            oid = f"ORD-{self._order_seq:03d}"

            if best_supplier is not None:
                avail = best_supplier.inventory[stype] - best_supplier.reserved.get(stype, 0)
                alloc_qty = min(needed_qty, avail)
                best_supplier.reserved[stype] = best_supplier.reserved.get(stype, 0) + alloc_qty

                order = ReliefOrder(
                    id=oid,
                    created_tick=tick,
                    demand_zone_id=zone.id,
                    demand_zone_name=zone.name,
                    supply_type=stype,
                    quantity=alloc_qty,
                    urgency=zone.urgency,
                    status=OrderStatus.ROUTING,
                    supplier_id=best_supplier.id,
                    supplier_name=best_supplier.name,
                    decision_trace=[
                        f"T+{tick}: SCOUT detected {stype.value} at {int(ratio * 100)}% capacity in {zone.name}.",
                        f"T+{tick}: SCOUT reserved {alloc_qty}u from {best_supplier.name}.",
                    ],
                )
                orders.insert(0, order)
                active_pairs.add((zone.id, stype))
                created_this_tick += 1

                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.SCOUT,
                    AgentRole.PATHFINDER.value,
                    "SUPPLY_ALLOCATED",
                    f"{oid}: Reserved {alloc_qty}u {stype.value} at {best_supplier.name} for {zone.name} ({zone.urgency.value}).",
                    order_id=oid,
                    severity="WARN" if zone.urgency == Urgency.CRITICAL else "INFO",
                )

    def _run_dispatch_pipeline(
        self,
        tick: int,
        sim_time_str: str,
        autonomous_mode: bool,
        nodes_by_id: Dict[str, Node],
        edges: List[Edge],
        weather_cells: List[WeatherCell],
        suppliers: List[SupplierDepot],
        demand_zones: List[DemandZone],
        vehicles: List[Vehicle],
        orders: List[ReliefOrder],
        messages: List[AgentMessage],
    ) -> None:
        dz_by_id = {z.id: z for z in demand_zones}
        sup_by_id = {s.id: s for s in suppliers}

        pending = [
            o for o in orders if o.status in (OrderStatus.ROUTING, OrderStatus.BLOCKED, OrderStatus.SOURCING)
        ]
        pending.sort(key=lambda o: (URGENCY_WEIGHT[o.urgency], -o.created_tick), reverse=True)

        idle_vehicles = [v for v in vehicles if v.status == VehicleStatus.IDLE]

        for order in pending:
            zone = dz_by_id.get(order.demand_zone_id)
            sup = sup_by_id.get(order.supplier_id or "")
            if not zone or not sup:
                continue

            # If no idle vehicles, wait for next cycle
            if not idle_vehicles:
                break

            # DISPATCHER + PATHFINDER joint evaluation of candidate vehicles
            best_candidate: Optional[Tuple[float, Vehicle, RoutePlan, Optional[RoutePlan]]] = None

            for v in idle_vehicles:
                # Cold-chain check for hospital medical orders
                if order.supply_type == SupplyType.MEDICAL and zone.facility_type == "HOSPITAL":
                    if not (v.cold_chain or v.airborne):
                        continue

                # Step 1: Vehicle -> Supplier
                leg1 = find_safe_route(
                    nodes_by_id,
                    edges,
                    v.current_node_id,
                    sup.node_id,
                    v.vehicle_type,
                    v.speed_kmh,
                    weather_cells,
                )
                if leg1 is None:
                    continue

                # Step 2: Supplier -> Demand Zone
                leg2 = find_safe_route(
                    nodes_by_id,
                    edges,
                    sup.node_id,
                    zone.node_id,
                    v.vehicle_type,
                    v.speed_kmh,
                    weather_cells,
                )
                if leg2 is None:
                    continue

                cap_fit = 0.0 if v.capacity_units >= order.quantity else (order.quantity - v.capacity_units) * 0.4
                total_eta = leg1.eta_minutes + leg2.eta_minutes
                # Prefer specialized units when hazards are high, keep drones for blocked/urgent routes
                drone_bias = 14.0 if (v.airborne and not leg2.uses_air_corridor and leg2.risk_score < 0.3) else 0.0
                score = total_eta + cap_fit + leg2.risk_score * 35.0 + drone_bias

                if best_candidate is None or score < best_candidate[0]:
                    best_candidate = (score, v, leg2, leg1)

            if best_candidate is None:
                if order.status != OrderStatus.BLOCKED:
                    order.status = OrderStatus.BLOCKED
                    order.decision_trace.append(
                        f"T+{tick}: PATHFINDER found no passable route for available fleet; awaiting corridor clearance or UAV."
                    )
                    self._emit(
                        messages,
                        tick,
                        sim_time_str,
                        AgentRole.PATHFINDER,
                        AgentRole.COORDINATOR.value,
                        "ROUTE_BLOCKED",
                        f"{order.id} ({order.demand_zone_name}): No safe route for idle ground units; queued for UAV/clearance.",
                        order_id=order.id,
                        severity="CRITICAL",
                    )
                continue

            _, chosen_v, delivery_plan, pickup_plan = best_candidate
            idle_vehicles.remove(chosen_v)

            # Cap quantity to vehicle capacity and adjust reservation
            actual_qty = min(order.quantity, chosen_v.capacity_units)
            if actual_qty < order.quantity:
                diff = order.quantity - actual_qty
                sup.reserved[order.supply_type] = max(0, sup.reserved.get(order.supply_type, 0) - diff)
                order.quantity = actual_qty

            order.vehicle_id = chosen_v.id
            order.vehicle_callsign = chosen_v.callsign
            order.route_plan = delivery_plan
            total_eta = round((pickup_plan.eta_minutes if pickup_plan else 0.0) + delivery_plan.eta_minutes, 1)
            order.eta_minutes = total_eta

            order.decision_trace.append(
                f"T+{tick}: PATHFINDER planned {delivery_plan.total_km}km route ({delivery_plan.rationale})"
            )
            order.decision_trace.append(
                f"T+{tick}: DISPATCHER assigned {chosen_v.callsign} ({chosen_v.vehicle_type.value}), ETA {total_eta}m."
            )

            self._emit(
                messages,
                tick,
                sim_time_str,
                AgentRole.DISPATCHER,
                AgentRole.COORDINATOR.value,
                "DISPATCH_PROPOSED",
                f"{order.id}: Assigned {chosen_v.callsign} via {len(delivery_plan.node_path)}-node safe corridor (ETA {total_eta}m).",
                order_id=order.id,
                severity="INFO",
            )

            # Check Human-in-the-Loop vs Autonomous Coordinator decision
            needs_human = (not autonomous_mode) and (
                order.urgency == Urgency.CRITICAL or delivery_plan.risk_score >= 0.35
            )
            if needs_human:
                order.status = OrderStatus.PENDING_APPROVAL
                chosen_v.status = VehicleStatus.HOLD
                chosen_v.assigned_order_id = order.id
                order.decision_trace.append(
                    f"T+{tick}: COORDINATOR paused {order.id} for Operator Approval (HITL policy)."
                )
                self._emit(
                    messages,
                    tick,
                    sim_time_str,
                    AgentRole.COORDINATOR,
                    "OPERATOR",
                    "APPROVAL_REQUIRED",
                    f"{order.id} ({order.demand_zone_name}) awaiting operator sign-off before {chosen_v.callsign} launch.",
                    order_id=order.id,
                    severity="WARN",
                )
            else:
                self.activate_dispatch(
                    tick, sim_time_str, order, chosen_v, pickup_plan, delivery_plan, messages
                )

    def activate_dispatch(
        self,
        tick: int,
        sim_time_str: str,
        order: ReliefOrder,
        vehicle: Vehicle,
        pickup_plan: Optional[RoutePlan],
        delivery_plan: RoutePlan,
        messages: List[AgentMessage],
    ) -> None:
        order.status = OrderStatus.IN_TRANSIT
        vehicle.assigned_order_id = order.id
        vehicle.edge_progress = 0.0
        vehicle.route_index = 0

        if pickup_plan and len(pickup_plan.node_path) > 1:
            vehicle.status = VehicleStatus.EN_ROUTE_SUPPLIER
            vehicle.route_nodes = list(pickup_plan.node_path)
        else:
            vehicle.status = VehicleStatus.LOADING
            vehicle.action_ticks = 2
            vehicle.route_nodes = list(delivery_plan.node_path)

        order.decision_trace.append(
            f"T+{tick}: COORDINATOR authorized autonomous launch for {order.id}."
        )
        self._emit(
            messages,
            tick,
            sim_time_str,
            AgentRole.COORDINATOR,
            "BROADCAST",
            "MISSION_DISPATCHED",
            f"{order.id} launched: {vehicle.callsign} carrying {order.quantity}u {order.supply_type.value} -> {order.demand_zone_name}.",
            order_id=order.id,
            severity="SUCCESS",
        )
