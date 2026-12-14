"""OmniMedia Studio v3.0 Growth Commerce, Short-Links, 14-Day Calendar & Collaboration Audit API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..schemas import (
    AuditShareCreateRequest,
    CalendarRescheduleRequest,
    ConversionLinkCreateRequest,
    CostRecordRequest,
    LeadRecordRequest,
    RevisionDiffRequest,
)
from ..services.collab_audit import (
    ScheduleConflictError,
    compute_structured_diff,
    create_readonly_share,
    get_calendar_events,
    get_readonly_share_payload,
    list_audit_logs,
    log_audit_event,
    reschedule_calendar_job,
    serialize_audit_log,
)
from ..services.commerce_roi import (
    compute_roi_summary,
    create_conversion_link,
    list_conversion_links,
    list_cost_entries,
    record_cost_entry,
    record_lead_on_link,
    resolve_and_track_click,
    serialize_conversion_link,
    serialize_cost_entry,
)

router = APIRouter(prefix="/api/v3", tags=["v3-commerce-calendar"])
redirect_router = APIRouter(tags=["v3-short-links"])


# --- Growth Commerce: Short Links & Lead Attribution ---


@router.get("/commerce/links")
async def api_list_conversion_links(
    limit: int = Query(default=100, ge=1, le=200),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    links = await list_conversion_links(db, auth.workspace_id, limit=limit)
    return [serialize_conversion_link(link) for link in links]


@router.post("/commerce/links")
async def api_create_conversion_link(
    payload: ConversionLinkCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        link = await create_conversion_link(
            db,
            auth.workspace_id,
            target_url=payload.target_url,
            publish_job_id=payload.publish_job_id,
            account_id=payload.account_id,
            utm_campaign=payload.utm_campaign,
            short_code=payload.short_code,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await log_audit_event(
        db,
        auth.workspace_id,
        actor_user_id=auth.user_id,
        actor_name=auth.username,
        action="commerce.link_created",
        resource_type="conversion_link",
        resource_id=link.id,
        diff_json={
            "short_code": link.short_code,
            "target_url": link.target_url,
            "utm_campaign": link.utm_campaign,
        },
    )
    return serialize_conversion_link(link)


@router.post("/commerce/links/{link_id}/leads")
async def api_record_lead(
    link_id: str,
    payload: LeadRecordRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        link = await record_lead_on_link(
            db,
            auth.workspace_id,
            link_id,
            name=payload.name,
            contact=payload.contact,
            source_note=payload.source_note,
            revenue_usd=payload.revenue_usd,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    latest_lead = (link.leads_json or [])[-1] if link.leads_json else None
    await log_audit_event(
        db,
        auth.workspace_id,
        actor_user_id=auth.user_id,
        actor_name=auth.username,
        action="commerce.lead_recorded",
        resource_type="conversion_link",
        resource_id=link.id,
        diff_json={
            "lead_name": payload.name,
            "revenue_usd": payload.revenue_usd,
            "total_leads": link.leads_count,
            "total_revenue_usd": link.revenue_usd,
        },
    )
    data = serialize_conversion_link(link)
    data["latest_lead"] = latest_lead
    return data


# --- Growth Commerce: Cost Ledger & ROI Summary ---


@router.get("/commerce/costs")
async def api_list_cost_entries(
    category: str | None = Query(default=None),
    variant_id: str | None = Query(default=None),
    master_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entries = await list_cost_entries(
        db,
        auth.workspace_id,
        category=category,
        variant_id=variant_id,
        master_id=master_id,
        limit=limit,
    )
    return [serialize_cost_entry(entry) for entry in entries]


@router.post("/commerce/costs")
async def api_record_cost_entry(
    payload: CostRecordRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await record_cost_entry(
            db,
            auth.workspace_id,
            master_id=payload.master_id,
            variant_id=payload.variant_id,
            category=payload.category,
            provider=payload.provider,
            model=payload.model,
            input_tokens=payload.input_tokens,
            output_tokens=payload.output_tokens,
            cost_usd=payload.cost_usd,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return serialize_cost_entry(entry)


@router.get("/commerce/roi-summary")
async def api_get_roi_summary(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await compute_roi_summary(db, auth.workspace_id)


# --- 14-Day Multi-Platform Calendar & Rescheduling ---


@router.get("/calendar/events")
async def api_get_calendar_events(
    days: int = Query(default=14, ge=1, le=60),
    start_date: str | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await get_calendar_events(
            db,
            auth.workspace_id,
            days=days,
            start_date=start_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid start_date: {exc}") from exc


@router.patch("/calendar/jobs/{job_id}/reschedule")
async def api_reschedule_calendar_job(
    job_id: str,
    payload: CalendarRescheduleRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await reschedule_calendar_job(
            db,
            auth.workspace_id,
            job_id,
            payload.scheduled_at,
            force=payload.force,
            actor_user_id=auth.user_id,
            actor_name=auth.username,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "conflict_job_ids": exc.conflict_job_ids,
                "account_id": exc.account_id,
            },
        ) from exc


# --- Collaboration Audit, Revision Diff & Read-Only Client Shares ---


@router.get("/audit/logs")
async def api_list_audit_logs(
    resource_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    logs = await list_audit_logs(
        db,
        auth.workspace_id,
        resource_type=resource_type,
        action=action,
        limit=limit,
    )
    return [serialize_audit_log(entry) for entry in logs]


@router.post("/audit/diff")
async def api_compute_revision_diff(
    payload: RevisionDiffRequest,
    auth: AuthContext = Depends(get_current_auth),
):
    _ = auth
    return compute_structured_diff(
        payload.before_text,
        payload.after_text,
        label=payload.label,
    )


@router.post("/audit/shares")
async def api_create_readonly_share(
    payload: AuditShareCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await create_readonly_share(
            db,
            auth.workspace_id,
            actor_user_id=auth.user_id,
            actor_name=auth.username,
            resource_type=payload.resource_type,
            resource_id=payload.resource_id,
            note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/audit/share/{share_token}")
async def api_get_readonly_share(
    share_token: str,
    db: AsyncSession = Depends(get_db),
):
    """Public read-only client preview endpoint (no authentication required)."""
    payload = await get_readonly_share_payload(db, share_token)
    if payload is None:
        raise HTTPException(status_code=404, detail="Share link not found")
    return payload


# --- Public Short-Link Redirect Router ---


@redirect_router.get("/r/{short_code}")
async def api_redirect_short_link(
    short_code: str,
    db: AsyncSession = Depends(get_db),
):
    """Resolve short_code, atomically increment clicks, and 307 redirect with UTM tracking."""
    final_url, link = await resolve_and_track_click(db, short_code)
    if not link or not final_url:
        raise HTTPException(status_code=404, detail="Short link not found")
    return RedirectResponse(url=final_url, status_code=307)
