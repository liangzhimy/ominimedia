"""OmniMedia Studio v3.0 Brand RAG, Competitor Radar, Compliance Guard & Account Fingerprint Health APIs."""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, get_current_auth
from ..database import get_db
from ..models import CompetitorAccount, CompetitorPost
from ..schemas import (
    BrandDocCreateRequest,
    BrandDocUpdateRequest,
    BrandSearchRequest,
    CompetitorCreateRequest,
    CompetitorScanRequest,
    ComplianceRuleCreateRequest,
    ComplianceScanRequest,
)
from ..services.brand_rag import (
    create_brand_doc,
    delete_brand_doc,
    list_brand_docs,
    retrieve_brand_context,
    serialize_brand_doc,
    update_brand_doc,
)
from ..services.competitor_radar import (
    convert_post_to_cluster,
    create_competitor,
    deconstruct_competitor_post,
    delete_competitor,
    list_competitors,
    promote_post_to_viral_pattern,
    scan_competitor,
    serialize_competitor,
)
from ..services.compliance_guard import (
    audit_account_fingerprint_health,
    create_compliance_rule,
    delete_compliance_rule,
    list_compliance_rules,
    scan_text_compliance,
    serialize_compliance_rule,
)

router = APIRouter(prefix="/api/v3", tags=["v3-brand-intel"])


# --- Brand Knowledge Base & Semantic RAG ---


@router.get("/brand/docs")
async def api_list_brand_docs(
    doc_type: str | None = None,
    include_chunks: bool = False,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    docs = await list_brand_docs(db, auth.workspace_id, doc_type=doc_type)
    return [serialize_brand_doc(d, include_chunks=include_chunks) for d in docs]


@router.post("/brand/docs")
async def api_create_brand_doc(
    payload: BrandDocCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    doc = await create_brand_doc(
        db,
        auth.workspace_id,
        title=payload.title,
        doc_type=payload.doc_type,
        content=payload.content,
        brand_palette=payload.brand_palette,
        watermark_text=payload.watermark_text,
        enabled=payload.enabled,
    )
    return serialize_brand_doc(doc, include_chunks=True)


@router.patch("/brand/docs/{doc_id}")
async def api_update_brand_doc(
    doc_id: str,
    payload: BrandDocUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    doc = await update_brand_doc(
        db,
        auth.workspace_id,
        doc_id,
        title=payload.title,
        doc_type=payload.doc_type,
        content=payload.content,
        brand_palette=payload.brand_palette,
        watermark_text=payload.watermark_text,
        enabled=payload.enabled,
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Brand knowledge document not found")
    return serialize_brand_doc(doc, include_chunks=True)


@router.delete("/brand/docs/{doc_id}")
async def api_delete_brand_doc(
    doc_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    deleted = await delete_brand_doc(db, auth.workspace_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Brand knowledge document not found")
    return {"ok": True}


@router.post("/brand/search")
async def api_search_brand_docs(
    payload: BrandSearchRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await retrieve_brand_context(
        db,
        auth.workspace_id,
        payload.query,
        top_k=payload.top_k,
        doc_type=payload.doc_type,
    )


# --- Competitor Radar & Viral Deconstruction ---


@router.get("/competitors")
async def api_list_competitors(
    platform: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await list_competitors(db, auth.workspace_id, platform=platform)


@router.post("/competitors")
async def api_create_competitor(
    payload: CompetitorCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    comp = await create_competitor(
        db,
        auth.workspace_id,
        platform=payload.platform,
        handle=payload.handle,
        display_name=payload.display_name,
        niche=payload.niche,
        avg_engagement_rate=payload.avg_engagement_rate,
        enabled=payload.enabled,
    )
    return serialize_competitor(comp, [])


@router.delete("/competitors/{competitor_id}")
async def api_delete_competitor(
    competitor_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    deleted = await delete_competitor(db, auth.workspace_id, competitor_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Competitor account not found")
    return {"ok": True}


@router.post("/competitors/{competitor_id}/scan")
async def api_scan_competitor(
    competitor_id: str,
    payload: CompetitorScanRequest = Body(default_factory=CompetitorScanRequest),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    comp = await db.get(CompetitorAccount, competitor_id)
    if not comp or comp.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Competitor account not found")
    return await scan_competitor(db, auth.workspace_id, comp, posts_input=payload.posts or None)


@router.post("/competitors/posts/{post_id}/deconstruct")
async def api_deconstruct_competitor_post(
    post_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(CompetitorPost, post_id)
    if not post or post.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Competitor post not found")
    deconstruction = await deconstruct_competitor_post(db, auth.workspace_id, post)
    return {"post_id": post.id, "deconstruction": deconstruction}


@router.post("/competitors/posts/{post_id}/promote-pattern")
async def api_promote_post_to_pattern(
    post_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(CompetitorPost, post_id)
    if not post or post.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Competitor post not found")
    return await promote_post_to_viral_pattern(db, auth.workspace_id, post)


@router.post("/competitors/posts/{post_id}/to-cluster")
async def api_convert_post_to_cluster(
    post_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(CompetitorPost, post_id)
    if not post or post.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Competitor post not found")
    return await convert_post_to_cluster(db, auth.workspace_id, post)


# --- Compliance Guard & Account Fingerprint Health ---


@router.get("/compliance/rules")
async def api_list_compliance_rules(
    platform: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    rules = await list_compliance_rules(db, auth.workspace_id, platform=platform)
    return [serialize_compliance_rule(r) for r in rules]


@router.post("/compliance/rules")
async def api_create_compliance_rule(
    payload: ComplianceRuleCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    if not payload.pattern.strip():
        raise HTTPException(status_code=400, detail="Compliance rule pattern cannot be empty")
    rule = await create_compliance_rule(
        db,
        auth.workspace_id,
        platform=payload.platform,
        category=payload.category,
        pattern=payload.pattern,
        severity=payload.severity,
        replacement_hint=payload.replacement_hint,
        enabled=payload.enabled,
    )
    return serialize_compliance_rule(rule)


@router.delete("/compliance/rules/{rule_id}")
async def api_delete_compliance_rule(
    rule_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    deleted = await delete_compliance_rule(db, auth.workspace_id, rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Compliance rule not found")
    return {"ok": True}


@router.post("/compliance/scan")
async def api_scan_compliance(
    payload: ComplianceScanRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await scan_text_compliance(
        db,
        auth.workspace_id,
        payload.text,
        platform=payload.platform,
        auto_fix=payload.auto_fix,
    )


@router.get("/compliance/account-health")
async def api_account_fingerprint_health(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await audit_account_fingerprint_health(db, auth.workspace_id)
