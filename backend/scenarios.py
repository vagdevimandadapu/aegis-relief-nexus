from __future__ import annotations

from typing import Dict, List

from .models import (
    DemandZone,
    Edge,
    HazardType,
    Node,
    SupplierDepot,
    SupplyType,
    Urgency,
    Vehicle,
    VehicleStatus,
    VehicleType,
    WeatherCell,
)


def _base_nodes() -> List[Node]:
    return [
        Node(id="N_WEST_PORT", name="Westport Logistics Hub", x=105, y=450, kind="SUPPLIER", elevation_m=8),
        Node(id="N_NORTH_DEPOT", name="Highland Regional Depot", x=255, y=130, kind="SUPPLIER", elevation_m=140),
        Node(id="N_CENTRAL_HUB", name="Metro Central Command", x=455, y=315, kind="HUB", elevation_m=32),
        Node(id="N_MED_DEPOT", name="BioMed Cold-Chain Depot", x=660, y=145, kind="SUPPLIER", elevation_m=65),
        Node(id="N_EAST_DEPOT", name="Eastgate Supply Terminal", x=875, y=340, kind="SUPPLIER", elevation_m=28),
        Node(id="N_JCT_NW", name="Riverbend Junction", x=250, y=325, kind="JUNCTION", elevation_m=18),
        Node(id="N_JCT_SW", name="Delta Crossing", x=275, y=520, kind="JUNCTION", elevation_m=6),
        Node(id="N_JCT_NC", name="Oakridge Pass", x=460, y=140, kind="JUNCTION", elevation_m=185),
        Node(id="N_JCT_SC", name="Bridgewater South", x=530, y=485, kind="JUNCTION", elevation_m=12),
        Node(id="N_JCT_NE", name="Crestview Exchange", x=745, y=245, kind="JUNCTION", elevation_m=54),
        Node(id="N_MERCY_HOSP", name="Mercy General Hospital", x=625, y=320, kind="HOSPITAL", elevation_m=25),
        Node(id="N_HARBOR_SHELTER", name="Harborview Relief Shelter", x=410, y=565, kind="SHELTER", elevation_m=5),
        Node(id="N_VALLEY_SHELTER", name="Cedar Valley Camp", x=370, y=215, kind="SHELTER", elevation_m=72),
        Node(id="N_EAST_HOSP", name="St. Jude Trauma Center", x=845, y=170, kind="HOSPITAL", elevation_m=42),
        Node(id="N_COAST_SHELTER", name="Bayshore Evacuation Zone", x=760, y=525, kind="SHELTER", elevation_m=7),
    ]


