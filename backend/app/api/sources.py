"""Global & China Sources, Universal URL/YouTube feed, and Semantic EventCluster endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..models import EventCluster, Signal, Source
from ..schemas import SourceCreateRequest, SourceUpdateRequest, UniversalFeedRequest
from ..services.ingestion import build_evidence_pack, fetch_universal_url, poll_source

router = APIRouter(prefix="/api/sources", tags=["sources"])


def _ser_source(s: Source) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "region": s.region,
        "source_type": s.source_type,
        "url": s.url,
        "language": s.language,
        "niche": s.niche,
        "poll_interval_minutes": s.poll_interval_minutes,
        "weight": s.weight,
        "enabled": s.enabled,
        "last_polled_at": s.last_polled_at.isoformat() if s.last_polled_at else None,
    }


@router.get("")
async def list_sources(
    region: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Source).where(Source.workspace_id == auth.workspace_id)
    if region:
        stmt = stmt.where(Source.region == region)
    res = await db.execute(stmt.order_by(desc(Source.weight), Source.name))
    return [_ser_source(s) for s in res.scalars().all()]


@router.post("")
async def create_source(
    payload: SourceCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    src = Source(
        workspace_id=auth.workspace_id,
        name=payload.name,
        region=payload.region,
        source_type=payload.source_type,
        url=payload.url,
        language=payload.language,
        niche=payload.niche,
        poll_interval_minutes=payload.poll_interval_minutes,
        weight=payload.weight,
        enabled=payload.enabled,
        config_json=payload.config_json,
    )
    db.add(src)
    await db.flush()
    return _ser_source(src)


@router.patch("/{source_id}")
async def update_source(
    source_id: str,
    payload: SourceUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    src = await db.get(Source, source_id)
    if not src or src.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Source not found")
    for field in ("name", "weight", "poll_interval_minutes", "enabled"):
        val = getattr(payload, field)
        if val is not None:
            setattr(src, field, val)
    return _ser_source(src)


@router.delete("/{source_id}")
async def delete_source(
    source_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    src = await db.get(Source, source_id)
    if not src or src.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Source not found")
    await db.delete(src)
    return {"ok": True}


@router.post("/{source_id}/poll")
async def poll_one_source(
    source_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    src = await db.get(Source, source_id)
    if not src or src.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Source not found")
    return await poll_source(db, src)


@router.post("/poll-all")
async def poll_all_sources(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Source).where(Source.workspace_id == auth.workspace_id, Source.enabled.is_(True)).limit(12)
    )
    sources = list(res.scalars().all())
    results = []
    for s in sources:
        results.append(await poll_source(db, s))
    return {"polled": len(results), "results": results}


@router.post("/universal-feed")
async def universal_feed(
    payload: UniversalFeedRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    sig, clu, is_new = await fetch_universal_url(
        db,
        auth.workspace_id,
        url=payload.url,
        title=payload.title,
        content=payload.content,
        language=payload.language,
        region=payload.region,
        niche=payload.niche,
        media_type=payload.media_type,
        heat_score=payload.heat_score,
    )
    return {
        "is_new": is_new,
        "signal": {
            "id": sig.id,
            "title": sig.title,
            "url": sig.url,
            "media_type": sig.media_type,
            "cluster_id": clu.id,
            "metadata": sig.metadata_json,
        },
        "cluster": {
            "id": clu.id,
            "canonical_title": clu.canonical_title,
            "resonance_score": clu.resonance_score,
            "signal_count": clu.signal_count,
            "evidence_urls": clu.evidence_urls,
        },
    }


@router.get("/clusters")
async def list_clusters(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(EventCluster)
        .where(EventCluster.workspace_id == auth.workspace_id)
        .order_by(desc(EventCluster.resonance_score), desc(EventCluster.updated_at))
        .limit(40)
    )
    clusters = list(res.scalars().all())
    out = []
    for c in clusters:
        evidence = await build_evidence_pack(db, auth.workspace_id, c.id)
        out.append(
            {
                "id": c.id,
                "canonical_title": c.canonical_title,
                "summary": c.summary,
                "niche": c.niche,
                "primary_language": c.primary_language,
                "resonance_score": c.resonance_score,
                "signal_count": c.signal_count,
                "evidence_urls": c.evidence_urls,
                "evidence_pack": evidence,
                "breaking_eligible": c.resonance_score >= 90.0,
                "status": c.status,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
        )
    return out


@router.get("/signals")
async def list_signals(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Signal)
        .where(Signal.workspace_id == auth.workspace_id)
        .order_by(desc(Signal.created_at))
        .limit(50)
    )
    return [
        {
            "id": s.id,
            "cluster_id": s.cluster_id,
            "title": s.title,
            "url": s.url,
            "author": s.author,
            "region": s.region,
            "language": s.language,
            "media_type": s.media_type,
            "heat_score": s.heat_score,
            "metadata": s.metadata_json,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in res.scalars().all()
    ]
