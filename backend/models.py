from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class SupplyType(str, Enum):
    WATER = "WATER"
    MEDICAL = "MEDICAL"
    FOOD = "FOOD"
    POWER_FUEL = "POWER_FUEL"
    SHELTER = "SHELTER"


class Urgency(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    STABILIZED = "STABILIZED"


class VehicleType(str, Enum):
    HEAVY_TRUCK = "HEAVY_TRUCK"
    AMPHIBIOUS_4X4 = "AMPHIBIOUS_4X4"
    COLD_CHAIN_VAN = "COLD_CHAIN_VAN"
    CARGO_DRONE = "CARGO_DRONE"


class VehicleStatus(str, Enum):
    IDLE = "IDLE"
    LOADING = "LOADING"
    EN_ROUTE_SUPPLIER = "EN_ROUTE_SUPPLIER"
    EN_ROUTE_DELIVERY = "EN_ROUTE_DELIVERY"
    UNLOADING = "UNLOADING"
    REROUTING = "REROUTING"
    HOLD = "HOLD"


class OrderStatus(str, Enum):
    DETECTED = "DETECTED"
    SOURCING = "SOURCING"
    ROUTING = "ROUTING"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    BLOCKED = "BLOCKED"


class HazardType(str, Enum):
    FLOOD = "FLOOD"
    CYCLONE_WIND = "CYCLONE_WIND"
    LANDSLIDE = "LANDSLIDE"
    BRIDGE_WASHOUT = "BRIDGE_WASHOUT"
    GRID_OUTAGE = "GRID_OUTAGE"


class AgentRole(str, Enum):
    SENTINEL = "SENTINEL"
    SCOUT = "SCOUT"
    PATHFINDER = "PATHFINDER"
    DISPATCHER = "DISPATCHER"
    COORDINATOR = "COORDINATOR"


class Node(BaseModel):
    id: str
    name: str
    x: float
    y: float
    kind: str  # "HUB", "SUPPLIER", "SHELTER", "HOSPITAL", "JUNCTION"
    elevation_m: int = 20


class Edge(BaseModel):
    id: str
    source: str
    target: str
    name: str
    road_type: str  # "HIGHWAY", "ARTERIAL", "BRIDGE", "MOUNTAIN_PASS", "COASTAL"
    distance_km: float
    base_speed_kmh: float
    is_closed: bool = False
    manual_closed: bool = False
    hazard_level: float = 0.0  # 0.0 (clear) to 1.0 (impassable)
    hazard_reason: Optional[str] = None
    flood_prone: bool = False


class WeatherCell(BaseModel):
    id: str
    name: str
    hazard_type: HazardType
    x: float
    y: float
    radius: float
    severity: float  # 0.1 to 1.0
    wind_kmh: float = 35.0
    rainfall_mmh: float = 20.0
    vx: float = 0.0
    vy: float = 0.0
    ttl_ticks: int = 120


class SupplierDepot(BaseModel):
    id: str
    name: str
    node_id: str
    status: str = "OPERATIONAL"  # "OPERATIONAL", "LOW_STOCK", "ISOLATED"
    inventory: Dict[SupplyType, int]
    reserved: Dict[SupplyType, int] = Field(default_factory=dict)
    cold_chain_ready: bool = True
    restock_rate: int = 4


class DemandZone(BaseModel):
    id: str
    name: str
    node_id: str
    facility_type: str  # "HOSPITAL", "SHELTER", "DISTRICT_HUB"
    population: int
    urgency: Urgency
    stock: Dict[SupplyType, int]
    target_stock: Dict[SupplyType, int]
    burn_rate: Dict[SupplyType, int]
    people_served: int = 0


class Vehicle(BaseModel):
    id: str
    callsign: str
    vehicle_type: VehicleType
    status: VehicleStatus = VehicleStatus.IDLE
    current_node_id: str
    x: float
    y: float
    capacity_units: int
    speed_kmh: float
    fuel_pct: float = 95.0
    cold_chain: bool = False
    amphibious: bool = False
    airborne: bool = False
    assigned_order_id: Optional[str] = None
    route_nodes: List[str] = Field(default_factory=list)
    route_index: int = 0
    edge_progress: float = 0.0
    cargo: Dict[SupplyType, int] = Field(default_factory=dict)
    action_ticks: int = 0
    reroutes_count: int = 0


class RoutePlan(BaseModel):
    node_path: List[str]
    edge_ids: List[str]
    total_km: float
    eta_minutes: float
    risk_score: float
    uses_air_corridor: bool = False
    detour_avoided: List[str] = Field(default_factory=list)
    rationale: str = ""


class ReliefOrder(BaseModel):
    id: str
    created_tick: int
    demand_zone_id: str
    demand_zone_name: str
    supply_type: SupplyType
    quantity: int
    urgency: Urgency
    status: OrderStatus
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    vehicle_id: Optional[str] = None
    vehicle_callsign: Optional[str] = None
    route_plan: Optional[RoutePlan] = None
    decision_trace: List[str] = Field(default_factory=list)
    eta_minutes: float = 0.0
    delivered_tick: Optional[int] = None


class AgentMessage(BaseModel):
    id: str
    tick: int
    timestamp: str
    sender: AgentRole
    recipient: str  # AgentRole or "BROADCAST"
    message_type: str
    summary: str
    order_id: Optional[str] = None
    severity: str = "INFO"  # "INFO", "WARN", "CRITICAL", "SUCCESS"


class SystemMetrics(BaseModel):
    active_orders: int
    delivered_orders: int
    pending_approval_orders: int
    blocked_orders: int
    avg_eta_minutes: float
    safe_route_compliance_pct: float
    fleet_utilization_pct: float
    critical_needs_met_pct: float
    people_served: int
    blocked_corridors: int
    active_hazards: int
    total_reroutes: int


class SimulationState(BaseModel):
    scenario_id: str
    scenario_name: str
    scenario_description: str
    tick: int
    sim_time_str: str
    paused: bool
    speed: int
    autonomous_mode: bool
    nodes: List[Node]
    edges: List[Edge]
    weather_cells: List[WeatherCell]
    suppliers: List[SupplierDepot]
    demand_zones: List[DemandZone]
    vehicles: List[Vehicle]
    orders: List[ReliefOrder]
    agent_messages: List[AgentMessage]
    metrics: SystemMetrics
