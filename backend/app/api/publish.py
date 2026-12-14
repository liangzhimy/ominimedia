"""Publish State Machine, Fallback Chain Logs, Metrics 24h/7d Analytics & Overview KPIs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.events import event_bus
from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..models import (
    Account,
    ContentVariant,
    EventCluster,
    ExecutorNode,
    MasterContent,
    MetricSnapshot,
    Pipeline,
    PublishJob,
    Source,
)
from ..schemas import PublishDispatchRequest
from ..services.background_runner import background_runner
from ..services.growth_engine import collect_publish_metrics
from ..services.publish_scheduler import create_publish_job, execute_publish_job, resume_risk_paused_job

router = APIRouter(prefix="/api/publish", tags=["publish"])


def _ser_job(j: PublishJob) -> dict:
    return {
        "id": j.id,
        "idempotency_key": j.idempotency_key,
        "variant_id": j.variant_id,
        "account_id": j.account_id,
        "pipeline_id": j.pipeline_id,
        "platform": j.platform,
        "status": j.status,
        "scheduled_at": j.scheduled_at.isoformat() if j.scheduled_at else None,
        "jitter_seconds": j.jitter_seconds,
        "driver_used": j.driver_used,
        "fallback_trace": j.fallback_trace_json or [],
        "executor_node_id": j.executor_node_id,
        "external_post_id": j.external_post_id,
        "external_url": j.external_url,
        "error_message": j.error_message,
        "risk_type": j.risk_type,
        "retry_count": j.retry_count,
        "published_at": j.published_at.isoformat() if j.published_at else None,
        "created_at": j.created_at.isoformat() if j.created_at else None,
    }


@router.get("/overview")
async def get_overview(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    ws = auth.workspace_id
    sources_cnt = (await db.execute(select(func.count(Source.id)).where(Source.workspace_id == ws))).scalar() or 0
    clusters_cnt = (await db.execute(select(func.count(EventCluster.id)).where(EventCluster.workspace_id == ws))).scalar() or 0
    sprint_clusters = (
        await db.execute(
            select(EventCluster)
            .where(EventCluster.workspace_id == ws, EventCluster.resonance_score >= 90.0)
            .order_by(desc(EventCluster.resonance_score))
            .limit(5)
        )
    ).scalars().all()
    masters_cnt = (await db.execute(select(func.count(MasterContent.id)).where(MasterContent.workspace_id == ws))).scalar() or 0
    variants_cnt = (await db.execute(select(func.count(ContentVariant.id)).where(ContentVariant.workspace_id == ws))).scalar() or 0
    accounts_cnt = (await db.execute(select(func.count(Account.id)).where(Account.workspace_id == ws))).scalar() or 0
    pipelines_cnt = (await db.execute(select(func.count(Pipeline.id)).where(Pipeline.workspace_id == ws))).scalar() or 0
    jobs_res = await db.execute(select(PublishJob).where(PublishJob.workspace_id == ws).order_by(desc(PublishJob.created_at)).limit(50))
    jobs = list(jobs_res.scalars().all())
    published_cnt = sum(1 for j in jobs if j.status == "published")
    risk_paused = [j for j in jobs if j.status == "risk_paused"]

    ab_winners = (
        await db.execute(
            select(ContentVariant)
            .where(ContentVariant.workspace_id == ws, ContentVariant.ab_winner.is_(True))
            .order_by(desc(ContentVariant.updated_at))
            .limit(5)
        )
    ).scalars().all()

    online_nodes = event_bus.list_online_executors(ws)
    total_nodes = (await db.execute(select(func.count(ExecutorNode.id)).where(ExecutorNode.workspace_id == ws))).scalar() or 0

    return {
        "kpis": {
            "sources": sources_cnt,
            "clusters": clusters_cnt,
            "masters": masters_cnt,
            "variants": variants_cnt,
            "accounts": accounts_cnt,
            "pipelines": pipelines_cnt,
            "published_jobs": published_cnt,
            "risk_paused_jobs": len(risk_paused),
            "online_executors": len(online_nodes),
            "total_executors": total_nodes,
        },
        "breaking_candidates": [
            {
                "id": c.id,
                "canonical_title": c.canonical_title,
                "resonance_score": c.resonance_score,
                "signal_count": c.signal_count,
                "status": c.status,
            }
            for c in sprint_clusters
        ],
        "risk_alerts": [
            {"job_id": j.id, "platform": j.platform, "risk_type": j.risk_type, "error": j.error_message}
            for j in risk_paused
        ],
        "ab_winners": [
            {
                "id": v.id,
                "platform": v.platform,
                "ab_group": v.ab_group,
                "ab_hook_style": v.ab_hook_style,
                "title": v.title,
                "quality_score": v.quality_score,
            }
            for v in ab_winners
        ],
        "scheduler": background_runner.status(),
    }


@router.get("/jobs")
async def list_publish_jobs(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(PublishJob)
        .where(PublishJob.workspace_id == auth.workspace_id)
        .order_by(desc(PublishJob.created_at))
        .limit(60)
    )
    return [_ser_job(j) for j in res.scalars().all()]


@router.post("/dispatch")
async def dispatch_publish(
    payload: PublishDispatchRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    variant = await db.get(ContentVariant, payload.variant_id)
    account = await db.get(Account, payload.account_id)
    if not variant or variant.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")
    if not account or account.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")

    job, created = await create_publish_job(
        db,
        auth.workspace_id,
        variant=variant,
        account=account,
        scheduled_at=payload.scheduled_at,
        apply_jitter=False,
    )
    if payload.execute_now and job.status not in {"published", "draft_saved"}:
        job = await execute_publish_job(
            db,
            job,
            simulate_risk=payload.simulate_risk,
            base_url=str(request.base_url).rstrip("/"),
        )
    return {"created": created, "job": _ser_job(job)}


@router.post("/jobs/{job_id}/retry")
async def retry_publish_job(
    job_id: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(PublishJob, job_id)
    if not job or job.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="PublishJob not found")
    if job.status == "risk_paused":
        job = await resume_risk_paused_job(db, job, base_url=str(request.base_url).rstrip("/"))
    else:
        job.retry_count += 1
        job.status = "queued"
        job = await execute_publish_job(db, job, base_url=str(request.base_url).rstrip("/"), force_approve=True)
    return _ser_job(job)


@router.post("/jobs/{job_id}/cancel")
async def cancel_publish_job(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(PublishJob, job_id)
    if not job or job.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="PublishJob not found")
    job.status = "cancelled"
    return _ser_job(job)


@router.get("/metrics")
async def list_metrics(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(MetricSnapshot)
        .where(MetricSnapshot.workspace_id == auth.workspace_id)
        .order_by(desc(MetricSnapshot.captured_at))
        .limit(60)
    )
    snaps = list(res.scalars().all())
    by_platform: dict[str, dict] = {}
    for s in snaps:
        b = by_platform.setdefault(s.platform, {"views": 0, "likes": 0, "comments": 0, "shares": 0, "saves": 0, "count": 0})
        b["views"] += s.views
        b["likes"] += s.likes
        b["comments"] += s.comments
        b["shares"] += s.shares
        b["saves"] += s.saves
        b["count"] += 1
    return {
        "snapshots": [
            {
                "id": s.id,
                "publish_job_id": s.publish_job_id,
                "platform": s.platform,
                "horizon": s.horizon,
                "views": s.views,
                "likes": s.likes,
                "comments": s.comments,
                "shares": s.shares,
                "saves": s.saves,
                "engagement_rate": s.engagement_rate,
                "captured_at": s.captured_at.isoformat() if s.captured_at else None,
            }
            for s in snaps
        ],
        "by_platform": by_platform,
    }


@router.post("/metrics/collect")
async def trigger_metrics_collection(
    horizon: str = "24h",
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    snaps = await collect_publish_metrics(db, auth.workspace_id, horizon=horizon)
    return {"collected": len(snaps), "snapshots": snaps}
