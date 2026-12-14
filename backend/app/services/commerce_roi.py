"""OmniMedia Studio v3.0 Growth Commerce, Short-Link Attribution & ROI Ledger Service."""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import (
    Account,
    ContentVariant,
    ConversionLink,
    CostLedger,
    MasterContent,
    MetricSnapshot,
    PublishJob,
    new_id,
    utcnow,
)

SHORT_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{3,48}$")

# Realistic default unit pricing when explicit cost_usd is omitted
LLM_INPUT_COST_PER_TOKEN = 0.0000015
LLM_OUTPUT_COST_PER_TOKEN = 0.000006
FIXED_CATEGORY_COSTS_USD: dict[str, float] = {
    "image": 0.015,
    "video": 0.04,
    "tts": 0.005,
}


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def estimate_cost_usd(
    category: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> float:
    """Estimate realistic unit production cost in USD by category and token counts."""
    cat = (category or "llm").strip().lower()
    if cat == "llm":
        in_tok = max(0, int(input_tokens or 0))
        out_tok = max(0, int(output_tokens or 0))
        return round(in_tok * LLM_INPUT_COST_PER_TOKEN + out_tok * LLM_OUTPUT_COST_PER_TOKEN, 6)
    if cat in FIXED_CATEGORY_COSTS_USD:
        return FIXED_CATEGORY_COSTS_USD[cat]
    return 0.002


def build_tracked_url(target_url: str, utm_campaign: str = "") -> str:
    """Append utm_source=omnimedia and optional utm_campaign while preserving existing query params."""
    parsed = urlsplit(target_url.strip())
    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    pairs = [(k, v) for k, v in pairs if k != "utm_source"]
    pairs.append(("utm_source", "omnimedia"))

    campaign = (utm_campaign or "").strip()
    if campaign:
        pairs = [(k, v) for k, v in pairs if k != "utm_campaign"]
        pairs.append(("utm_campaign", campaign))

    new_query = urlencode(pairs)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


def serialize_conversion_link(link: ConversionLink) -> dict[str, Any]:
    return {
        "id": link.id,
        "workspace_id": link.workspace_id,
        "short_code": link.short_code,
        "short_path": f"/r/{link.short_code}",
        "target_url": link.target_url,
        "tracked_url": build_tracked_url(link.target_url, link.utm_campaign),
        "publish_job_id": link.publish_job_id,
        "account_id": link.account_id,
        "utm_campaign": link.utm_campaign,
        "clicks": int(link.clicks or 0),
        "leads_count": int(link.leads_count or 0),
        "revenue_usd": round(float(link.revenue_usd or 0.0), 4),
        "leads": list(link.leads_json or []),
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


def serialize_cost_entry(entry: CostLedger) -> dict[str, Any]:
    return {
        "id": entry.id,
        "workspace_id": entry.workspace_id,
        "master_id": entry.master_id,
        "variant_id": entry.variant_id,
        "category": entry.category,
        "provider": entry.provider,
        "model": entry.model,
        "input_tokens": int(entry.input_tokens or 0),
        "output_tokens": int(entry.output_tokens or 0),
        "cost_usd": round(float(entry.cost_usd or 0.0), 6),
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


async def _generate_unique_short_code(db: AsyncSession, length_bytes: int = 6) -> str:
    for _ in range(12):
        candidate = secrets.token_urlsafe(length_bytes).replace("-", "").replace("_", "")[:8]
        if len(candidate) < 6:
            candidate = secrets.token_hex(4)
        exists = (
            await db.execute(select(ConversionLink.id).where(ConversionLink.short_code == candidate))
        ).scalar_one_or_none()
        if exists is None:
            return candidate
    return f"om{secrets.token_hex(5)}"


async def create_conversion_link(
    db: AsyncSession,
    workspace_id: str,
    *,
    target_url: str,
    publish_job_id: str | None = None,
    account_id: str | None = None,
    utm_campaign: str = "",
    short_code: str | None = None,
) -> ConversionLink:
    """Create a workspace-scoped conversion short link with unique URL-safe short_code."""
    clean_url = (target_url or "").strip()
    parsed = urlsplit(clean_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("target_url must be a valid http(s) URL")

    if publish_job_id:
        job = await db.get(PublishJob, publish_job_id)
        if not job or job.workspace_id != workspace_id:
            raise LookupError("PublishJob not found")
        if not account_id:
            account_id = job.account_id

    if account_id:
        acc = await db.get(Account, account_id)
        if not acc or acc.workspace_id != workspace_id:
            raise LookupError("Account not found")

    if short_code is not None and short_code.strip():
        code = short_code.strip()
        if not SHORT_CODE_RE.match(code):
            raise ValueError("short_code must be 3-48 URL-safe characters [A-Za-z0-9_-]")
        existing = (
            await db.execute(select(ConversionLink.id).where(ConversionLink.short_code == code))
        ).scalar_one_or_none()
        if existing is not None:
            raise FileExistsError(f"short_code '{code}' is already in use")
    else:
        code = await _generate_unique_short_code(db)

    link = ConversionLink(
        workspace_id=workspace_id,
        short_code=code,
        target_url=clean_url,
        publish_job_id=publish_job_id,
        account_id=account_id,
        utm_campaign=(utm_campaign or "").strip(),
        clicks=0,
        leads_count=0,
        revenue_usd=0.0,
        leads_json=[],
    )
    db.add(link)
    await db.flush()
    return link


async def list_conversion_links(
    db: AsyncSession,
    workspace_id: str,
    *,
    limit: int = 100,
) -> list[ConversionLink]:
    res = await db.execute(
        select(ConversionLink)
        .where(ConversionLink.workspace_id == workspace_id)
        .order_by(desc(ConversionLink.created_at))
        .limit(max(1, min(limit, 200)))
    )
    return list(res.scalars().all())


async def resolve_and_track_click(
    db: AsyncSession,
    short_code: str,
) -> tuple[str | None, ConversionLink | None]:
    """Resolve short_code, atomically increment clicks via SQL UPDATE, and return (final_url, link)."""
    code = (short_code or "").strip()
    if not code:
        return None, None

    res = await db.execute(select(ConversionLink).where(ConversionLink.short_code == code))
    link = res.scalar_one_or_none()
    if link is None:
        return None, None

    await db.execute(
        update(ConversionLink)
        .where(ConversionLink.id == link.id)
        .values(clicks=ConversionLink.clicks + 1)
    )
    await db.flush()
    await db.refresh(link)

    final_url = build_tracked_url(link.target_url, link.utm_campaign)
    return final_url, link


async def record_lead_on_link(
    db: AsyncSession,
    workspace_id: str,
    link_id: str,
    *,
    name: str,
    contact: str = "",
    source_note: str = "",
    revenue_usd: float = 0.0,
) -> ConversionLink:
    """Append a lead entry with UTC timestamp onto link.leads_json and update counters."""
    link = await db.get(ConversionLink, link_id)
    if not link or link.workspace_id != workspace_id:
        raise LookupError("ConversionLink not found")

    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Lead name must not be empty")

    rev = round(max(0.0, float(revenue_usd or 0.0)), 4)
    lead_record = {
        "id": new_id("lead"),
        "name": clean_name,
        "contact": (contact or "").strip(),
        "source_note": (source_note or "").strip(),
        "revenue_usd": rev,
        "recorded_at": utcnow().isoformat(),
    }

    # Assign a brand-new list instance so SQLAlchemy JSON change tracking always persists the mutation
    updated_leads = list(link.leads_json or [])
    updated_leads.append(lead_record)
    link.leads_json = updated_leads
    link.leads_count = int(link.leads_count or 0) + 1
    link.revenue_usd = round(float(link.revenue_usd or 0.0) + rev, 4)

    await db.flush()
    return link


async def record_cost_entry(
    db: AsyncSession,
    workspace_id: str,
    *,
    master_id: str | None = None,
    variant_id: str | None = None,
    category: str = "llm",
    provider: str = "",
    model: str = "",
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float | None = None,
) -> CostLedger:
    """Insert a CostLedger row and atomically accumulate cost onto ContentVariant when provided."""
    variant: ContentVariant | None = None
    if variant_id:
        variant = await db.get(ContentVariant, variant_id)
        if not variant or variant.workspace_id != workspace_id:
            raise LookupError("ContentVariant not found")
        if not master_id:
            master_id = variant.master_id

    if master_id:
        master = await db.get(MasterContent, master_id)
        if not master or master.workspace_id != workspace_id:
            raise LookupError("MasterContent not found")

    clean_category = (category or "llm").strip().lower()
    in_tokens = max(0, int(input_tokens or 0))
    out_tokens = max(0, int(output_tokens or 0))

    if cost_usd is None:
        resolved_cost = estimate_cost_usd(clean_category, in_tokens, out_tokens)
    else:
        resolved_cost = round(max(0.0, float(cost_usd)), 6)

    entry = CostLedger(
        workspace_id=workspace_id,
        master_id=master_id,
        variant_id=variant_id,
        category=clean_category,
        provider=(provider or "").strip(),
        model=(model or "").strip(),
        input_tokens=in_tokens,
        output_tokens=out_tokens,
        cost_usd=resolved_cost,
    )
    db.add(entry)

    if variant is not None:
        await db.execute(
            update(ContentVariant)
            .where(ContentVariant.id == variant.id, ContentVariant.workspace_id == workspace_id)
            .values(cost_usd=func.coalesce(ContentVariant.cost_usd, 0.0) + resolved_cost)
        )
        await db.flush()
        await db.refresh(variant)
    else:
        await db.flush()

    return entry


async def list_cost_entries(
    db: AsyncSession,
    workspace_id: str,
    *,
    category: str | None = None,
    variant_id: str | None = None,
    master_id: str | None = None,
    limit: int = 100,
) -> list[CostLedger]:
    stmt = select(CostLedger).where(CostLedger.workspace_id == workspace_id)
    if category:
        stmt = stmt.where(CostLedger.category == category.strip().lower())
    if variant_id:
        stmt = stmt.where(CostLedger.variant_id == variant_id)
    if master_id:
        stmt = stmt.where(CostLedger.master_id == master_id)
    stmt = stmt.order_by(desc(CostLedger.created_at)).limit(max(1, min(limit, 300)))
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def compute_roi_summary(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    """Aggregate CostLedger, ConversionLink, and MetricSnapshot into workspace ROI metrics + 7-day trend."""
    cost_rows = list(
        (
            await db.execute(
                select(CostLedger).where(CostLedger.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    link_rows = list(
        (
            await db.execute(
                select(ConversionLink).where(ConversionLink.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    metric_rows = list(
        (
            await db.execute(
                select(MetricSnapshot).where(MetricSnapshot.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )

    # Resolve platform lookups for variants, jobs, and accounts in workspace
    variant_ids = {c.variant_id for c in cost_rows if c.variant_id}
    variant_platform: dict[str, str] = {}
    if variant_ids:
        v_res = await db.execute(
            select(ContentVariant.id, ContentVariant.platform).where(
                ContentVariant.workspace_id == workspace_id,
                ContentVariant.id.in_(variant_ids),
            )
        )
        variant_platform = {vid: plat for vid, plat in v_res.all()}

    job_ids = {l.publish_job_id for l in link_rows if l.publish_job_id}
    job_platform: dict[str, str] = {}
    if job_ids:
        j_res = await db.execute(
            select(PublishJob.id, PublishJob.platform).where(
                PublishJob.workspace_id == workspace_id,
                PublishJob.id.in_(job_ids),
            )
        )
        job_platform = {jid: plat for jid, plat in j_res.all()}

    account_ids = {l.account_id for l in link_rows if l.account_id}
    account_platform: dict[str, str] = {}
    if account_ids:
        a_res = await db.execute(
            select(Account.id, Account.platform).where(
                Account.workspace_id == workspace_id,
                Account.id.in_(account_ids),
            )
        )
        account_platform = {aid: plat for aid, plat in a_res.all()}

    # 7-day trend buckets ending today (UTC)
    today = utcnow().date()
    trend_dates = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    trend_map: dict[str, dict[str, Any]] = {
        day_str: {
            "date": day_str,
            "views": 0,
            "clicks": 0,
            "cost_usd": 0.0,
            "revenue_usd": 0.0,
        }
        for day_str in trend_dates
    }

    by_category: dict[str, dict[str, Any]] = {}
    by_platform: dict[str, dict[str, Any]] = {}

    def _plat_bucket(platform: str) -> dict[str, Any]:
        return by_platform.setdefault(
            platform,
            {
                "views": 0,
                "clicks": 0,
                "leads": 0,
                "cost_usd": 0.0,
                "revenue_usd": 0.0,
                "roi_pct": 0.0,
            },
        )

    total_cost_usd = 0.0
    for c in cost_rows:
        cost_val = float(c.cost_usd or 0.0)
        total_cost_usd += cost_val

        cat_key = c.category or "other"
        cat_bucket = by_category.setdefault(
            cat_key,
            {"cost_usd": 0.0, "entries": 0, "input_tokens": 0, "output_tokens": 0},
        )
        cat_bucket["cost_usd"] += cost_val
        cat_bucket["entries"] += 1
        cat_bucket["input_tokens"] += int(c.input_tokens or 0)
        cat_bucket["output_tokens"] += int(c.output_tokens or 0)

        plat = variant_platform.get(c.variant_id or "", "shared")
        _plat_bucket(plat)["cost_usd"] += cost_val

        day_key = _ensure_utc(c.created_at).date().isoformat()
        if day_key in trend_map:
            trend_map[day_key]["cost_usd"] += cost_val

    total_views = 0
    for m in metric_rows:
        views_val = int(m.views or 0)
        total_views += views_val
        plat = m.platform or "unknown"
        _plat_bucket(plat)["views"] += views_val

        day_key = _ensure_utc(m.captured_at).date().isoformat()
        if day_key in trend_map:
            trend_map[day_key]["views"] += views_val

    total_clicks = 0
    total_leads = 0
    total_revenue_usd = 0.0
    for link in link_rows:
        clicks_val = int(link.clicks or 0)
        leads_val = int(link.leads_count or 0)
        rev_val = float(link.revenue_usd or 0.0)

        total_clicks += clicks_val
        total_leads += leads_val
        total_revenue_usd += rev_val

        plat = (
            job_platform.get(link.publish_job_id or "")
            or account_platform.get(link.account_id or "")
            or "direct"
        )
        pb = _plat_bucket(plat)
        pb["clicks"] += clicks_val
        pb["leads"] += leads_val
        pb["revenue_usd"] += rev_val

        link_day = _ensure_utc(link.created_at).date().isoformat()
        if link_day in trend_map:
            trend_map[link_day]["clicks"] += clicks_val

        # Attribute revenue by lead recorded_at date when available, falling back to link created_at
        attributed_rev = 0.0
        for lead in (link.leads_json or []):
            lead_rev = float(lead.get("revenue_usd") or 0.0)
            attributed_rev += lead_rev
            rec_at = lead.get("recorded_at")
            lead_day = link_day
            if isinstance(rec_at, str) and len(rec_at) >= 10:
                lead_day = rec_at[:10]
            if lead_day in trend_map:
                trend_map[lead_day]["revenue_usd"] += lead_rev

        unattributed_rev = max(0.0, rev_val - attributed_rev)
        if unattributed_rev > 0 and link_day in trend_map:
            trend_map[link_day]["revenue_usd"] += unattributed_rev

    # Round summary totals and derived efficiency KPIs
    total_cost_usd = round(total_cost_usd, 6)
    total_revenue_usd = round(total_revenue_usd, 4)

    if total_cost_usd > 0:
        net_roi_pct = round(((total_revenue_usd - total_cost_usd) / total_cost_usd) * 100.0, 2)
    else:
        net_roi_pct = 0.0

    cpl_usd = round(total_cost_usd / total_leads, 4) if total_leads > 0 else 0.0
    cpm_usd = round((total_cost_usd / total_views) * 1000.0, 4) if total_views > 0 else 0.0

    for cat_bucket in by_category.values():
        cat_bucket["cost_usd"] = round(cat_bucket["cost_usd"], 6)

    for pb in by_platform.values():
        pb["cost_usd"] = round(pb["cost_usd"], 6)
        pb["revenue_usd"] = round(pb["revenue_usd"], 4)
        if pb["cost_usd"] > 0:
            pb["roi_pct"] = round(((pb["revenue_usd"] - pb["cost_usd"]) / pb["cost_usd"]) * 100.0, 2)
        else:
            pb["roi_pct"] = 0.0

    trend = []
    for day_str in trend_dates:
        row = trend_map[day_str]
        trend.append(
            {
                "date": row["date"],
                "views": int(row["views"]),
                "clicks": int(row["clicks"]),
                "cost_usd": round(float(row["cost_usd"]), 6),
                "revenue_usd": round(float(row["revenue_usd"]), 4),
            }
        )

    return {
        "total_cost_usd": total_cost_usd,
        "total_revenue_usd": total_revenue_usd,
        "total_views": total_views,
        "total_clicks": total_clicks,
        "total_leads": total_leads,
        "net_roi_pct": net_roi_pct,
        "cpl_usd": cpl_usd,
        "cpm_usd": cpm_usd,
        "by_category": by_category,
        "by_platform": by_platform,
        "trend": trend,
    }
