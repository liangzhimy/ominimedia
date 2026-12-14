"""OmniMedia Studio v2.0 FastAPI Control Plane Entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .api import (
    accounts,
    auth,
    brand_intel,
    commerce_calendar,
    content,
    executors,
    export_autopilot,
    mcp,
    media,
    pipelines,
    publish,
    quality_v4,
    settings,
    studio_stream,
    studio_v4,
)
from .api import sources as sources_api
from .config import BASE_DIR, get_settings
from .core.events import event_bus
from .core.security import decode_access_token
from .core.telemetry import TelemetryMiddleware
from .database import get_session_factory, init_db
from .drivers.chrome_cdp_driver import cdp_warm_pool
from .models import Workspace
from .services.background_runner import background_runner
from .services.card_renderer import render_pool
from .services.seed import ensure_bootstrap_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    await init_db()
    factory = get_session_factory()
    async with factory() as db:
        await ensure_bootstrap_data(db)
    if cfg.enable_scheduler:
        background_runner.start()
    yield
    background_runner.stop()
    await render_pool.close()
    await cdp_warm_pool.close()


app = FastAPI(
    title="OmniMedia Studio v4.0 — Prism Atelier",
    description="Flagship Global AI Self-Media Content Factory & AI MCN Growth OS",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(TelemetryMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register REST, MCP, v3.0 & v4.0 routers
app.include_router(auth.router)
app.include_router(sources_api.router)
app.include_router(content.router)
app.include_router(pipelines.router)
app.include_router(accounts.router)
app.include_router(executors.router)
app.include_router(publish.router)
app.include_router(settings.router)
app.include_router(media.router)
app.include_router(mcp.router)
app.include_router(brand_intel.router)
app.include_router(studio_stream.router)
app.include_router(commerce_calendar.router)
app.include_router(commerce_calendar.redirect_router)
app.include_router(studio_v4.router)
app.include_router(export_autopilot.router)
app.include_router(quality_v4.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "version": "4.0.0",
        "edition": "Prism Atelier",
        "scheduler": background_runner.status(),
    }


@app.websocket("/ws/executor")
async def top_level_executor_ws(websocket: WebSocket, pairing_token: str = Query(default="")):
    """Canonical executor node WebSocket endpoint (/ws/executor?pairing_token=...)."""
    await executors.handle_executor_ws(websocket, pairing_token)


@app.websocket("/ws/events")
async def console_events_ws(websocket: WebSocket, token: str = Query(default="")):
    """Real-time EventBus stream for Web Console live notifications & takeover updates."""
    workspace_id = ""
    if token:
        try:
            workspace_id = decode_access_token(token).get("ws", "")
        except Exception:
            pass
    if not workspace_id:
        factory = get_session_factory()
        async with factory() as db:
            ws = (await db.execute(select(Workspace).limit(1))).scalar_one_or_none()
            workspace_id = ws.id if ws else "default"

    await event_bus.register_console(workspace_id, websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        event_bus.unregister_console(workspace_id, websocket)


# Mount modular frontend console & bespoke Prism Atelier assets
FRONTEND_DIR = BASE_DIR / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
    if (FRONTEND_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")


@app.get("/", include_in_schema=False)
async def serve_console():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return {"message": "OmniMedia Studio v4.0 Prism Atelier API running."}
