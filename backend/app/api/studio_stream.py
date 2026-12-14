"""OmniMedia Studio v3.0 Media Studio API: SSE Production Stream, Infographics & Storyboard Timeline."""
from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..core.storage import get_storage
from ..database import get_db, get_session_factory
from ..models import ContentVariant, MasterContent, utcnow
from ..schemas import InfographicRenderRequest, SceneTimelineUpdateRequest
from ..services.card_renderer import THEMES
from ..services.content_factory import produce_master_and_variants
from ..services.infographic_renderer import (
    INFOGRAPHIC_LAYOUTS,
    VALID_LAYOUTS,
    render_infographic_card,
)
from ..services.timeline_engine import (
    BGM_STYLES,
    MOTION_MODES,
    VOICE_PRESETS,
    rerender_variant_timeline,
)

router = APIRouter(prefix="/api/v3/studio", tags=["v3-media-studio"])


def _sign_asset(asset: dict[str, Any], base_url: str) -> dict[str, Any]:
    storage = get_storage()
    item = dict(asset)
    if item.get("storage_key"):
        item["signed_url"] = storage.sign_url(item["storage_key"], base_url=base_url)
    if isinstance(item.get("scene_assets"), list):
        item["scene_assets"] = [_sign_asset(sa, base_url) for sa in item["scene_assets"]]
    return item


def _attach_fresh_signed_urls(assets: list[dict[str, Any]], base_url: str) -> list[dict[str, Any]]:
    return [_sign_asset(a, base_url) for a in (assets or [])]


def _ser_master(m: MasterContent) -> dict[str, Any]:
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


def _ser_variant(v: ContentVariant, base_url: str) -> dict[str, Any]:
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
        "voice_config": v.voice_config_json,
        "theme": v.theme,
        "media_assets": _attach_fresh_signed_urls(v.media_assets_json or [], base_url),
        "quality_score": v.quality_score,
        "editorial_report": v.editorial_report_json or {},
        "rewrite_rounds": v.rewrite_rounds,
        "status": v.status,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


@router.get("/voice-presets")
async def get_studio_presets():
    """Return available voice presets, BGM styles, camera motion modes, and infographic layouts."""
    return {
        "voices": VOICE_PRESETS,
        "bgm_styles": list(BGM_STYLES.values()),
        "motions": list(MOTION_MODES.values()),
        "infographic_layouts": INFOGRAPHIC_LAYOUTS,
    }


@router.get("/produce-stream")
async def produce_content_stream(
    request: Request,
    cluster_id: str | None = Query(default=None),
    platforms: str = Query(default="xiaohongshu,douyin"),
    modalities: str = Query(default="image_cards,short_video"),
    theme: str = Query(default="editorial_warm"),
    target_language: str = Query(default="zh"),
    ab_testing: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
):
    """Stream real-time DAG content production stages over Server-Sent Events (SSE)."""
    base_url = str(request.base_url).rstrip("/")
    platform_list = [p.strip() for p in platforms.split(",") if p.strip()] or ["xiaohongshu", "douyin"]
    modality_list = [m.strip() for m in modalities.split(",") if m.strip()] or ["image_cards", "short_video"]
    theme_key = theme if theme in THEMES else "editorial_warm"
    workspace_id = auth.workspace_id

    async def _event_generator() -> AsyncGenerator[str, None]:
        yield _format_sse(
            "stage",
            {
                "stage": "init",
                "progress": 10,
                "message": "初始化生产上下文与平台分发矩阵",
                "platforms": platform_list,
                "modalities": modality_list,
                "theme": theme_key,
            },
        )
        yield _format_sse(
            "stage",
            {
                "stage": "freeze_master",
                "progress": 25,
                "message": "聚合并冻结母本事实证据包",
                "cluster_id": cluster_id,
            },
        )
        yield _format_sse(
            "stage",
            {
                "stage": "dag_render",
                "progress": 55,
                "message": f"DAG 并发渲染 {len(platform_list)} 个平台图文与视频素材",
            },
        )

        factory = get_session_factory()
        try:
            async with factory() as db:
                result = await produce_master_and_variants(
                    db,
                    workspace_id,
                    cluster_id=cluster_id,
                    platforms=platform_list,
                    target_language=target_language,
                    modalities=modality_list,
                    theme=theme_key,
                    ab_testing=ab_testing,
                )
                yield _format_sse(
                    "stage",
                    {
                        "stage": "editorial_gate",
                        "progress": 80,
                        "message": "三角色审稿质检与媒体完整性校验通过",
                        "variants_count": len(result["variants"]),
                        "avg_quality_score": result["master"].quality_score,
                    },
                )
                await db.commit()

                complete_payload = {
                    "master": _ser_master(result["master"]),
                    "variants": [_ser_variant(v, base_url) for v in result["variants"]],
                    "dag_metrics": result["dag_metrics"],
                }
                yield _format_sse("complete", complete_payload)
        except Exception as exc:
            yield _format_sse("error", {"detail": str(exc)})

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/variants/{variant_id}/infographic")
async def create_variant_infographic(
    variant_id: str,
    payload: InfographicRenderRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Render a magazine-grade infographic card (with optional anti-dup perturbation) for a variant."""
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")
    if payload.layout not in VALID_LAYOUTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported infographic layout: {payload.layout}",
        )

    base_url = str(request.base_url).rstrip("/")
    asset = await render_infographic_card(
        workspace_id=variant.workspace_id,
        variant_id=variant.id,
        layout=payload.layout,
        title=payload.title or variant.title,
        body=variant.body or "",
        subtitle=payload.subtitle,
        items=payload.items,
        theme=payload.theme or variant.theme,
        watermark_text=payload.watermark_text,
        anti_dup=payload.anti_dup,
    )
    signed_asset = _sign_asset(asset, base_url)

    updated_assets = [*(variant.media_assets_json or []), signed_asset]
    variant.media_assets_json = updated_assets
    variant.updated_at = utcnow()
    await db.flush()

    return {
        "ok": True,
        "variant_id": variant.id,
        "layout": payload.layout,
        "asset": signed_asset,
    }


@router.put("/variants/{variant_id}/scenes")
async def update_variant_scenes_timeline(
    variant_id: str,
    payload: SceneTimelineUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    """Persist storyboard scene edits & voice/BGM settings and re-render vertical 1080x1920 MP4."""
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="ContentVariant not found")

    base_url = str(request.base_url).rstrip("/")
    try:
        res = await rerender_variant_timeline(
            db,
            variant,
            scenes=payload.scenes,
            voice_config=payload.voice_config,
            theme=payload.theme,
            rerender_video=payload.rerender_video,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    video_asset = _sign_asset(res["video_asset"], base_url) if res["video_asset"] else None
    return {
        "ok": True,
        "variant_id": variant.id,
        "scenes": res["scenes"],
        "voice_config": res["voice_config"],
        "video_asset": video_asset,
    }
