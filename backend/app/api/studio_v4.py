"""OmniMedia Studio v4.0 — Creative Template Marketplace, One-Click Campaign Studio, Viral Hook Lab & Vibrant Visuals API."""
from __future__ import annotations

import importlib
import inspect
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..core.storage import get_storage
from ..database import get_db
from ..models import ContentVariant, utcnow
from ..schemas import (
    ApplyHookRequest,
    CampaignLaunchRequest,
    CreativeTemplateCreateRequest,
    VibrantVisualRenderRequest,
    ViralHookGenerateRequest,
    ViralScoreRequest,
)
from ..services.collab_audit import log_audit_event
from ..services.infographic_renderer import render_infographic_card
from ..services.template_campaign import (
    create_template,
    delete_template,
    launch_one_click_campaign,
    list_campaigns,
    list_templates,
    resolve_safe_render_theme,
    serialize_campaign_run,
    serialize_template,
)
from ..services.viral_lab import (
    analyze_viral_potential,
    apply_hook_to_variant,
    generate_viral_hooks,
    list_viral_history,
)

router = APIRouter(prefix="/api/v4", tags=["v4-creative-studio"])


def _sign_asset(asset: dict[str, Any], base_url: str) -> dict[str, Any]:
    item = dict(asset)
    if base_url and item.get("storage_key"):
        item["signed_url"] = get_storage().sign_url(item["storage_key"], base_url=base_url)
    return item


# --- Creative Template Marketplace ---


