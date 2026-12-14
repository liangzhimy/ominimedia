"""Real-time WebSocket EventBus & Distributed Executor Node RPC/Takeover Relay."""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket


@dataclass
class ConnectedExecutor:
    node_id: str
    workspace_id: str
    name: str
    region: str
    node_type: str
    capabilities: list[str]
    websocket: WebSocket
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_screenshot_b64: str = ""


class EventBus:
    def __init__(self) -> None:
        # workspace_id -> set of console websockets
        self._console_clients: dict[str, set[WebSocket]] = {}
        # node_id -> ConnectedExecutor
        self._executors: dict[str, ConnectedExecutor] = {}
        # request_id -> Future for synchronous RPC calls to executor nodes / chrome extension
        self._pending_rpc: dict[str, asyncio.Future] = {}
        # job_id -> latest interactive takeover frame & state
        self._takeover_frames: dict[str, dict[str, Any]] = {}

    # --- Console WebSockets ---

    async def register_console(self, workspace_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._console_clients.setdefault(workspace_id, set()).add(ws)

    def unregister_console(self, workspace_id: str, ws: WebSocket) -> None:
        clients = self._console_clients.get(workspace_id)
        if clients:
            clients.discard(ws)

    async def broadcast(self, workspace_id: str, event_type: str, payload: dict[str, Any]) -> None:
        message = {
            "event": event_type,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        clients = list(self._console_clients.get(workspace_id, set()))
        dead: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.unregister_console(workspace_id, ws)

    # --- Executor Nodes & Chrome MV3 Extension WebSockets ---

    async def register_executor(self, executor: ConnectedExecutor) -> None:
        self._executors[executor.node_id] = executor
        await self.broadcast(
            executor.workspace_id,
            "executor.online",
            {
                "node_id": executor.node_id,
                "name": executor.name,
                "region": executor.region,
                "node_type": executor.node_type,
                "capabilities": executor.capabilities,
            },
        )

    async def unregister_executor(self, node_id: str) -> None:
        ex = self._executors.pop(node_id, None)
        if ex:
            await self.broadcast(
                ex.workspace_id,
                "executor.offline",
                {"node_id": node_id, "name": ex.name},
            )

    def list_online_executors(
        self,
        workspace_id: str,
        region: str | None = None,
        capability: str | None = None,
        node_type: str | None = None,
    ) -> list[ConnectedExecutor]:
        results = []
        for ex in self._executors.values():
            if ex.workspace_id != workspace_id:
                continue
            if region and ex.region != region:
                continue
            if capability and capability not in ex.capabilities:
                continue
            if node_type and ex.node_type != node_type:
                continue
            results.append(ex)
        return results

    def get_executor(self, node_id: str) -> ConnectedExecutor | None:
        return self._executors.get(node_id)

    async def send_rpc(
        self,
        node_id: str,
        command: str,
        payload: dict[str, Any],
        timeout: float = 45.0,
    ) -> dict[str, Any]:
        ex = self._executors.get(node_id)
        if not ex:
            raise RuntimeError(f"Executor node {node_id} is offline")
        req_id = f"rpc_{uuid.uuid4().hex[:12]}"
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending_rpc[req_id] = fut
        try:
            await ex.websocket.send_json(
                {
                    "type": "rpc_request",
                    "request_id": req_id,
                    "command": command,
                    "payload": payload,
                }
            )
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending_rpc.pop(req_id, None)

    def resolve_rpc(self, request_id: str, result: dict[str, Any]) -> None:
        fut = self._pending_rpc.get(request_id)
        if fut and not fut.done():
            fut.set_result(result)

    # --- Interactive Risk Takeover Frames ---

    def update_takeover_frame(self, job_id: str, frame_data: dict[str, Any]) -> None:
        self._takeover_frames[job_id] = {
            **frame_data,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_takeover_frame(self, job_id: str) -> dict[str, Any] | None:
        return self._takeover_frames.get(job_id)


event_bus = EventBus()