def _base_edges() -> List[Edge]:
    return [
        Edge(id="E1", source="N_WEST_PORT", target="N_JCT_NW", name="Westport Arterial", road_type="ARTERIAL", distance_km=22, base_speed_kmh=65, flood_prone=True),
        Edge(id="E2", source="N_WEST_PORT", target="N_JCT_SW", name="Coastal Causeway", road_type="COASTAL", distance_km=24, base_speed_kmh=60, flood_prone=True),
        Edge(id="E3", source="N_NORTH_DEPOT", target="N_JCT_NW", name="North Foothill Rd", road_type="ARTERIAL", distance_km=26, base_speed_kmh=70),
        Edge(id="E4", source="N_NORTH_DEPOT", target="N_JCT_NC", name="Highland Expressway", road_type="HIGHWAY", distance_km=25, base_speed_kmh=85),
        Edge(id="E5", source="N_NORTH_DEPOT", target="N_VALLEY_SHELTER", name="Cedar Ridge Connector", road_type="MOUNTAIN_PASS", distance_km=19, base_speed_kmh=55),
        Edge(id="E6", source="N_JCT_NW", target="N_VALLEY_SHELTER", name="Valley Access Rd", road_type="ARTERIAL", distance_km=18, base_speed_kmh=60),
        Edge(id="E7", source="N_JCT_NW", target="N_CENTRAL_HUB", name="West River Bridge", road_type="BRIDGE", distance_km=25, base_speed_kmh=70, flood_prone=True),
        Edge(id="E8", source="N_JCT_NW", target="N_JCT_SW", name="Floodplain Bypass", road_type="ARTERIAL", distance_km=23, base_speed_kmh=58, flood_prone=True),
        Edge(id="E9", source="N_JCT_SW", target="N_HARBOR_SHELTER", name="South Delta Bridge", road_type="BRIDGE", distance_km=19, base_speed_kmh=55, flood_prone=True),
        Edge(id="E10", source="N_VALLEY_SHELTER", target="N_JCT_NC", name="Oakridge Switchback", road_type="MOUNTAIN_PASS", distance_km=16, base_speed_kmh=50),
        Edge(id="E11", source="N_VALLEY_SHELTER", target="N_CENTRAL_HUB", name="Central Valley Pike", road_type="ARTERIAL", distance_km=17, base_speed_kmh=65),
        Edge(id="E12", source="N_JCT_NC", target="N_CENTRAL_HUB", name="North-South Freeway", road_type="HIGHWAY", distance_km=22, base_speed_kmh=90),
        Edge(id="E13", source="N_JCT_NC", target="N_MED_DEPOT", name="Northern Beltway", road_type="HIGHWAY", distance_km=24, base_speed_kmh=90),
        Edge(id="E14", source="N_CENTRAL_HUB", target="N_MERCY_HOSP", name="Metro Medical Corridor", road_type="HIGHWAY", distance_km=20, base_speed_kmh=85),
        Edge(id="E15", source="N_CENTRAL_HUB", target="N_JCT_SC", name="Midtown South Bridge", road_type="BRIDGE", distance_km=23, base_speed_kmh=68, flood_prone=True),
        Edge(id="E16", source="N_JCT_SC", target="N_HARBOR_SHELTER", name="Harbor Link Rd", road_type="COASTAL", distance_km=18, base_speed_kmh=58, flood_prone=True),
        Edge(id="E17", source="N_JCT_SC", target="N_COAST_SHELTER", name="Bayshore Highway", road_type="COASTAL", distance_km=28, base_speed_kmh=72, flood_prone=True),
        Edge(id="E18", source="N_JCT_SC", target="N_MERCY_HOSP", name="Southgate Arterial", road_type="ARTERIAL", distance_km=21, base_speed_kmh=65),
        Edge(id="E19", source="N_MED_DEPOT", target="N_MERCY_HOSP", name="BioMed Express Link", road_type="HIGHWAY", distance_km=21, base_speed_kmh=82),
        Edge(id="E20", source="N_MED_DEPOT", target="N_JCT_NE", name="Crestview Spine", road_type="ARTERIAL", distance_km=16, base_speed_kmh=70),
        Edge(id="E21", source="N_MED_DEPOT", target="N_EAST_HOSP", name="East Ridge Parkway", road_type="HIGHWAY", distance_km=23, base_speed_kmh=85),
        Edge(id="E22", source="N_JCT_NE", target="N_MERCY_HOSP", name="Mercy East Approach", road_type="ARTERIAL", distance_km=17, base_speed_kmh=68),
        Edge(id="E23", source="N_JCT_NE", target="N_EAST_HOSP", name="St. Jude Parkway", road_type="ARTERIAL", distance_km=15, base_speed_kmh=72),
        Edge(id="E24", source="N_JCT_NE", target="N_EAST_DEPOT", name="Eastgate Corridor", road_type="HIGHWAY", distance_km=19, base_speed_kmh=85),
        Edge(id="E25", source="N_MERCY_HOSP", target="N_EAST_DEPOT", name="Cross-Metro Freeway", road_type="HIGHWAY", distance_km=30, base_speed_kmh=88),
        Edge(id="E26", source="N_EAST_DEPOT", target="N_COAST_SHELTER", name="Eastern Coastal Rd", road_type="COASTAL", distance_km=25, base_speed_kmh=64, flood_prone=True),
    ]


