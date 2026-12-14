"""AI Content & Video Factory API: DAG produce, online editor, 4-theme live re-render, partial rewrite, A/B & Breaking Sprint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..core.storage import get_storage
from ..database import get_db
from ..models import ContentVariant, MasterContent, ViralPattern, utcnow
from ..schemas import (
    PartialRewriteRequest,
    ProduceContentRequest,
    RerenderThemeRequest,
    VariantUpdateRequest,
)
from ..services.card_renderer import THEMES
from ..services.content_factory import (
    partial_rewrite_variant,
    produce_master_and_variants,
    rerender_variant_theme,
)
from ..services.growth_engine import evaluate_ab_race, trigger_breaking_sprint

router = APIRouter(prefix="/api/content", tags=["content"])


def _attach_fresh_signed_urls(assets: list[dict], base_url: str) -> list[dict]:
    storage = get_storage()
    enriched = []
    for a in assets or []:
        item = dict(a)
        if item.get("storage_key"):
            item["signed_url"] = storage.sign_url(item["storage_key"], base_url=base_url)
        enriched.append(item)
    return enriched


def _ser_variant(v: ContentVariant, base_url: str) -> dict:
    return {
        "id": v.id,
        "master_id": v.master_id,
        "platform": v.platform,
        "target_language": v.target_language,
        "modality": v.modality,
        "ab_group": v.ab_group,
        "ab_hook_style": v.ab_hook_style,
        "ab_winner": v.ab_winner,
        "title": v.title,
        "body": v.body,
        "html_body": v.html_body,
        "hashtags": v.hashtags_json or [],
        "script_scenes": v.script_scenes_json or [],
        "theme": v.theme,
        "media_assets": _attach_fresh_signed_urls(v.media_assets_json or [], base_url),
        "quality_score": v.quality_score,
        "editorial_report": v.editorial_report_json or {},
        "compliance_report": v.compliance_report_json or {},
        "cost_usd": float(v.cost_usd or 0.0),
        "voice_config": v.voice_config_json or {},
        "rewrite_rounds": v.rewrite_rounds,
        "status": v.status,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }


def _ser_master(m: MasterContent) -> dict:
    return {
        "id": m.id,
        "cluster_id": m.cluster_id,
        "title": m.title,
        "thesis": m.thesis,
        "body_markdown": m.body_markdown,
        "evidence_pack": m.evidence_pack_json or [],
        "language": m.language,
        "status": m.status,
        "quality_score": m.quality_score,
        "editorial_report": m.editorial_report_json or {},
        "breaking_sprint": m.breaking_sprint,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("/themes")
async def list_themes():
    return [{"key": k, "name": v["name"], "accent": v["accent"], "bg": v["bg"]} for k, v in THEMES.items()]


@router.get("/viral-patterns")
async def list_viral_patterns(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ViralPattern)
        .where(ViralPattern.workspace_id == auth.workspace_id)
        .order_by(desc(ViralPattern.avg_engagement_rate))
    )
    return [
        {
            "id": p.id,
            "platform": p.platform,
            "niche": p.niche,
            "hook_type": p.hook_type,
            "title_formula": p.title_formula,
            "hook_template": p.hook_template,
            "visual_theme": p.visual_theme,
            "avg_engagement_rate": p.avg_engagement_rate,
            "usage_count": p.usage_count,
        }
        for p in res.scalars().all()
    ]


@router.get("/masters")
async def list_masters(
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    base_url = str(request.base_url).rstrip("/")
    res = await db.execute(
        select(MasterContent)
        .where(MasterContent.workspace_id == auth.workspace_id)
        .order_by(desc(MasterContent.created_at))
        .limit(30)
    )
    masters = list(res.scalars().all())
    out = []
    for m in masters:
        v_res = await db.execute(
            select(ContentVariant)
            .where(ContentVariant.master_id == m.id, ContentVariant.workspace_id == auth.workspace_id)
            .order_by(ContentVariant.platform, ContentVariant.ab_group)
        )
        variants = [_ser_variant(v, base_url) for v in v_res.scalars().all()]
        out.append({**_ser_master(m), "variants": variants})
    return out


@router.post("/produce")
async def produce_content(
    payload: ProduceContentRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    base_url = str(request.base_url).rstrip("/")
    try:
        res = await produce_master_and_variants(
            db,
            auth.workspace_id,
            cluster_id=payload.cluster_id,
            signal_id=payload.signal_id,
            platforms=payload.platforms,
            target_language=payload.target_language,
            modalities=payload.modalities,
            theme=payload.theme,
            ab_testing=payload.ab_testing,
            ab_variants_count=payload.ab_variants_count,
            breaking_sprint=payload.breaking_sprint,
            quality_threshold=payload.quality_threshold,
            video_dub_source_url=payload.video_dub_source_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "master": _ser_master(res["master"]),
        "variants": [_ser_variant(v, base_url) for v in res["variants"]],
        "dag_metrics": res["dag_metrics"],
    }


@router.post("/breaking-sprint/{cluster_id}")
async def run_breaking_sprint(
    cluster_id: str,
    request: Request,
    auto_publish: bool = True,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    base_url = str(request.base_url).rstrip("/")
    try:
        return await trigger_breaking_sprint(
            db, auth.workspace_id, cluster_id, auto_publish=auto_publish, base_url=base_url
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.patch("/variants/{variant_id}")
async def update_variant(
    variant_id: str,
    payload: VariantUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    v = await db.get(ContentVariant, variant_id)
    if not v or v.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")
    if payload.title is not None:
        v.title = payload.title
    if payload.body is not None:
        v.body = payload.body
    if payload.html_body is not None:
        v.html_body = payload.html_body
    if payload.hashtags is not None:
        v.hashtags_json = payload.hashtags
    if payload.theme is not None and payload.theme in THEMES:
        v.theme = payload.theme
    v.updated_at = utcnow()
    return _ser_variant(v, str(request.base_url).rstrip("/"))


@router.post("/variants/{variant_id}/rerender-theme")
async def rerender_theme(
    variant_id: str,
    payload: RerenderThemeRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    v = await db.get(ContentVariant, variant_id)
    if not v or v.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")
    if payload.theme not in THEMES:
        raise HTTPException(status_code=400, detail=f"Unsupported theme: {payload.theme}")
    updated = await rerender_variant_theme(db, v, payload.theme)
    return _ser_variant(updated, str(request.base_url).rstrip("/"))


@router.post("/variants/{variant_id}/partial-rewrite")
async def partial_rewrite(
    variant_id: str,
    payload: PartialRewriteRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    v = await db.get(ContentVariant, variant_id)
    if not v or v.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")
    updated = await partial_rewrite_variant(db, v, field=payload.field, instruction=payload.instruction)
    return _ser_variant(updated, str(request.base_url).rstrip("/"))


@router.post("/masters/{master_id}/ab-evaluate")
async def ab_evaluate(
    master_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await evaluate_ab_race(db, auth.workspace_id, master_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
