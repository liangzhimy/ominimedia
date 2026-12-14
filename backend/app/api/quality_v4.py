"""OmniMedia Studio v4.0 Quality Diagnostics, Telemetry & Self-Healing Repair API."""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..core.telemetry import telemetry_collector
from ..database import get_db
from ..schemas import QualityRepairRequest
from ..services.quality_diagnostics import run_quality_diagnostics, run_self_repair

router = APIRouter(prefix="/api/v4/quality", tags=["v4-quality-telemetry"])


@router.get("/diagnostics")
async def api_quality_diagnostics(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Run the 6-pillar engineering & product quality audit for the active workspace."""
    return await run_quality_diagnostics(db, auth.workspace_id)


@router.get("/telemetry")
async def api_quality_telemetry(
    _auth: AuthContext = Depends(get_current_auth),
):
    """Return live rolling-window HTTP telemetry snapshot (latency percentiles, errors, top routes)."""
    return telemetry_collector.snapshot()


@router.post("/repair")
async def api_quality_repair(
    payload: QualityRepairRequest = Body(default_factory=QualityRepairRequest),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Execute self-healing repair actions (stuck jobs, temp cache, compliance rules, templates)."""
    return await run_self_repair(
        db,
        auth.workspace_id,
        actions=payload.actions,
        actor_name=auth.username,
        actor_user_id=auth.user_id,
    )