def _base_suppliers() -> List[SupplierDepot]:
    return [
        SupplierDepot(
            id="SUP_WEST",
            name="Westport Bulk Logistics",
            node_id="N_WEST_PORT",
            inventory={
                SupplyType.WATER: 520,
                SupplyType.FOOD: 440,
                SupplyType.MEDICAL: 90,
                SupplyType.POWER_FUEL: 340,
                SupplyType.SHELTER: 280,
            },
            cold_chain_ready=False,
        ),
        SupplierDepot(
            id="SUP_NORTH",
            name="Highland Strategic Reserve",
            node_id="N_NORTH_DEPOT",
            inventory={
                SupplyType.WATER: 410,
                SupplyType.FOOD: 380,
                SupplyType.MEDICAL: 160,
                SupplyType.POWER_FUEL: 420,
                SupplyType.SHELTER: 350,
            },
            cold_chain_ready=True,
        ),
        SupplierDepot(
            id="SUP_MED",
            name="BioMed Cold-Chain Hub",
            node_id="N_MED_DEPOT",
            inventory={
                SupplyType.WATER: 180,
                SupplyType.FOOD: 120,
                SupplyType.MEDICAL: 460,
                SupplyType.POWER_FUEL: 110,
                SupplyType.SHELTER: 90,
            },
            cold_chain_ready=True,
        ),
        SupplierDepot(
            id="SUP_EAST",
            name="Eastgate Relief Terminal",
            node_id="N_EAST_DEPOT",
            inventory={
                SupplyType.WATER: 460,
                SupplyType.FOOD: 410,
                SupplyType.MEDICAL: 180,
                SupplyType.POWER_FUEL: 300,
                SupplyType.SHELTER: 310,
            },
            cold_chain_ready=True,
        ),
    ]


def _base_vehicles(nodes_by_id: Dict[str, Node]) -> List[Vehicle]:
    specs = [
        ("V1", "ATLAS-01", VehicleType.HEAVY_TRUCK, "N_NORTH_DEPOT", 120, 74.0, False, False, False),
        ("V2", "ATLAS-02", VehicleType.HEAVY_TRUCK, "N_EAST_DEPOT", 120, 74.0, False, False, False),
        ("V3", "AMPHIB-03", VehicleType.AMPHIBIOUS_4X4, "N_WEST_PORT", 75, 58.0, False, True, False),
        ("V4", "AMPHIB-04", VehicleType.AMPHIBIOUS_4X4, "N_CENTRAL_HUB", 75, 58.0, False, True, False),
        ("V5", "MEDVAC-05", VehicleType.COLD_CHAIN_VAN, "N_MED_DEPOT", 80, 82.0, True, False, False),
        ("V6", "SKYHAWK-06", VehicleType.CARGO_DRONE, "N_CENTRAL_HUB", 45, 115.0, True, False, True),
    ]
    vehicles: List[Vehicle] = []
    for vid, callsign, vtype, nid, cap, spd, cold, amph, air in specs:
        n = nodes_by_id[nid]
        vehicles.append(
            Vehicle(
                id=vid,
                callsign=callsign,
                vehicle_type=vtype,
                status=VehicleStatus.IDLE,
                current_node_id=nid,
                x=n.x,
                y=n.y,
                capacity_units=cap,
                speed_kmh=spd,
                cold_chain=cold,
                amphibious=amph,
                airborne=air,
            )
        )
    return vehicles


SCENARIO_META = {
    "cyclone_flood": {
        "name": "Cyclone & Coastal Riverine Flood",
        "description": "Category-3 cyclone driving coastal surge and river overflow across southern deltas and bridges.",
    },
    "earthquake_landslide": {
        "name": "Mountain Quake & Landslide Cut-Off",
        "description": "6.8M tremor triggering highland landslides, power outages, and severed valley passes.",
    },
    "urban_grid_surge": {
        "name": "Urban Grid Failure & Supply Surge",
        "description": "Regional blackout causing hospital generator fuel depletion and surging shelter demand.",
    },
}


