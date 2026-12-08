from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path
from typing import Set

from pydantic import BaseModel
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from .engine import SimulationEngine
from .models import HazardType, SupplyType
from .scenarios import SCENARIO_META

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

engine = SimulationEngine("cyclone_flood")
ws_clients: Set[WebSocket] = set()
_sim_task: asyncio.Task | None = None


class ScenarioRequest(BaseModel):
    scenario_id: str


class HazardRequest(BaseModel):
    x: float
    y: float
    hazard_type: HazardType = HazardType.FLOOD
    radius: float = 95.0
    severity: float = 0.85
    name: str | None = None


class DemandSpikeRequest(BaseModel):
    demand_zone_id: str
    supply_type: SupplyType = SupplyType.WATER


class CommandRequest(BaseModel):
    command: str


class SitrepRequest(BaseModel):
    api_key: str | None = None


async def broadcast_state() -> None:
    if not ws_clients:
        return
    payload = engine.get_state().model_dump_json()
    stale: list[WebSocket] = []
    for ws in list(ws_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            stale.append(ws)
    for ws in stale:
        ws_clients.discard(ws)


async def simulation_loop() -> None:
    while True:
        try:
            if not engine.paused:
                engine.step()
                await broadcast_state()
            interval = max(0.25, 1.2 / max(1, engine.speed))
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(1.0)


@contextlib.asynccontextmanager
async def lifespan(app: Starlette):
    global _sim_task
    _sim_task = asyncio.create_task(simulation_loop())
    try:
        yield
    finally:
        if _sim_task:
            _sim_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await _sim_task


async def index(request: Request) -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "tick": engine.tick, "scenario": engine.scenario_id})


async def get_state(request: Request) -> JSONResponse:
    return JSONResponse(json.loads(engine.get_state().model_dump_json()))


async def get_scenarios(request: Request) -> JSONResponse:
    return JSONResponse(SCENARIO_META)


async def post_scenario(request: Request) -> JSONResponse:
    body = ScenarioRequest(**(await request.json()))
    state = engine.load_scenario(body.scenario_id)
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_step(request: Request) -> JSONResponse:
    state = engine.step()
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_pause(request: Request) -> JSONResponse:
    data = await request.json()
    state = engine.set_paused(bool(data.get("paused", not engine.paused)))
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_speed(request: Request) -> JSONResponse:
    data = await request.json()
    state = engine.set_speed(int(data.get("speed", 1)))
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_mode(request: Request) -> JSONResponse:
    data = await request.json()
    state = engine.set_mode(bool(data.get("autonomous_mode", True)))
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_hazard(request: Request) -> JSONResponse:
    req = HazardRequest(**(await request.json()))
    state = engine.inject_hazard(
        x=req.x,
        y=req.y,
        hazard_type=req.hazard_type,
        radius=req.radius,
        severity=req.severity,
        name=req.name,
    )
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_toggle_edge(request: Request) -> JSONResponse:
    edge_id = request.path_params["edge_id"]
    state = engine.toggle_edge_closure(edge_id)
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_demand_spike(request: Request) -> JSONResponse:
    req = DemandSpikeRequest(**(await request.json()))
    state = engine.trigger_demand_spike(req.demand_zone_id, req.supply_type)
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_approve_order(request: Request) -> JSONResponse:
    order_id = request.path_params["order_id"]
    state = engine.approve_order(order_id)
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_reject_order(request: Request) -> JSONResponse:
    order_id = request.path_params["order_id"]
    state = engine.reject_order(order_id)
    await broadcast_state()
    return JSONResponse(json.loads(state.model_dump_json()))


async def post_command(request: Request) -> JSONResponse:
    req = CommandRequest(**(await request.json()))
    res = engine.execute_operator_command(req.command)
    await broadcast_state()
    return JSONResponse({
        "reply": res["reply"],
        "state": json.loads(res["state"].model_dump_json()),
    })


async def post_sitrep(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    req = SitrepRequest(**body)
    res = await engine.generate_ai_sitrep(req.api_key)
    return JSONResponse(res)


async def ws_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    ws_clients.add(websocket)
    try:
        await websocket.send_text(engine.get_state().model_dump_json())
        while True:
            # Keep connection open; ignore client pings/messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ws_clients.discard(websocket)


routes = [
    Route("/", index, methods=["GET"]),
    Route("/api/health", health, methods=["GET"]),
    Route("/api/state", get_state, methods=["GET"]),
    Route("/api/scenarios", get_scenarios, methods=["GET"]),
    Route("/api/scenario", post_scenario, methods=["POST"]),
    Route("/api/step", post_step, methods=["POST"]),
    Route("/api/pause", post_pause, methods=["POST"]),
    Route("/api/speed", post_speed, methods=["POST"]),
    Route("/api/mode", post_mode, methods=["POST"]),
    Route("/api/hazard", post_hazard, methods=["POST"]),
    Route("/api/edge/{edge_id}/toggle", post_toggle_edge, methods=["POST"]),
    Route("/api/demand/spike", post_demand_spike, methods=["POST"]),
    Route("/api/orders/{order_id}/approve", post_approve_order, methods=["POST"]),
    Route("/api/orders/{order_id}/reject", post_reject_order, methods=["POST"]),
    Route("/api/command", post_command, methods=["POST"]),
    Route("/api/sitrep", post_sitrep, methods=["POST"]),
    WebSocketRoute("/ws", ws_endpoint),
    Mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static"),
]

app = Starlette(routes=routes, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
