"""Automated Pipelines & AI MCN Growth OS endpoints (A/B, Auto-Engagement, Warmup, Self-Evolving Optimizer + Rollback)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..models import EngagementTask, Pipeline, PromptVersion
from ..schemas import PipelineCreateRequest
from ..services.growth_engine import (
    execute_pipeline_run,
    rollback_prompt_version,
    run_auto_engagement,
    run_self_evolving_optimizer,
    run_warmup_and_discovery,
)

router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])


def _ser_pipeline(p: Pipeline) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "source_ids": p.source_ids_json or [],
        "target_account_ids": p.target_account_ids_json or [],
        "target_languages": p.target_languages_json or ["zh"],
        "modalities": p.modalities_json or ["image_cards", "short_video"],
        "schedule_cron": p.schedule_cron,
        "breaking_sprint_enabled": p.breaking_sprint_enabled,
        "ab_testing_enabled": p.ab_testing_enabled,
        "ab_variants_count": p.ab_variants_count,
        "quality_threshold": p.quality_threshold,
        "theme": p.theme,
        "enabled": p.enabled,
        "last_run_at": p.last_run_at.isoformat() if p.last_run_at else None,
    }


@router.get("")
async def list_pipelines(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Pipeline).where(Pipeline.workspace_id == auth.workspace_id).order_by(desc(Pipeline.created_at))
    )
    return [_ser_pipeline(p) for p in res.scalars().all()]


@router.post("")
async def create_pipeline(
    payload: PipelineCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    p = Pipeline(
        workspace_id=auth.workspace_id,
        name=payload.name,
        description=payload.description,
        source_ids_json=payload.source_ids,
        target_account_ids_json=payload.target_account_ids,
        target_languages_json=payload.target_languages,
        modalities_json=payload.modalities,
        schedule_cron=payload.schedule_cron,
        breaking_sprint_enabled=payload.breaking_sprint_enabled,
        ab_testing_enabled=payload.ab_testing_enabled,
        ab_variants_count=payload.ab_variants_count,
        quality_threshold=payload.quality_threshold,
        theme=payload.theme,
        enabled=payload.enabled,
    )
    db.add(p)
    await db.flush()
    return _ser_pipeline(p)


@router.post("/{pipeline_id}/run")
async def run_pipeline(
    pipeline_id: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    p = await db.get(Pipeline, pipeline_id)
    if not p or p.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return await execute_pipeline_run(db, p, base_url=str(request.base_url).rstrip("/"))


# --- Growth OS: Auto-Engagement, Warmup & Discovery, Self-Evolving Optimizer ---

@router.get("/growth/engagement")
async def list_engagement_tasks(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(EngagementTask)
        .where(EngagementTask.workspace_id == auth.workspace_id)
        .order_by(desc(EngagementTask.created_at))
        .limit(50)
    )
    return [
        {
            "id": t.id,
            "account_id": t.account_id,
            "task_type": t.task_type,
            "comment_author": t.comment_author,
            "comment_text": t.comment_text,
            "proposed_reply": t.proposed_reply,
            "sentiment": t.sentiment,
            "requires_approval": t.requires_approval,
            "status": t.status,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in res.scalars().all()
    ]


@router.post("/growth/engagement/run")
async def trigger_auto_engagement(
    account_id: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    tasks = await run_auto_engagement(db, auth.workspace_id, account_id=account_id)
    return {"created": len(tasks), "tasks": tasks}


@router.post("/growth/engagement/{task_id}/approve")
async def approve_engagement_task(
    task_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(EngagementTask, task_id)
    if not task or task.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="EngagementTask not found")
    task.status = "executed"
    task.requires_approval = False
    return {"ok": True, "id": task.id, "status": task.status}


@router.post("/growth/warmup/run")
async def trigger_warmup(
    keyword: str = "AI Agent 工作流",
    account_id: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await run_warmup_and_discovery(db, auth.workspace_id, account_id=account_id, keyword=keyword)


@router.get("/growth/prompt-versions")
async def list_prompt_versions(
    account_id: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(PromptVersion).where(PromptVersion.workspace_id == auth.workspace_id)
    if account_id:
        stmt = stmt.where(PromptVersion.account_id == account_id)
    res = await db.execute(stmt.order_by(desc(PromptVersion.created_at)).limit(40))
    return [
        {
            "id": pv.id,
            "account_id": pv.account_id,
            "version_number": pv.version_number,
            "persona_prompt": pv.persona_prompt,
            "source_weights": pv.source_weights_json,
            "rationale": pv.rationale,
            "metrics_baseline": pv.metrics_baseline_json,
            "is_active": pv.is_active,
            "created_at": pv.created_at.isoformat() if pv.created_at else None,
        }
        for pv in res.scalars().all()
    ]


@router.post("/growth/optimizer/run")
async def trigger_optimizer(
    account_id: str | None = None,
    auto_apply: bool = True,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await run_self_evolving_optimizer(db, auth.workspace_id, account_id=account_id, auto_apply=auto_apply)


@router.post("/growth/prompt-versions/{version_id}/rollback")
async def rollback_prompt(
    version_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await rollback_prompt_version(db, auth.workspace_id, version_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