def build_scenario(scenario_id: str) -> dict:
    if scenario_id not in SCENARIO_META:
        scenario_id = "cyclone_flood"

    nodes = _base_nodes()
    nodes_by_id = {n.id: n for n in nodes}
    edges = _base_edges()
    suppliers = _base_suppliers()
    vehicles = _base_vehicles(nodes_by_id)

    if scenario_id == "cyclone_flood":
        weather_cells = [
            WeatherCell(
                id="W1",
                name="Delta Storm Surge",
                hazard_type=HazardType.FLOOD,
                x=330,
                y=515,
                radius=118,
                severity=0.86,
                wind_kmh=92,
                rainfall_mmh=68,
                vx=1.4,
                vy=-0.35,
                ttl_ticks=240,
            ),
            WeatherCell(
                id="W2",
                name="Riverbend Overflow",
                hazard_type=HazardType.FLOOD,
                x=345,
                y=335,
                radius=92,
                severity=0.72,
                wind_kmh=64,
                rainfall_mmh=54,
                vx=0.9,
                vy=0.25,
                ttl_ticks=220,
            ),
            WeatherCell(
                id="W3",
                name="Bayshore Squall Line",
                hazard_type=HazardType.CYCLONE_WIND,
                x=705,
                y=490,
                radius=95,
                severity=0.64,
                wind_kmh=105,
                rainfall_mmh=44,
                vx=-0.8,
                vy=-0.5,
                ttl_ticks=200,
            ),
        ]
        demand_zones = [
            DemandZone(
                id="DZ_HARBOR",
                name="Harborview Relief Shelter",
                node_id="N_HARBOR_SHELTER",
                facility_type="SHELTER",
                population=2400,
                urgency=Urgency.CRITICAL,
                stock={SupplyType.WATER: 28, SupplyType.FOOD: 40, SupplyType.MEDICAL: 24, SupplyType.POWER_FUEL: 30, SupplyType.SHELTER: 45},
                target_stock={SupplyType.WATER: 150, SupplyType.FOOD: 130, SupplyType.MEDICAL: 70, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 110},
                burn_rate={SupplyType.WATER: 3, SupplyType.FOOD: 2, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 1},
            ),
            DemandZone(
                id="DZ_MERCY",
                name="Mercy General Hospital",
                node_id="N_MERCY_HOSP",
                facility_type="HOSPITAL",
                population=1150,
                urgency=Urgency.HIGH,
                stock={SupplyType.WATER: 80, SupplyType.FOOD: 75, SupplyType.MEDICAL: 22, SupplyType.POWER_FUEL: 35, SupplyType.SHELTER: 60},
                target_stock={SupplyType.WATER: 120, SupplyType.FOOD: 100, SupplyType.MEDICAL: 110, SupplyType.POWER_FUEL: 110, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 3, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 0},
            ),
            DemandZone(
                id="DZ_COAST",
                name="Bayshore Evacuation Zone",
                node_id="N_COAST_SHELTER",
                facility_type="SHELTER",
                population=1850,
                urgency=Urgency.HIGH,
                stock={SupplyType.WATER: 38, SupplyType.FOOD: 45, SupplyType.MEDICAL: 36, SupplyType.POWER_FUEL: 52, SupplyType.SHELTER: 30},
                target_stock={SupplyType.WATER: 140, SupplyType.FOOD: 120, SupplyType.MEDICAL: 65, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 120},
                burn_rate={SupplyType.WATER: 3, SupplyType.FOOD: 2, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 2},
            ),
            DemandZone(
                id="DZ_VALLEY",
                name="Cedar Valley Camp",
                node_id="N_VALLEY_SHELTER",
                facility_type="SHELTER",
                population=950,
                urgency=Urgency.MODERATE,
                stock={SupplyType.WATER: 95, SupplyType.FOOD: 82, SupplyType.MEDICAL: 54, SupplyType.POWER_FUEL: 70, SupplyType.SHELTER: 80},
                target_stock={SupplyType.WATER: 120, SupplyType.FOOD: 110, SupplyType.MEDICAL: 70, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 100},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 2, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 1},
            ),
            DemandZone(
                id="DZ_STJUDE",
                name="St. Jude Trauma Center",
                node_id="N_EAST_HOSP",
                facility_type="HOSPITAL",
                population=880,
                urgency=Urgency.MODERATE,
                stock={SupplyType.WATER: 90, SupplyType.FOOD: 85, SupplyType.MEDICAL: 48, SupplyType.POWER_FUEL: 75, SupplyType.SHELTER: 65},
                target_stock={SupplyType.WATER: 110, SupplyType.FOOD: 100, SupplyType.MEDICAL: 105, SupplyType.POWER_FUEL: 100, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 1, SupplyType.FOOD: 1, SupplyType.MEDICAL: 2, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 0},
            ),
        ]

    elif scenario_id == "earthquake_landslide":
        weather_cells = [
            WeatherCell(
                id="W1",
                name="Oakridge Landslide Zone",
                hazard_type=HazardType.LANDSLIDE,
                x=420,
                y=165,
                radius=95,
                severity=0.9,
                wind_kmh=22,
                rainfall_mmh=10,
                vx=0.1,
                vy=0.05,
                ttl_ticks=260,
            ),
            WeatherCell(
                id="W2",
                name="Midtown Bridge Fracture",
                hazard_type=HazardType.BRIDGE_WASHOUT,
                x=495,
                y=400,
                radius=78,
                severity=0.88,
                wind_kmh=18,
                rainfall_mmh=0,
                vx=0.0,
                vy=0.0,
                ttl_ticks=260,
            ),
            WeatherCell(
                id="W3",
                name="Crestview Aftershock Debris",
                hazard_type=HazardType.LANDSLIDE,
                x=770,
                y=215,
                radius=76,
                severity=0.74,
                wind_kmh=24,
                rainfall_mmh=5,
                vx=0.2,
                vy=-0.1,
                ttl_ticks=200,
            ),
        ]
        demand_zones = [
            DemandZone(
                id="DZ_VALLEY",
                name="Cedar Valley Camp",
                node_id="N_VALLEY_SHELTER",
                facility_type="SHELTER",
                population=1950,
                urgency=Urgency.CRITICAL,
                stock={SupplyType.WATER: 26, SupplyType.FOOD: 34, SupplyType.MEDICAL: 18, SupplyType.POWER_FUEL: 22, SupplyType.SHELTER: 25},
                target_stock={SupplyType.WATER: 150, SupplyType.FOOD: 130, SupplyType.MEDICAL: 90, SupplyType.POWER_FUEL: 110, SupplyType.SHELTER: 130},
                burn_rate={SupplyType.WATER: 3, SupplyType.FOOD: 2, SupplyType.MEDICAL: 2, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 2},
            ),
            DemandZone(
                id="DZ_STJUDE",
                name="St. Jude Trauma Center",
                node_id="N_EAST_HOSP",
                facility_type="HOSPITAL",
                population=1320,
                urgency=Urgency.CRITICAL,
                stock={SupplyType.WATER: 62, SupplyType.FOOD: 70, SupplyType.MEDICAL: 16, SupplyType.POWER_FUEL: 26, SupplyType.SHELTER: 50},
                target_stock={SupplyType.WATER: 120, SupplyType.FOOD: 100, SupplyType.MEDICAL: 120, SupplyType.POWER_FUEL: 110, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 3, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 0},
            ),
            DemandZone(
                id="DZ_MERCY",
                name="Mercy General Hospital",
                node_id="N_MERCY_HOSP",
                facility_type="HOSPITAL",
                population=1100,
                urgency=Urgency.HIGH,
                stock={SupplyType.WATER: 70, SupplyType.FOOD: 75, SupplyType.MEDICAL: 34, SupplyType.POWER_FUEL: 44, SupplyType.SHELTER: 65},
                target_stock={SupplyType.WATER: 120, SupplyType.FOOD: 100, SupplyType.MEDICAL: 110, SupplyType.POWER_FUEL: 100, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 2, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 0},
            ),
            DemandZone(
                id="DZ_HARBOR",
                name="Harborview Relief Shelter",
                node_id="N_HARBOR_SHELTER",
                facility_type="SHELTER",
                population=1400,
                urgency=Urgency.MODERATE,
                stock={SupplyType.WATER: 85, SupplyType.FOOD: 78, SupplyType.MEDICAL: 58, SupplyType.POWER_FUEL: 65, SupplyType.SHELTER: 75},
                target_stock={SupplyType.WATER: 130, SupplyType.FOOD: 120, SupplyType.MEDICAL: 70, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 110},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 2, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 1},
            ),
            DemandZone(
                id="DZ_COAST",
                name="Bayshore Evacuation Zone",
                node_id="N_COAST_SHELTER",
                facility_type="SHELTER",
                population=1200,
                urgency=Urgency.MODERATE,
                stock={SupplyType.WATER: 92, SupplyType.FOOD: 90, SupplyType.MEDICAL: 60, SupplyType.POWER_FUEL: 72, SupplyType.SHELTER: 80},
                target_stock={SupplyType.WATER: 130, SupplyType.FOOD: 120, SupplyType.MEDICAL: 70, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 110},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 1},
            ),
        ]

    else:  # urban_grid_surge
        weather_cells = [
            WeatherCell(
                id="W1",
                name="Metro Substation Blackout",
                hazard_type=HazardType.GRID_OUTAGE,
                x=555,
                y=280,
                radius=95,
                severity=0.62,
                wind_kmh=42,
                rainfall_mmh=18,
                vx=0.4,
                vy=0.3,
                ttl_ticks=220,
            ),
            WeatherCell(
                id="W2",
                name="Southern Flash Rain",
                hazard_type=HazardType.FLOOD,
                x=640,
                y=505,
                radius=88,
                severity=0.74,
                wind_kmh=58,
                rainfall_mmh=62,
                vx=-0.7,
                vy=-0.25,
                ttl_ticks=200,
            ),
        ]
        demand_zones = [
            DemandZone(
                id="DZ_MERCY",
                name="Mercy General Hospital",
                node_id="N_MERCY_HOSP",
                facility_type="HOSPITAL",
                population=1600,
                urgency=Urgency.CRITICAL,
                stock={SupplyType.WATER: 45, SupplyType.FOOD: 60, SupplyType.MEDICAL: 25, SupplyType.POWER_FUEL: 14, SupplyType.SHELTER: 50},
                target_stock={SupplyType.WATER: 130, SupplyType.FOOD: 110, SupplyType.MEDICAL: 120, SupplyType.POWER_FUEL: 140, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 3, SupplyType.POWER_FUEL: 4, SupplyType.SHELTER: 0},
            ),
            DemandZone(
                id="DZ_COAST",
                name="Bayshore Evacuation Zone",
                node_id="N_COAST_SHELTER",
                facility_type="SHELTER",
                population=2200,
                urgency=Urgency.CRITICAL,
                stock={SupplyType.WATER: 30, SupplyType.FOOD: 28, SupplyType.MEDICAL: 40, SupplyType.POWER_FUEL: 20, SupplyType.SHELTER: 42},
                target_stock={SupplyType.WATER: 150, SupplyType.FOOD: 140, SupplyType.MEDICAL: 80, SupplyType.POWER_FUEL: 110, SupplyType.SHELTER: 120},
                burn_rate={SupplyType.WATER: 3, SupplyType.FOOD: 3, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 1},
            ),
            DemandZone(
                id="DZ_HARBOR",
                name="Harborview Relief Shelter",
                node_id="N_HARBOR_SHELTER",
                facility_type="SHELTER",
                population=1750,
                urgency=Urgency.HIGH,
                stock={SupplyType.WATER: 42, SupplyType.FOOD: 48, SupplyType.MEDICAL: 44, SupplyType.POWER_FUEL: 32, SupplyType.SHELTER: 55},
                target_stock={SupplyType.WATER: 140, SupplyType.FOOD: 130, SupplyType.MEDICAL: 75, SupplyType.POWER_FUEL: 100, SupplyType.SHELTER: 110},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 2, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 2, SupplyType.SHELTER: 1},
            ),
            DemandZone(
                id="DZ_STJUDE",
                name="St. Jude Trauma Center",
                node_id="N_EAST_HOSP",
                facility_type="HOSPITAL",
                population=950,
                urgency=Urgency.HIGH,
                stock={SupplyType.WATER: 75, SupplyType.FOOD: 80, SupplyType.MEDICAL: 32, SupplyType.POWER_FUEL: 28, SupplyType.SHELTER: 60},
                target_stock={SupplyType.WATER: 110, SupplyType.FOOD: 100, SupplyType.MEDICAL: 110, SupplyType.POWER_FUEL: 120, SupplyType.SHELTER: 70},
                burn_rate={SupplyType.WATER: 1, SupplyType.FOOD: 1, SupplyType.MEDICAL: 2, SupplyType.POWER_FUEL: 3, SupplyType.SHELTER: 0},
            ),
            DemandZone(
                id="DZ_VALLEY",
                name="Cedar Valley Camp",
                node_id="N_VALLEY_SHELTER",
                facility_type="SHELTER",
                population=900,
                urgency=Urgency.MODERATE,
                stock={SupplyType.WATER: 88, SupplyType.FOOD: 84, SupplyType.MEDICAL: 62, SupplyType.POWER_FUEL: 70, SupplyType.SHELTER: 82},
                target_stock={SupplyType.WATER: 120, SupplyType.FOOD: 110, SupplyType.MEDICAL: 70, SupplyType.POWER_FUEL: 90, SupplyType.SHELTER: 100},
                burn_rate={SupplyType.WATER: 2, SupplyType.FOOD: 1, SupplyType.MEDICAL: 1, SupplyType.POWER_FUEL: 1, SupplyType.SHELTER: 1},
            ),
        ]

    return {
        "scenario_id": scenario_id,
        "scenario_name": SCENARIO_META[scenario_id]["name"],
        "scenario_description": SCENARIO_META[scenario_id]["description"],
        "nodes": nodes,
        "edges": edges,
        "weather_cells": weather_cells,
        "suppliers": suppliers,
        "demand_zones": demand_zones,
        "vehicles": vehicles,
    }