@router.get("/templates")
async def api_list_templates(
    category: str | None = None,
    platform: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    templates = await list_templates(db, auth.workspace_id, category=category, platform=platform)
    return [serialize_template(t) for t in templates]


@router.post("/templates")
async def api_create_template(
    payload: CreativeTemplateCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        tpl = await create_template(db, auth.workspace_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await log_audit_event(
        db,
        auth.workspace_id,
        actor_user_id=auth.user_id,
        actor_name=auth.username,
        action="template.created",
        resource_type="creative_template",
        resource_id=tpl.id,
        diff_json={"name": tpl.name, "category": tpl.category, "platform": tpl.platform, "theme": tpl.theme},
    )
    return serialize_template(tpl)


@router.delete("/templates/{template_id}")
async def api_delete_template(
    template_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    deleted = await delete_template(db, auth.workspace_id, template_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="CreativeTemplate not found")

    await log_audit_event(
        db,
        auth.workspace_id,
        actor_user_id=auth.user_id,
        actor_name=auth.username,
        action="template.deleted",
        resource_type="creative_template",
        resource_id=template_id,
        diff_json={"deleted": True},
    )
    return {"ok": True, "deleted_id": template_id}


# --- One-Click Campaign Studio ---


@router.get("/campaigns")
async def api_list_campaigns(
    limit: int = Query(default=30, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    runs = await list_campaigns(db, auth.workspace_id, limit=limit)
    return [serialize_campaign_run(r) for r in runs]


@router.post("/campaigns/launch")
async def api_launch_campaign(
    payload: CampaignLaunchRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    base_url = str(request.base_url).rstrip("/")
    try:
        return await launch_one_click_campaign(
            db,
            auth.workspace_id,
            payload,
            actor_user_id=auth.user_id,
            actor_name=auth.username,
            base_url=base_url,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- 6-Axis Viral Hook Lab ---


@router.post("/viral-lab/score")
async def api_viral_score(
    payload: ViralScoreRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await analyze_viral_potential(
        db,
        auth.workspace_id,
        title=payload.title,
        body=payload.body,
        platform=payload.platform,
        hashtags=payload.hashtags,
        variant_id=payload.variant_id,
        save_record=payload.save_record,
    )


@router.post("/viral-lab/generate-hooks")
async def api_generate_viral_hooks(
    payload: ViralHookGenerateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await generate_viral_hooks(
        db,
        auth.workspace_id,
        topic=payload.topic,
        platform=payload.platform,
        current_title=payload.current_title,
        target_language=payload.target_language,
        count=payload.count,
        variant_id=payload.variant_id,
    )


@router.post("/viral-lab/variants/{variant_id}/apply-hook")
async def api_apply_hook_to_variant(
    variant_id: str,
    payload: ApplyHookRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await apply_hook_to_variant(
            db,
            auth.workspace_id,
            variant_id,
            title=payload.title,
            hook_opening=payload.hook_opening,
            actor_user_id=auth.user_id,
            actor_name=auth.username,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/viral-lab/history")
async def api_viral_history(
    limit: int = Query(default=25, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await list_viral_history(db, auth.workspace_id, limit=limit)


# --- Vibrant v4 Visual Renderer (Dynamic Hook into Track 1 vibrant_card_themes with Infographic Fallback) ---


@router.post("/visuals/variants/{variant_id}/render-v4")
async def api_render_v4_visual(
    variant_id: str,
    payload: VibrantVisualRenderRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")

    base_url = str(request.base_url).rstrip("/")
    effective_title = (payload.title or variant.title or "").strip()

    # Dynamically import Track 1's render_v4_vibrant_visual if merged; otherwise fall back cleanly
    vibrant_fn = None
    try:
        v4_mod = importlib.import_module("backend.app.services.vibrant_card_themes")
        vibrant_fn = getattr(v4_mod, "render_v4_vibrant_visual", None)
    except ModuleNotFoundError:
        vibrant_fn = None

    if callable(vibrant_fn):
        candidate_kwargs: dict[str, Any] = {
            "workspace_id": variant.workspace_id,
            "variant_id": variant.id,
            "layout": payload.layout,
            "theme": payload.theme,
            "title": effective_title,
            "body": variant.body or "",
            "subtitle": payload.subtitle,
            "quote": payload.quote,
            "dimensions": dict(payload.dimensions or {}),
            "overall_score": payload.overall_score,
            "watermark_text": payload.watermark_text,
            "anti_dup": payload.anti_dup,
        }
        sig = inspect.signature(vibrant_fn)
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        call_kwargs = (
            candidate_kwargs
            if has_var_kw
            else {k: v for k, v in candidate_kwargs.items() if k in sig.parameters}
        )
        asset = await vibrant_fn(**call_kwargs)
    else:
        # Clean fallback to v3 magazine infographic renderer with safe theme mapping
        fallback_layout = "hero_overlay" if payload.layout == "quote_poster" else "comparison_chart"
        fallback_items: list[dict[str, Any]] = []
        if payload.layout == "quote_poster":
            fallback_items = [
                {
                    "quote": payload.quote or effective_title,
                    "label": payload.subtitle or f"Theme · {payload.theme}",
                }
            ]
        elif payload.dimensions:
            fallback_items = [
                {"label": str(k), "value": float(v), "unit": "分"}
                for k, v in list(payload.dimensions.items())[:6]
            ]

        asset = await render_infographic_card(
            workspace_id=variant.workspace_id,
            variant_id=variant.id,
            layout=fallback_layout,
            title=effective_title,
            body=variant.body or "",
            subtitle=payload.subtitle or f"Prism Atelier · {payload.layout}",
            items=fallback_items or None,
            theme=resolve_safe_render_theme(payload.theme),
            watermark_text=payload.watermark_text or f"OmniMedia v4.0 · {payload.theme}",
            anti_dup=payload.anti_dup,
        )
        asset["requested_layout"] = payload.layout
        asset["requested_theme"] = payload.theme

    signed_asset = _sign_asset(asset, base_url)
    variant.media_assets_json = [*(variant.media_assets_json or []), signed_asset]
    variant.updated_at = utcnow()
    await db.flush()

    return {
        "ok": True,
        "variant_id": variant.id,
        "layout": payload.layout,
        "theme": payload.theme,
        "asset": signed_asset,
    }
