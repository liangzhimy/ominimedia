"""Distributed Executor Nodes, Pairing Token Security, WebSockets (/ws/executor, /ws/events), and Interactive Takeover."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.events import ConnectedExecutor, event_bus
from ..core.locks import resource_locks
from ..core.security import (
    AuthContext,
    authenticate_executor_pairing_token,
    generate_pairing_token,
    get_current_auth,
)
from ..database import get_db, get_session_factory
from ..drivers.chrome_cdp_driver import cdp_warm_pool
from ..drivers.mobile_emu_driver import MobileEmulatorDriver
from ..models import Account, ExecutorNode, PublishJob, utcnow
from ..schemas import ExecutorNodeCreateRequest, TakeoverActionRequest
from ..services.publish_scheduler import resume_risk_paused_job

router = APIRouter(prefix="/api/executors", tags=["executors"])


def _ser_node(n: ExecutorNode) -> dict:
    live = event_bus.get_executor(n.id)
    return {
        "id": n.id,
        "name": n.name,
        "region": n.region,
        "node_type": n.node_type,
        "capabilities": n.capabilities_json or [],
        "pairing_token_prefix": n.pairing_token_prefix,
        "is_revoked": n.is_revoked,
        "status": "online" if live else ("revoked" if n.is_revoked else n.status),
        "live_connected": bool(live),
        "current_ip": n.current_ip,
        "last_heartbeat_at": n.last_heartbeat_at.isoformat() if n.last_heartbeat_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


@router.get("")
async def list_nodes(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ExecutorNode)
        .where(ExecutorNode.workspace_id == auth.workspace_id)
        .order_by(desc(ExecutorNode.created_at))
    )
    return {
        "nodes": [_ser_node(n) for n in res.scalars().all()],
        "locks": resource_locks.snapshot(),
    }


@router.post("")
async def create_node_pairing(
    payload: ExecutorNodeCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    raw_token, prefix, token_hash = generate_pairing_token()
    node = ExecutorNode(
        workspace_id=auth.workspace_id,
        name=payload.name,
        region=payload.region,
        node_type=payload.node_type,
        capabilities_json=payload.capabilities,
        pairing_token_prefix=prefix,
        pairing_token_hash=token_hash,
        status="offline",
    )
    db.add(node)
    await db.flush()
    return {
        "node": _ser_node(node),
        "pairing_token": raw_token,  # Shown once!
        "launch_command": f"python3 executor-agent/agent.py --server http://127.0.0.1:8000 --token {raw_token} --region {payload.region}",
    }


@router.post("/{node_id}/revoke")
async def revoke_node(
    node_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    node = await db.get(ExecutorNode, node_id)
    if not node or node.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Executor node not found")
    node.is_revoked = True
    node.status = "offline"
    live = event_bus.get_executor(node.id)
    if live:
        try:
            await live.websocket.close(code=4003, reason="Pairing token revoked")
        except Exception:
            pass
        await event_bus.unregister_executor(node.id)
    return {"ok": True, "node_id": node.id}


# --- Risk Takeover Canvas API ---

@router.get("/takeover/paused")
async def list_risk_paused_jobs(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(PublishJob)
        .where(PublishJob.workspace_id == auth.workspace_id, PublishJob.status == "risk_paused")
        .order_by(desc(PublishJob.updated_at))
    )
    items = []
    for job in res.scalars().all():
        acc = await db.get(Account, job.account_id)
        frame = event_bus.get_takeover_frame(job.id)
        items.append(
            {
                "job_id": job.id,
                "account_id": job.account_id,
                "account_name": acc.display_name if acc else job.account_id,
                "platform": job.platform,
                "driver": job.driver_used,
                "risk_type": job.risk_type,
                "error_message": job.error_message,
                "executor_node_id": job.executor_node_id,
                "frame": frame,
            }
        )
    return items


@router.post("/takeover/{job_id}/action")
async def send_takeover_action(
    job_id: str,
    payload: TakeoverActionRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Relay real click/drag/type coordinates from Web Console to Playwright CDP or ADB Emulator."""
    job = await db.get(PublishJob, job_id)
    if not job or job.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="PublishJob not found")

    # 1. Local CDP warm pool live interactive page
    local_res = await cdp_warm_pool.relay_takeover_input(
        job_id,
        action=payload.action,
        x=payload.x,
        y=payload.y,
        end_x=payload.end_x,
        end_y=payload.end_y,
        text=payload.text,
    )
    if local_res.get("ok"):
        frame = {
            "job_id": job_id,
            "platform": job.platform,
            "driver": job.driver_used,
            "risk_type": job.risk_type,
            "screenshot_b64": local_res["screenshot_b64"],
            "status_text": local_res.get("status_text", ""),
            "width": local_res.get("width", 1280),
            "height": local_res.get("height", 800),
        }
        event_bus.update_takeover_frame(job_id, frame)
        await event_bus.broadcast(auth.workspace_id, "takeover.frame", {"job_id": job_id, "status_text": frame["status_text"]})
        return {"ok": True, "relay": "local_cdp", **frame}

    # 2. Remote executor-agent WS relay
    if job.executor_node_id and event_bus.get_executor(job.executor_node_id):
        acc = await db.get(Account, job.account_id)
        rpc_res = await event_bus.send_rpc(
            job.executor_node_id,
            "takeover.input",
            {
                "job_id": job_id,
                "action": payload.action,
                "x": payload.x,
                "y": payload.y,
                "end_x": payload.end_x,
                "end_y": payload.end_y,
                "text": payload.text,
                "adb_device_id": acc.adb_device_id if acc else "",
            },
            timeout=20.0,
        )
        return {"ok": True, "relay": "remote_executor", **rpc_res}

    # 3. Direct local ADB relay fallback
    acc = await db.get(Account, job.account_id)
    if acc and acc.adb_device_id:
        drv = MobileEmulatorDriver()
        adb_res = await drv.relay_adb_input(
            acc.adb_device_id,
            action=payload.action,
            x=payload.x,
            y=payload.y,
            end_x=payload.end_x,
            end_y=payload.end_y,
            text=payload.text,
            duration_ms=payload.duration_ms,
        )
        return {"ok": True, "relay": "local_adb", **adb_res}

    return {"ok": False, "error": "No active takeover channel for this job"}


