"""OmniMedia Studio v4.0 Smart Calendar Auto-Pilot & Delivery ZIP Asset Export Studio API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..models import ContentVariant
from ..schemas import CalendarAutoFillRequest
from ..services.export_studio import (
    build_master_zip_bundle,
    build_variant_zip_bundle,
    build_workspace_snapshot,
    generate_srt_from_scenes,
)
from ..services.smart_scheduler import auto_fill_golden_calendar

router = APIRouter(prefix="/api/v4", tags=["v4-export-autopilot"])


@router.post("/calendar/auto-fill")
async def api_calendar_auto_fill(
    payload: CalendarAutoFillRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Auto-fill ready/needs_review variants into platform golden slots with strict >=35m anti-collision."""
    return await auto_fill_golden_calendar(
        db,
        auth.workspace_id,
        days=payload.days,
        max_jobs=payload.max_jobs,
        dry_run=payload.dry_run,
        platform=payload.platform,
        actor_user_id=auth.user_id,
        actor_name=auth.username,
    )


@router.get("/export/masters/{master_id}/bundle.zip")
async def api_export_master_zip_bundle(
    master_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Download complete ZIP_DEFLATED delivery bundle for a MasterContent and all its ContentVariants."""
    try:
        zip_bytes, filename = await build_master_zip_bundle(db, auth.workspace_id, master_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/variants/{variant_id}/bundle.zip")
async def api_export_variant_zip_bundle(
    variant_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Download single-variant ZIP delivery bundle with manifest, copy, subtitles, and media assets."""
    try:
        zip_bytes, filename = await build_variant_zip_bundle(db, auth.workspace_id, variant_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/variants/{variant_id}/subtitles.srt")
async def api_export_variant_subtitles_srt(
    variant_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Download standards-compliant .srt subtitles generated from a variant's script_scenes_json."""
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")

    srt_text = generate_srt_from_scenes(
        variant.script_scenes_json or [],
        fallback_title=variant.title,
    )
    filename = f"subtitles_{variant.id}.srt"
    return Response(
        content=srt_text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/workspace-snapshot")
async def api_export_workspace_snapshot(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Download a structured, secret-free JSON snapshot of workspace configuration and entities."""
    try:
        return await build_workspace_snapshot(db, auth.workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
