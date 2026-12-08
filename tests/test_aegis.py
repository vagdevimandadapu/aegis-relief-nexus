from __future__ import annotations

import sys
from pathlib import Path

from starlette.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.app import app
from backend.engine import SimulationEngine
from backend.models import HazardType, OrderStatus, SupplyType, VehicleType
from backend.routing import evaluate_network_hazards, find_safe_route


def test_safe_route_avoids_closed_corridor():
    engine = SimulationEngine("cyclone_flood")
    # Close West River Bridge (E7: N_JCT_NW <-> N_CENTRAL_HUB)
    for e in engine.edges:
        if e.id == "E7":
            e.manual_closed = True
    evaluate_network_hazards(engine.nodes_by_id, engine.edges, [])

    plan = find_safe_route(
        engine.nodes_by_id,
        engine.edges,
        "N_JCT_NW",
        "N_CENTRAL_HUB",
        VehicleType.HEAVY_TRUCK,
        74.0,
        [],
    )
    assert plan is not None
    assert "E7" not in plan.edge_ids
    assert plan.node_path[0] == "N_JCT_NW"
    assert plan.node_path[-1] == "N_CENTRAL_HUB"


def test_drone_airlift_fallback_when_ground_severed():
    engine = SimulationEngine("cyclone_flood")
    # Isolate Mercy General Hospital on all ground edges
    for e in engine.edges:
        if e.source == "N_MERCY_HOSP" or e.target == "N_MERCY_HOSP":
            e.manual_closed = True
    evaluate_network_hazards(engine.nodes_by_id, engine.edges, [])

    truck_plan = find_safe_route(
        engine.nodes_by_id,
        engine.edges,
        "N_CENTRAL_HUB",
        "N_MERCY_HOSP",
        VehicleType.HEAVY_TRUCK,
        74.0,
        [],
    )
    assert truck_plan is None

    drone_plan = find_safe_route(
        engine.nodes_by_id,
        engine.edges,
        "N_CENTRAL_HUB",
        "N_MERCY_HOSP",
        VehicleType.CARGO_DRONE,
        115.0,
        [],
    )
    assert drone_plan is not None
    assert drone_plan.uses_air_corridor is True


def test_autonomous_multi_agent_delivery_lifecycle():
    engine = SimulationEngine("cyclone_flood")
    state0 = engine.get_state()
    assert len(state0.orders) >= 1
    assert any(m.sender.value == "SCOUT" for m in state0.agent_messages)
    assert any(m.sender.value == "COORDINATOR" for m in state0.agent_messages)

    # Run ticks until at least one order is delivered
    delivered = 0
    for _ in range(45):
        st = engine.step()
        delivered = st.metrics.delivered_orders
        if delivered > 0:
            break

    assert delivered > 0
    assert engine.get_state().metrics.people_served > 0


def test_dynamic_reroute_on_hazard_injection():
    engine = SimulationEngine("urban_grid_surge")
    for _ in range(3):
        engine.step()

    # Inject severe landslide/flood directly over Metro Central Command / Mercy corridor
    st = engine.inject_hazard(540, 315, HazardType.LANDSLIDE, radius=130, severity=0.95)
    assert st.metrics.blocked_corridors >= 1
    assert any(
        m.message_type in ("CORRIDOR_BLOCKED", "DYNAMIC_REROUTE", "HAZARD_INJECTED")
        for m in st.agent_messages
    )


def test_hitl_approval_and_rejection_flow():
    engine = SimulationEngine("urban_grid_surge")
    engine.set_mode(False)  # HITL mode
    engine.trigger_demand_spike("DZ_VALLEY", SupplyType.WATER)
    for _ in range(10):
        engine.step()
        if any(o.status == OrderStatus.PENDING_APPROVAL for o in engine.orders):
            break

    pending = [o for o in engine.orders if o.status == OrderStatus.PENDING_APPROVAL]
    assert len(pending) >= 1
    oid = pending[0].id
    st = engine.approve_order(oid)
    approved = next(o for o in st.orders if o.id == oid)
    assert approved.status == OrderStatus.IN_TRANSIT


def test_api_endpoints_and_sitrep():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        r_state = client.get("/api/state")
        assert r_state.status_code == 200
        assert r_state.json()["scenario_id"] == "cyclone_flood"

        r_cmd = client.post("/api/command", json={"command": "Prioritize Mercy General Hospital medical"})
        assert r_cmd.status_code == 200
        assert "Mercy General Hospital" in r_cmd.json()["reply"]

        r_sitrep = client.post("/api/sitrep", json={})
        assert r_sitrep.status_code == 200
        assert r_sitrep.json()["source"] == "aegis-autonomous-core"
        assert "Threat Picture" in r_sitrep.json()["sitrep"]
