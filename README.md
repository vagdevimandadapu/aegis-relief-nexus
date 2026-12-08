# AEGIS Relief Nexus

**AI-Powered Emergency Supply Chain & Multi-Agent Safe-Route Command Platform**

AEGIS Relief Nexus coordinates emergency relief logistics during floods, cyclones, earthquakes, and urban grid disruptions using a collaborative network of 5 specialized AI agents, real-time hazard modeling, and risk-aware vehicle routing.

## Key Capabilities

- **Continuous Weather & Fleet Telemetry:** Live simulation loop streaming updates over WebSockets (`/ws`) with moving storm/flood/landslide cells and real-time fleet GPS tracking.
- **Regional Supply & Demand Matching:** Tracks hospital and shelter reserves across 5 supply categories (`WATER`, `MEDICAL`, `FOOD`, `POWER_FUEL`, `SHELTER`) and prevents inventory double-booking via supplier reservations.
- **Risk-Aware Safe-Route Pathfinder:** A* pathfinding factoring live road closures, hazard severity, vehicle capability (`HEAVY_TRUCK`, `AMPHIBIOUS_4X4`, `COLD_CHAIN_VAN`, `CARGO_DRONE`), and direct UAV airlift fallback when ground corridors are severed.
- **5-Agent Collaborative Network:**
  - `SENTINEL` — Monitors weather cells and broadcasts corridor closure/clearance alerts.
  - `SCOUT` — Detects shortages at demand zones and reserves optimal regional supplier stock.
  - `PATHFINDER` — Computes hazard-avoiding routes and dynamically reroutes in-transit convoys.
  - `DISPATCHER` — Matches orders to optimal vehicles based on ETA, capacity, and cold-chain needs.
  - `COORDINATOR` — Resolves priority conflicts, logs explainable decision traces, and supports both **Autonomous AI** and **Human-in-the-Loop (HITL)** approval modes.
- **Interactive Command Center:** Click-to-close roads, click-to-inject floods/cyclones/landslides, natural-language operator command bar, and executive **AI SitRep** (offline deterministic core or optional `gemini-2.5-flash` via API key).

## Quick Start

```bash
pip install -r requirements.txt
python3 run.py
```

Open `http://127.0.0.1:8765` in your browser.

## Run Tests

```bash
python3 -m pytest -v tests/test_aegis.py
```