@router.post("/takeover/{job_id}/resume")
async def resume_takeover_job(
    job_id: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(PublishJob, job_id)
    if not job or job.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="PublishJob not found")
    resumed = await resume_risk_paused_job(db, job, base_url=str(request.base_url).rstrip("/"))
    return {
        "ok": resumed.status in {"published", "draft_saved"},
        "job_id": resumed.id,
        "status": resumed.status,
        "driver_used": resumed.driver_used,
        "external_url": resumed.external_url,
    }


# --- WebSocket Handler for Distributed Executor Nodes & Chrome MV3 Extension ---

async def handle_executor_ws(websocket: WebSocket, pairing_token: str) -> None:
    factory = get_session_factory()
    async with factory() as db:
        node = await authenticate_executor_pairing_token(db, pairing_token)
        if not node:
            await websocket.close(code=4001, reason="Invalid or revoked pairing_token")
            return
        node_id = node.id
        workspace_id = node.workspace_id
        node_name = node.name
        node_region = node.region
        node_type = node.node_type
        caps = list(node.capabilities_json or [])

    await websocket.accept()
    client_ip = websocket.client.host if websocket.client else ""

    async with factory() as db:
        n = await db.get(ExecutorNode, node_id)
        if n:
            n.status = "online"
            n.current_ip = client_ip
            n.last_heartbeat_at = utcnow()
            await db.commit()

    connected = ConnectedExecutor(
        node_id=node_id,
        workspace_id=workspace_id,
        name=node_name,
        region=node_region,
        node_type=node_type,
        capabilities=caps,
        websocket=websocket,
    )
    await event_bus.register_executor(connected)

    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")
            if mtype == "hello":
                if msg.get("capabilities"):
                    connected.capabilities = list(msg["capabilities"])
                if msg.get("region"):
                    connected.region = msg["region"]
                async with factory() as db:
                    n = await db.get(ExecutorNode, node_id)
                    if n:
                        n.capabilities_json = connected.capabilities
                        n.region = connected.region
                        n.last_heartbeat_at = utcnow()
                        await db.commit()
            elif mtype == "heartbeat":
                async with factory() as db:
                    n = await db.get(ExecutorNode, node_id)
                    if n:
                        n.last_heartbeat_at = utcnow()
                        await db.commit()
            elif mtype == "rpc_response":
                event_bus.resolve_rpc(msg.get("request_id", ""), msg.get("result", {}))
            elif mtype == "takeover_frame":
                job_id = msg.get("job_id", "")
                if job_id:
                    event_bus.update_takeover_frame(job_id, msg)
                    await event_bus.broadcast(workspace_id, "takeover.frame", {"job_id": job_id})
    except WebSocketDisconnect:
        pass
    finally:
        await event_bus.unregister_executor(node_id)
        async with factory() as db:
            n = await db.get(ExecutorNode, node_id)
            if n:
                n.status = "offline"
                await db.commit()


@router.websocket("/ws")
async def executor_ws_api_path(websocket: WebSocket, pairing_token: str = Query(default="")):
    await handle_executor_ws(websocket, pairing_token)
