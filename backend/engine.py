from __future__ import annotations

import os
import re
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import httpx

from .agents import MultiAgentCoordinator
from .models import (
    AgentMessage,
    AgentRole,
    DemandZone,
    Edge,
    HazardType,
    Node,
    OrderStatus,
    ReliefOrder,
    SimulationState,
    SupplierDepot,
    SupplyType,
    SystemMetrics,
    Urgency,
    Vehicle,
    VehicleStatus,
    WeatherCell,
)
from .routing import edge_passable_for_vehicle, find_safe_route
from .scenarios import build_scenario


class SimulationEngine:
    def __init__(self, scenario_id: str = "cyclone_flood") -> None:
        self._lock = threading.RLock()
        self.coordinator = MultiAgentCoordinator()
        self._weather_seq = 10
        self._base_time = datetime(2026, 12, 8, 8, 0, 0)

        self.scenario_id: str = scenario_id
        self.scenario_name: str = ""
        self.scenario_description: str = ""
        self.tick: int = 0
        self.paused: bool = False
        self.speed: int = 1
        self.autonomous_mode: bool = True

        self.nodes: List[Node] = []
        self.nodes_by_id: Dict[str, Node] = {}
        self.edges: List[Edge] = []
        self.edges_by_pair: Dict[tuple, Edge] = {}
        self.weather_cells: List[WeatherCell] = []
        self.suppliers: List[SupplierDepot] = []
        self.demand_zones: List[DemandZone] = []
        self.vehicles: List[Vehicle] = []
        self.orders: List[ReliefOrder] = []
        self.agent_messages: List[AgentMessage] = []

        self.load_scenario(scenario_id)

    def _sim_time_str(self) -> str:
        t = self._base_time + timedelta(minutes=self.tick * 2)
        return t.strftime("%H:%M")

    def load_scenario(self, scenario_id: str) -> SimulationState:
        with self._lock:
            data = build_scenario(scenario_id)
            self.scenario_id = data["scenario_id"]
            self.scenario_name = data["scenario_name"]
            self.scenario_description = data["scenario_description"]
            self.tick = 0
            self.paused = False
            self.nodes = data["nodes"]
            self.nodes_by_id = {n.id: n for n in self.nodes}
            self.edges = data["edges"]
            self.edges_by_pair = {}
            for e in self.edges:
                self.edges_by_pair[(e.source, e.target)] = e
                self.edges_by_pair[(e.target, e.source)] = e
            self.weather_cells = data["weather_cells"]
            self.suppliers = data["suppliers"]
            self.demand_zones = data["demand_zones"]
            self.vehicles = data["vehicles"]
            self.orders = []
            self.agent_messages = []
            self.coordinator = MultiAgentCoordinator()

            self.coordinator._emit(
                self.agent_messages,
                0,
                self._sim_time_str(),
                AgentRole.COORDINATOR,
                "BROADCAST",
                "SCENARIO_INITIALIZED",
                f"AEGIS Multi-Agent Network online for '{self.scenario_name}'. Sentinel, Scout, Pathfinder & Dispatcher active.",
                severity="INFO",
            )
            # Run initial cycle so routes, hazards, and initial orders populate immediately
            self.coordinator.run_cycle(
                self.tick,
                self._sim_time_str(),
                self.autonomous_mode,
                self.nodes_by_id,
                self.edges,
                self.weather_cells,
                self.suppliers,
                self.demand_zones,
                self.vehicles,
                self.orders,
                self.agent_messages,
            )
            return self.get_state()

    def step(self) -> SimulationState:
        with self._lock:
            self.tick += 1
            sim_str = self._sim_time_str()

            # 1. Evolve weather cells
            alive_cells: List[WeatherCell] = []
            for cell in self.weather_cells:
                cell.x += cell.vx
                cell.y += cell.vy
                if cell.x < 70 or cell.x > 930:
                    cell.vx *= -1
                    cell.x = max(70.0, min(930.0, cell.x))
                if cell.y < 70 or cell.y > 585:
                    cell.vy *= -1
                    cell.y = max(70.0, min(585.0, cell.y))
                cell.ttl_ticks -= 1
                if cell.ttl_ticks > 0:
                    alive_cells.append(cell)
            self.weather_cells = alive_cells

            # 2. Demand zone consumption & urgency update
            self._update_demand_zones()

            # 3. Periodic supplier replenishment
            if self.tick % 10 == 0:
                for sup in self.suppliers:
                    if sup.status != "ISOLATED":
                        for stype in SupplyType:
                            sup.inventory[stype] = min(650, sup.inventory[stype] + sup.restock_rate)

            # 4. Advance fleet movement & loading/unloading
            self._advance_vehicles(sim_str)

            # 5. Run collaborative multi-agent cycle
            self.coordinator.run_cycle(
                self.tick,
                sim_str,
                self.autonomous_mode,
                self.nodes_by_id,
                self.edges,
                self.weather_cells,
                self.suppliers,
                self.demand_zones,
                self.vehicles,
                self.orders,
                self.agent_messages,
            )
            return self.get_state()

    def _update_demand_zones(self) -> None:
        for zone in self.demand_zones:
            if self.tick % 5 == 0:
                for stype, burn in zone.burn_rate.items():
                    zone.stock[stype] = max(0, zone.stock.get(stype, 0) - burn)

            min_ratio = 1.0
            for stype, tgt in zone.target_stock.items():
                if tgt > 0:
                    min_ratio = min(min_ratio, zone.stock.get(stype, 0) / tgt)

            if min_ratio < 0.28:
                zone.urgency = Urgency.CRITICAL
            elif min_ratio < 0.48:
                zone.urgency = Urgency.HIGH
            elif min_ratio < 0.75:
                zone.urgency = Urgency.MODERATE
            else:
                zone.urgency = Urgency.STABILIZED

    def _advance_vehicles(self, sim_str: str) -> None:
        order_map = {o.id: o for o in self.orders}
        sup_map = {s.id: s for s in self.suppliers}
        dz_map = {z.id: z for z in self.demand_zones}

        for v in self.vehicles:
            order = order_map.get(v.assigned_order_id or "")

            if v.status == VehicleStatus.IDLE:
                v.fuel_pct = min(100.0, round(v.fuel_pct + 0.8, 1))
                continue

            if v.status == VehicleStatus.HOLD:
                # If awaiting approval, stay held
                if order and order.status == OrderStatus.PENDING_APPROVAL:
                    continue
                # Otherwise try to recover if a path opened
                if order and order.status == OrderStatus.IN_TRANSIT and v.route_nodes:
                    dest = v.route_nodes[-1]
                    recovered = find_safe_route(
                        self.nodes_by_id,
                        self.edges,
                        v.current_node_id,
                        dest,
                        v.vehicle_type,
                        v.speed_kmh,
                        self.weather_cells,
                    )
                    if recovered:
                        v.route_nodes = recovered.node_path
                        v.route_index = 0
                        v.edge_progress = 0.0
                        v.status = (
                            VehicleStatus.EN_ROUTE_DELIVERY
                            if v.cargo
                            else VehicleStatus.EN_ROUTE_SUPPLIER
                        )
                        order.route_plan = recovered
                        self.coordinator._emit(
                            self.agent_messages,
                            self.tick,
                            sim_str,
                            AgentRole.PATHFINDER,
                            AgentRole.COORDINATOR.value,
                            "CONVOY_RESUMED",
                            f"{v.callsign} cleared from HOLD; resuming via safe route ({recovered.eta_minutes}m ETA).",
                            order_id=order.id,
                            severity="SUCCESS",
                        )
                continue

            if v.status == VehicleStatus.LOADING:
                v.action_ticks -= 1
                if v.action_ticks <= 0 and order:
                    sup = sup_map.get(order.supplier_id or "")
                    if sup and not v.cargo:
                        avail = sup.inventory.get(order.supply_type, 0)
                        loaded = min(order.quantity, avail)
                        sup.inventory[order.supply_type] = max(0, avail - loaded)
                        sup.reserved[order.supply_type] = max(
                            0, sup.reserved.get(order.supply_type, 0) - order.quantity
                        )
                        v.cargo = {order.supply_type: loaded}
                        order.quantity = loaded
                    if order.route_plan:
                        v.route_nodes = list(order.route_plan.node_path)
                        v.route_index = 0
                        v.edge_progress = 0.0
                    v.status = VehicleStatus.EN_ROUTE_DELIVERY
                continue

            if v.status == VehicleStatus.UNLOADING:
                v.action_ticks -= 1
                if v.action_ticks <= 0:
                    if order:
                        zone = dz_map.get(order.demand_zone_id)
                        if zone:
                            delivered_qty = v.cargo.get(order.supply_type, order.quantity)
                            zone.stock[order.supply_type] = (
                                zone.stock.get(order.supply_type, 0) + delivered_qty
                            )
                            served_inc = min(zone.population, max(40, delivered_qty * 6))
                            zone.people_served += served_inc
                        order.status = OrderStatus.DELIVERED
                        order.delivered_tick = self.tick
                        order.decision_trace.append(
                            f"T+{self.tick}: {v.callsign} delivered {order.quantity}u {order.supply_type.value} to {order.demand_zone_name}."
                        )
                        self.coordinator._emit(
                            self.agent_messages,
                            self.tick,
                            sim_str,
                            AgentRole.COORDINATOR,
                            "BROADCAST",
                            "MISSION_COMPLETED",
                            f"{order.id} DELIVERED: {v.callsign} unloaded {order.quantity}u {order.supply_type.value} at {order.demand_zone_name}.",
                            order_id=order.id,
                            severity="SUCCESS",
                        )
                    v.cargo = {}
                    v.assigned_order_id = None
                    v.route_nodes = []
                    v.route_index = 0
                    v.edge_progress = 0.0
                    v.status = VehicleStatus.IDLE
                continue

            # Moving along route_nodes
            if v.status in (VehicleStatus.EN_ROUTE_SUPPLIER, VehicleStatus.EN_ROUTE_DELIVERY):
                if not v.route_nodes or v.route_index >= len(v.route_nodes) - 1:
                    self._handle_arrival(v, order, sup_map)
                    continue

                u_id = v.route_nodes[v.route_index]
                w_id = v.route_nodes[v.route_index + 1]
                n_u = self.nodes_by_id[u_id]
                n_w = self.nodes_by_id[w_id]

                edge = self.edges_by_pair.get((u_id, w_id))
                if edge is not None:
                    _, mult = edge_passable_for_vehicle(edge, v.vehicle_type)
                    eff_speed = min(v.speed_kmh, edge.base_speed_kmh) * max(0.35, mult)
                    dist_km = max(5.0, edge.distance_km)
                else:
                    # Direct UAV air corridor
                    eff_speed = v.speed_kmh
                    dist_km = 26.0

                # Each tick represents ~2 simulated minutes -> scale step cleanly for lively visual pace
                km_per_tick = (eff_speed / 60.0) * 3.8
                v.edge_progress += km_per_tick / dist_km
                v.fuel_pct = max(12.0, round(v.fuel_pct - 0.35, 1))

                if v.edge_progress >= 1.0:
                    v.route_index += 1
                    v.edge_progress = 0.0
                    v.current_node_id = w_id
                    v.x = n_w.x
                    v.y = n_w.y
                    if v.route_index >= len(v.route_nodes) - 1:
                        self._handle_arrival(v, order, sup_map)
                else:
                    v.x = round(n_u.x + (n_w.x - n_u.x) * v.edge_progress, 1)
                    v.y = round(n_u.y + (n_w.y - n_u.y) * v.edge_progress, 1)

    def _handle_arrival(
        self,
        v: Vehicle,
        order: Optional[ReliefOrder],
        sup_map: Dict[str, SupplierDepot],
    ) -> None:
        if v.status == VehicleStatus.EN_ROUTE_SUPPLIER:
            v.status = VehicleStatus.LOADING
            v.action_ticks = 2
        elif v.status == VehicleStatus.EN_ROUTE_DELIVERY:
            v.status = VehicleStatus.UNLOADING
            v.action_ticks = 1

    # ---------------- Interactive Operator Actions ----------------

    def set_paused(self, paused: bool) -> SimulationState:
        with self._lock:
            self.paused = paused
            return self.get_state()

    def set_speed(self, speed: int) -> SimulationState:
        with self._lock:
            self.speed = max(1, min(5, speed))
            return self.get_state()

    def set_mode(self, autonomous_mode: bool) -> SimulationState:
        with self._lock:
            self.autonomous_mode = autonomous_mode
            self.coordinator._emit(
                self.agent_messages,
                self.tick,
                self._sim_time_str(),
                AgentRole.COORDINATOR,
                "BROADCAST",
                "POLICY_CHANGED",
                f"Dispatch policy switched to {'AUTONOMOUS AI' if autonomous_mode else 'HUMAN-IN-THE-LOOP APPROVAL'}.",
                severity="INFO",
            )
            return self.get_state()

    def inject_hazard(
        self,
        x: float,
        y: float,
        hazard_type: HazardType,
        radius: float = 95.0,
        severity: float = 0.85,
        name: Optional[str] = None,
    ) -> SimulationState:
        with self._lock:
            self._weather_seq += 1
            label = name or f"Operator {hazard_type.value.replace('_', ' ').title()} #{self._weather_seq}"
            cell = WeatherCell(
                id=f"W{self._weather_seq}",
                name=label,
                hazard_type=hazard_type,
                x=max(50.0, min(950.0, x)),
                y=max(50.0, min(600.0, y)),
                radius=max(50.0, min(160.0, radius)),
                severity=max(0.3, min(1.0, severity)),
                wind_kmh=95.0 if hazard_type == HazardType.CYCLONE_WIND else 55.0,
                rainfall_mmh=70.0 if hazard_type == HazardType.FLOOD else 15.0,
                vx=0.45 if hazard_type in (HazardType.FLOOD, HazardType.CYCLONE_WIND) else 0.0,
                vy=-0.2 if hazard_type in (HazardType.FLOOD, HazardType.CYCLONE_WIND) else 0.0,
                ttl_ticks=140,
            )
            self.weather_cells.append(cell)
            self.coordinator._emit(
                self.agent_messages,
                self.tick,
                self._sim_time_str(),
                AgentRole.SENTINEL,
                "BROADCAST",
                "HAZARD_INJECTED",
                f"New hazard detected: {label} (severity {int(cell.severity * 100)}%, radius {int(cell.radius)}).",
                severity="CRITICAL",
            )
            self.coordinator.run_cycle(
                self.tick,
                self._sim_time_str(),
                self.autonomous_mode,
                self.nodes_by_id,
                self.edges,
                self.weather_cells,
                self.suppliers,
                self.demand_zones,
                self.vehicles,
                self.orders,
                self.agent_messages,
            )
            return self.get_state()

    def toggle_edge_closure(self, edge_id: str) -> SimulationState:
        with self._lock:
            for edge in self.edges:
                if edge.id == edge_id:
                    edge.manual_closed = not edge.manual_closed
                    action = "CLOSED" if edge.manual_closed else "REOPENED"
                    self.coordinator._emit(
                        self.agent_messages,
                        self.tick,
                        self._sim_time_str(),
                        AgentRole.SENTINEL,
                        AgentRole.PATHFINDER.value,
                        "MANUAL_CORRIDOR_TOGGLE",
                        f"Operator {action} {edge.name}. Pathfinder recalculating active fleet routes.",
                        severity="WARN" if edge.manual_closed else "SUCCESS",
                    )
                    break
            self.coordinator.run_cycle(
                self.tick,
                self._sim_time_str(),
                self.autonomous_mode,
                self.nodes_by_id,
                self.edges,
                self.weather_cells,
                self.suppliers,
                self.demand_zones,
                self.vehicles,
                self.orders,
                self.agent_messages,
            )
            return self.get_state()

    def trigger_demand_spike(self, demand_zone_id: str, supply_type: SupplyType) -> SimulationState:
        with self._lock:
            for zone in self.demand_zones:
                if zone.id == demand_zone_id:
                    zone.stock[supply_type] = max(5, int(zone.stock.get(supply_type, 40) * 0.3))
                    zone.urgency = Urgency.CRITICAL
                    self.coordinator._emit(
                        self.agent_messages,
                        self.tick,
                        self._sim_time_str(),
                        AgentRole.SCOUT,
                        AgentRole.COORDINATOR.value,
                        "DEMAND_SURGE",
                        f"CRITICAL surge at {zone.name}: {supply_type.value} reserves dropped to {zone.stock[supply_type]}u!",
                        severity="CRITICAL",
                    )
                    break
            self.coordinator.run_cycle(
                self.tick,
                self._sim_time_str(),
                self.autonomous_mode,
                self.nodes_by_id,
                self.edges,
                self.weather_cells,
                self.suppliers,
                self.demand_zones,
                self.vehicles,
                self.orders,
                self.agent_messages,
            )
            return self.get_state()

    def approve_order(self, order_id: str) -> SimulationState:
        with self._lock:
            order = next((o for o in self.orders if o.id == order_id), None)
            if not order or order.status != OrderStatus.PENDING_APPROVAL:
                return self.get_state()
            vehicle = next((v for v in self.vehicles if v.id == order.vehicle_id), None)
            sup = next((s for s in self.suppliers if s.id == order.supplier_id), None)
            if not vehicle or not sup or not order.route_plan:
                return self.get_state()

            pickup_plan = find_safe_route(
                self.nodes_by_id,
                self.edges,
                vehicle.current_node_id,
                sup.node_id,
                vehicle.vehicle_type,
                vehicle.speed_kmh,
                self.weather_cells,
            )
            self.coordinator.activate_dispatch(
                self.tick,
                self._sim_time_str(),
                order,
                vehicle,
                pickup_plan,
                order.route_plan,
                self.agent_messages,
            )
            return self.get_state()

    def reject_order(self, order_id: str) -> SimulationState:
        with self._lock:
            order = next((o for o in self.orders if o.id == order_id), None)
            if not order or order.status != OrderStatus.PENDING_APPROVAL:
                return self.get_state()
            sup = next((s for s in self.suppliers if s.id == order.supplier_id), None)
            if sup:
                sup.reserved[order.supply_type] = max(
                    0, sup.reserved.get(order.supply_type, 0) - order.quantity
                )
            vehicle = next((v for v in self.vehicles if v.id == order.vehicle_id), None)
            if vehicle:
                vehicle.status = VehicleStatus.IDLE
                vehicle.assigned_order_id = None
            order.status = OrderStatus.BLOCKED
            order.decision_trace.append(f"T+{self.tick}: Operator held/rejected dispatch.")
            self.coordinator._emit(
                self.agent_messages,
                self.tick,
                self._sim_time_str(),
                AgentRole.COORDINATOR,
                "BROADCAST",
                "ORDER_HELD",
                f"Operator held {order.id}; {vehicle.callsign if vehicle else 'unit'} returned to standby.",
                order_id=order.id,
                severity="WARN",
            )
            return self.get_state()

    def execute_operator_command(self, command: str) -> dict:
        with self._lock:
            cmd = command.strip()
            lower = cmd.lower()
            action_taken = "Command acknowledged by Mission Coordinator."

            if not cmd:
                return {"reply": "Please enter a tactical command.", "state": self.get_state()}

            if "pause" in lower or "halt" in lower:
                self.paused = True
                action_taken = "Simulation paused. Fleet telemetry frozen for inspection."
            elif "resume" in lower or "start" in lower or "play" in lower:
                self.paused = False
                action_taken = "Simulation resumed. Autonomous agents monitoring live corridors."
            elif "manual" in lower or "approval" in lower or "hitl" in lower:
                self.set_mode(False)
                action_taken = "Switched to Human-in-the-Loop approval mode for critical/high-risk dispatches."
            elif "auto" in lower:
                self.set_mode(True)
                action_taken = "Switched to Autonomous AI coordination mode."
            elif "clear" in lower and ("road" in lower or "hazard" in lower or "weather" in lower or "storm" in lower):
                for e in self.edges:
                    e.manual_closed = False
                self.weather_cells = []
                self.coordinator._emit(
                    self.agent_messages,
                    self.tick,
                    self._sim_time_str(),
                    AgentRole.SENTINEL,
                    "BROADCAST",
                    "ALL_CLEAR",
                    "Operator cleared active hazards and manual closures; all corridors reopening.",
                    severity="SUCCESS",
                )
                self.coordinator.run_cycle(
                    self.tick,
                    self._sim_time_str(),
                    self.autonomous_mode,
                    self.nodes_by_id,
                    self.edges,
                    self.weather_cells,
                    self.suppliers,
                    self.demand_zones,
                    self.vehicles,
                    self.orders,
                    self.agent_messages,
                )
                action_taken = "Cleared all active weather hazards and manual road closures."
            elif "flood" in lower or "storm" in lower or "landslide" in lower:
                htype = (
                    HazardType.LANDSLIDE
                    if "landslide" in lower
                    else HazardType.CYCLONE_WIND
                    if "storm" in lower or "wind" in lower
                    else HazardType.FLOOD
                )
                tx, ty = 460.0, 340.0
                for node in self.nodes:
                    if any(tok in lower for tok in node.name.lower().split() if len(tok) > 4):
                        tx, ty = node.x, node.y
                        break
                self.inject_hazard(tx, ty, htype, radius=105.0, severity=0.88)
                action_taken = f"Injected {htype.value} hazard near ({int(tx)}, {int(ty)}). Sentinel & Pathfinder rerouting fleet."
            elif any(k in lower for k in ("prioritize", "surge", "urgent", "mercy", "harbor", "bayshore", "st. jude", "st jude", "valley", "cedar")):
                target_zone = None
                for z in self.demand_zones:
                    tokens = [t for t in re.split(r"[\s.]+", z.name.lower()) if len(t) > 3]
                    if any(t in lower for t in tokens):
                        target_zone = z
                        break
                if target_zone is None:
                    target_zone = self.demand_zones[0]
                stype = SupplyType.MEDICAL if ("med" in lower or "hosp" in lower) else (
                    SupplyType.POWER_FUEL if ("fuel" in lower or "power" in lower or "gen" in lower) else
                    SupplyType.FOOD if "food" in lower else SupplyType.WATER
                )
                self.trigger_demand_spike(target_zone.id, stype)
                action_taken = f"Prioritized {target_zone.name} for {stype.value}. Scout & Dispatcher accelerating relief convoy."
            else:
                self.coordinator._emit(
                    self.agent_messages,
                    self.tick,
                    self._sim_time_str(),
                    AgentRole.COORDINATOR,
                    "BROADCAST",
                    "OPERATOR_DIRECTIVE",
                    f"Operator directive logged: '{cmd}'",
                    severity="INFO",
                )
                action_taken = f"Directive '{cmd}' broadcast to all 5 AI coordination agents."

            return {"reply": action_taken, "state": self.get_state()}

    async def generate_ai_sitrep(self, api_key: Optional[str] = None) -> dict:
        state = self.get_state()
        key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()

        metrics = state.metrics
        blocked_names = [e.name for e in state.edges if e.is_closed]
        critical_zones = [z.name for z in state.demand_zones if z.urgency == Urgency.CRITICAL]

        if key:
            prompt = (
                "You are AEGIS Coordinator, an emergency logistics AI. Summarize the live situation in 4 crisp bullet points "
                "(Threat Picture, Supply Bottlenecks, Active Routing Actions, Immediate Recommendation). "
                f"Scenario: {state.scenario_name} at {state.sim_time_str}. "
                f"Metrics: active_orders={metrics.active_orders}, delivered={metrics.delivered_orders}, "
                f"blocked_corridors={blocked_names}, critical_zones={critical_zones}, "
                f"fleet_utilization={metrics.fleet_utilization_pct}%, reroutes={metrics.total_reroutes}."
            )
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.post(
                        url,
                        json={"contents": [{"parts": [{"text": prompt}]}]},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        text = (
                            data.get("candidates", [{}])[0]
                            .get("content", {})
                            .get("parts", [{}])[0]
                            .get("text", "")
                        )
                        if text:
                            return {"source": "gemini-2.5-flash", "sitrep": text}
            except Exception:
                pass

        # Deterministic multi-agent executive SitRep fallback
        lines = [
            f"• Threat Picture ({state.sim_time_str}): {metrics.active_hazards} active weather/hazard cells closing {metrics.blocked_corridors} corridors ({', '.join(blocked_names[:3]) or 'none'}).",
            f"• Critical Demand: {len(critical_zones)} zones at CRITICAL threshold ({', '.join(critical_zones) or 'all zones stabilized'}).",
            f"• Multi-Agent Logistics: {metrics.active_orders} convoys active, {metrics.delivered_orders} missions completed, {metrics.total_reroutes} dynamic hazard detours executed.",
            f"• Coordinator Guidance: Fleet utilization at {metrics.fleet_utilization_pct}%. Maintain AMPHIB-03/04 on floodplains and SKYHAWK-06 UAV on severed corridors.",
        ]
        return {"source": "aegis-autonomous-core", "sitrep": "\n".join(lines)}

    def _compute_metrics(self) -> SystemMetrics:
        active = [o for o in self.orders if o.status in (OrderStatus.IN_TRANSIT, OrderStatus.ROUTING, OrderStatus.SOURCING)]
        delivered = [o for o in self.orders if o.status == OrderStatus.DELIVERED]
        pending_app = [o for o in self.orders if o.status == OrderStatus.PENDING_APPROVAL]
        blocked = [o for o in self.orders if o.status == OrderStatus.BLOCKED]

        eta_vals = [o.eta_minutes for o in active if o.eta_minutes > 0]
        avg_eta = round(sum(eta_vals) / len(eta_vals), 1) if eta_vals else 0.0

        busy_v = sum(1 for v in self.vehicles if v.status != VehicleStatus.IDLE)
        fleet_util = round((busy_v / len(self.vehicles)) * 100.0, 1) if self.vehicles else 0.0

        # Critical needs met % = average stock/target across demand zones
        ratios: List[float] = []
        people_served = 0
        for z in self.demand_zones:
            people_served += z.people_served
            for stype, tgt in z.target_stock.items():
                if tgt > 0:
                    ratios.append(min(1.0, z.stock.get(stype, 0) / tgt))
        needs_met = round((sum(ratios) / len(ratios)) * 100.0, 1) if ratios else 100.0

        # Safe route compliance: % of active/delivered orders using routes with risk_score < 0.55
        routed = [o for o in self.orders if o.route_plan is not None]
        safe_routed = [o for o in routed if o.route_plan and o.route_plan.risk_score < 0.55]
        compliance = round((len(safe_routed) / len(routed)) * 100.0, 1) if routed else 100.0

        return SystemMetrics(
            active_orders=len(active),
            delivered_orders=len(delivered),
            pending_approval_orders=len(pending_app),
            blocked_orders=len(blocked),
            avg_eta_minutes=avg_eta,
            safe_route_compliance_pct=compliance,
            fleet_utilization_pct=fleet_util,
            critical_needs_met_pct=needs_met,
            people_served=people_served,
            blocked_corridors=sum(1 for e in self.edges if e.is_closed),
            active_hazards=len(self.weather_cells),
            total_reroutes=sum(v.reroutes_count for v in self.vehicles),
        )

    def get_state(self) -> SimulationState:
        with self._lock:
            return SimulationState(
                scenario_id=self.scenario_id,
                scenario_name=self.scenario_name,
                scenario_description=self.scenario_description,
                tick=self.tick,
                sim_time_str=self._sim_time_str(),
                paused=self.paused,
                speed=self.speed,
                autonomous_mode=self.autonomous_mode,
                nodes=self.nodes,
                edges=self.edges,
                weather_cells=self.weather_cells,
                suppliers=self.suppliers,
                demand_zones=self.demand_zones,
                vehicles=self.vehicles,
                orders=self.orders[:40],
                agent_messages=list(reversed(self.agent_messages[-45:])),
                metrics=self._compute_metrics(),
            )
