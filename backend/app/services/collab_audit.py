"""OmniMedia Studio v3.0 Audit Logging, Structured Revision Diff, Read-Only Shares & 14-Day Calendar Service."""
from __future__ import annotations

import difflib
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import (
    Account,
    AuditLog,
    ContentVariant,
    MasterContent,
    PublishJob,
    utcnow,
)

CONFLICT_WINDOW = timedelta(minutes=30)

# Platform-specific prime-time publishing windows
GOLDEN_SLOTS: dict[str, list[dict[str, str]]] = {
    "xiaohongshu": [
        {"time": "08:00", "tz": "Asia/Shanghai", "label": "早高峰通勤"},
        {"time": "12:30", "tz": "Asia/Shanghai", "label": "午休高峰"},
        {"time": "20:30", "tz": "Asia/Shanghai", "label": "晚间黄金档"},
    ],
    "douyin": [
        {"time": "12:00", "tz": "Asia/Shanghai", "label": "午间流量池"},
        {"time": "18:30", "tz": "Asia/Shanghai", "label": "下班高峰"},
        {"time": "21:30", "tz": "Asia/Shanghai", "label": "晚间高互动档"},
    ],
    "wechat_mp": [
        {"time": "08:30", "tz": "Asia/Shanghai", "label": "早报阅读"},
        {"time": "12:00", "tz": "Asia/Shanghai", "label": "午间推送"},
        {"time": "20:00", "tz": "Asia/Shanghai", "label": "晚间深度阅读"},
    ],
    "bilibili": [
        {"time": "17:30", "tz": "Asia/Shanghai", "label": "放学/下班首波"},
        {"time": "20:00", "tz": "Asia/Shanghai", "label": "晚间黄金档"},
    ],
    "x_twitter": [
        {"time": "14:00", "tz": "UTC", "label": "US East Morning / EU Peak"},
        {"time": "21:00", "tz": "UTC", "label": "US West Afternoon / Global Peak"},
    ],
    "youtube": [
        {"time": "15:00", "tz": "UTC", "label": "Global Pre-Evening"},
        {"time": "20:00", "tz": "UTC", "label": "US Prime Time"},
    ],
}


class ScheduleConflictError(Exception):
    """Raised when rescheduling a PublishJob collides within 30 minutes on the same Account."""

    def __init__(
        self,
        conflict_job_ids: list[str],
        account_id: str = "",
        requested_at: datetime | None = None,
    ):
        self.conflict_job_ids = list(conflict_job_ids)
        self.account_id = account_id
        self.requested_at = requested_at
        super().__init__(
            f"Schedule conflict with {len(self.conflict_job_ids)} job(s) on account {account_id or 'unknown'} within 30 minutes"
        )


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def serialize_audit_log(entry: AuditLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "workspace_id": entry.workspace_id,
        "actor_user_id": entry.actor_user_id,
        "actor_name": entry.actor_name,
        "action": entry.action,
        "resource_type": entry.resource_type,
        "resource_id": entry.resource_id,
        "diff": entry.diff_json or {},
        "share_token": entry.share_token,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


async def log_audit_event(
    db: AsyncSession,
    workspace_id: str,
    *,
    actor_user_id: str | None = None,
    actor_name: str = "system",
    action: str,
    resource_type: str,
    resource_id: str = "",
    diff_json: dict[str, Any] | None = None,
    share_token: str | None = None,
) -> AuditLog:
    """Persist a structured multi-tenant AuditLog entry."""
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        actor_name=(actor_name or "system").strip(),
        action=action.strip(),
        resource_type=resource_type.strip(),
        resource_id=(resource_id or "").strip(),
        diff_json=dict(diff_json or {}),
        share_token=share_token,
    )
    db.add(entry)
    await db.flush()
    return entry


async def list_audit_logs(
    db: AsyncSession,
    workspace_id: str,
    *,
    resource_type: str | None = None,
    action: str | None = None,
    limit: int = 50,
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.workspace_id == workspace_id)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type.strip())
    if action:
        stmt = stmt.where(AuditLog.action == action.strip())
    stmt = stmt.order_by(desc(AuditLog.created_at)).limit(max(1, min(limit, 200)))
    res = await db.execute(stmt)
    return list(res.scalars().all())


def compute_structured_diff(
    before_text: str,
    after_text: str,
    label: str = "content",
) -> dict[str, Any]:
    """Compute structured revision diff hunks, line counts, similarity ratio, and unified diff."""
    before_lines = (before_text or "").splitlines()
    after_lines = (after_text or "").splitlines()

    matcher = difflib.SequenceMatcher(None, before_lines, after_lines)
    hunks: list[dict[str, Any]] = []
    added_lines = 0
    removed_lines = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        b_slice = before_lines[i1:i2]
        a_slice = after_lines[j1:j2]
        if tag == "insert":
            added_lines += len(a_slice)
        elif tag == "delete":
            removed_lines += len(b_slice)
        elif tag == "replace":
            removed_lines += len(b_slice)
            added_lines += len(a_slice)

        hunks.append(
            {
                "tag": tag,  # equal | insert | delete | replace
                "before_start": i1,
                "before_end": i2,
                "after_start": j1,
                "after_end": j2,
                "before_lines": b_slice,
                "after_lines": a_slice,
            }
        )

    unified = "\n".join(
        difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile=f"a/{label}",
            tofile=f"b/{label}",
            lineterm="",
        )
    )

    # Character-level fallback ratio when line lists are empty
    if not before_lines and not after_lines:
        similarity = 1.0
    else:
        char_matcher = difflib.SequenceMatcher(None, before_text or "", after_text or "")
        similarity = round(char_matcher.ratio(), 4)

    return {
        "label": label,
        "hunks": hunks,
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "similarity_ratio": similarity,
        "unified_diff": unified,
    }


def _clean_variant_preview(v: ContentVariant) -> dict[str, Any]:
    """Sanitized read-only preview of a ContentVariant (no internal secrets/credentials)."""
    return {
        "id": v.id,
        "master_id": v.master_id,
        "platform": v.platform,
        "target_language": v.target_language,
        "modality": v.modality,
        "ab_group": v.ab_group,
        "ab_hook_style": v.ab_hook_style,
        "ab_winner": bool(v.ab_winner),
        "title": v.title,
        "body": v.body,
        "html_body": v.html_body,
        "hashtags": list(v.hashtags_json or []),
        "theme": v.theme,
        "quality_score": float(v.quality_score or 0.0),
        "status": v.status,
        "media_assets": [
            {
                "kind": item.get("kind", "image"),
                "width": item.get("width", 0),
                "height": item.get("height", 0),
                "duration": item.get("duration", 0.0),
                "storage_key": item.get("storage_key", ""),
            }
            for item in (v.media_assets_json or [])
            if isinstance(item, dict)
        ],
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


def _clean_master_preview(m: MasterContent) -> dict[str, Any]:
    """Sanitized read-only preview of a MasterContent (no internal workspace secrets)."""
    return {
        "id": m.id,
        "title": m.title,
        "thesis": m.thesis,
        "body_markdown": m.body_markdown,
        "evidence_pack": list(m.evidence_pack_json or []),
        "language": m.language,
        "status": m.status,
        "quality_score": float(m.quality_score or 0.0),
        "breaking_sprint": bool(m.breaking_sprint),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


async def create_readonly_share(
    db: AsyncSession,
    workspace_id: str,
    *,
    actor_user_id: str | None = None,
    actor_name: str = "admin",
    resource_type: str = "master_content",
    resource_id: str,
    note: str = "",
) -> dict[str, Any]:
    """Generate a cryptographic read-only client share token and persist it in AuditLog."""
    rtype = (resource_type or "master_content").strip()
    rid = (resource_id or "").strip()

    if rtype == "master_content":
        master = await db.get(MasterContent, rid)
        if not master or master.workspace_id != workspace_id:
            raise LookupError("MasterContent not found")
    elif rtype == "content_variant":
        variant = await db.get(ContentVariant, rid)
        if not variant or variant.workspace_id != workspace_id:
            raise LookupError("ContentVariant not found")
    else:
        raise ValueError("resource_type must be 'master_content' or 'content_variant'")

    share_token = f"shr_{secrets.token_urlsafe(24)}"
    audit = await log_audit_event(
        db,
        workspace_id,
        actor_user_id=actor_user_id,
        actor_name=actor_name,
        action="share.created",
        resource_type=rtype,
        resource_id=rid,
        diff_json={"note": (note or "").strip()},
        share_token=share_token,
    )

    return {
        "audit_id": audit.id,
        "share_token": share_token,
        "share_path": f"/api/v3/audit/share/{share_token}",
        "resource_type": rtype,
        "resource_id": rid,
        "note": (note or "").strip(),
        "created_by": audit.actor_name,
        "created_at": audit.created_at.isoformat() if audit.created_at else None,
    }


async def get_readonly_share_payload(
    db: AsyncSession,
    share_token: str,
) -> dict[str, Any] | None:
    """Resolve an unauthenticated read-only client preview payload by share_token."""
    token = (share_token or "").strip()
    if not token:
        return None

    res = await db.execute(
        select(AuditLog)
        .where(AuditLog.share_token == token, AuditLog.action == "share.created")
        .order_by(desc(AuditLog.created_at))
        .limit(1)
    )
    audit = res.scalar_one_or_none()
    if audit is None:
        return None

    note = ""
    if isinstance(audit.diff_json, dict):
        note = str(audit.diff_json.get("note") or "")

    base_payload: dict[str, Any] = {
        "share_token": audit.share_token,
        "readonly": True,
        "resource_type": audit.resource_type,
        "resource_id": audit.resource_id,
        "note": note,
        "shared_by": audit.actor_name,
        "shared_at": audit.created_at.isoformat() if audit.created_at else None,
    }

    if audit.resource_type == "master_content":
        master = await db.get(MasterContent, audit.resource_id)
        if not master or master.workspace_id != audit.workspace_id:
            return None
        v_res = await db.execute(
            select(ContentVariant)
            .where(
                ContentVariant.workspace_id == audit.workspace_id,
                ContentVariant.master_id == master.id,
            )
            .order_by(asc(ContentVariant.created_at))
        )
        variants = list(v_res.scalars().all())
        base_payload["master"] = _clean_master_preview(master)
        base_payload["variants"] = [_clean_variant_preview(v) for v in variants]
        return base_payload

    if audit.resource_type == "content_variant":
        variant = await db.get(ContentVariant, audit.resource_id)
        if not variant or variant.workspace_id != audit.workspace_id:
            return None
        master = await db.get(MasterContent, variant.master_id)
        base_payload["variant"] = _clean_variant_preview(variant)
        if master and master.workspace_id == audit.workspace_id:
            base_payload["master"] = {
                "id": master.id,
                "title": master.title,
                "thesis": master.thesis,
                "language": master.language,
            }
        else:
            base_payload["master"] = None
        return base_payload

    return None


# --- 14-Day Multi-Platform Editorial Calendar & Conflict Detection ---


def _parse_start_date(start_date: str | date | datetime | None) -> date:
    if start_date is None:
        return utcnow().date()
    if isinstance(start_date, datetime):
        return start_date.date()
    if isinstance(start_date, date):
        return start_date
    return date.fromisoformat(str(start_date).strip()[:10])


async def get_calendar_events(
    db: AsyncSession,
    workspace_id: str,
    *,
    days: int = 14,
    start_date: str | date | datetime | None = None,
) -> dict[str, Any]:
    """Return a 14-day multi-platform calendar grid with same-account 30-minute conflict detection."""
    span_days = max(1, min(int(days or 14), 60))
    origin = _parse_start_date(start_date)
    grid_dates = [(origin + timedelta(days=i)).isoformat() for i in range(span_days)]
    grid_date_set = set(grid_dates)

    window_start = datetime(origin.year, origin.month, origin.day, tzinfo=timezone.utc)
    window_end = window_start + timedelta(days=span_days)
    recent_floor = window_start - timedelta(days=7)

    stmt = (
        select(
            PublishJob,
            Account.display_name,
            Account.handle,
            ContentVariant.title,
        )
        .outerjoin(Account, Account.id == PublishJob.account_id)
        .outerjoin(ContentVariant, ContentVariant.id == PublishJob.variant_id)
        .where(
            PublishJob.workspace_id == workspace_id,
            PublishJob.scheduled_at >= recent_floor,
            PublishJob.scheduled_at < window_end,
        )
        .order_by(asc(PublishJob.scheduled_at))
    )
    rows = (await db.execute(stmt)).all()

    # Build normalized job entries
    parsed_items: list[dict[str, Any]] = []
    for job, account_display_name, account_handle, variant_title in rows:
        sched_utc = _ensure_utc(job.scheduled_at)
        parsed_items.append(
            {
                "job": job,
                "scheduled_utc": sched_utc,
                "account_display_name": account_display_name or "",
                "account_handle": account_handle or "",
                "variant_title": variant_title or "",
            }
        )

    # Detect same-account conflicts within 30 minutes across non-cancelled jobs
    conflicts_by_id: dict[str, list[str]] = {item["job"].id: [] for item in parsed_items}
    active_by_account: dict[str, list[dict[str, Any]]] = {}
    for item in parsed_items:
        if item["job"].status == "cancelled":
            continue
        active_by_account.setdefault(item["job"].account_id, []).append(item)

    for acct_items in active_by_account.values():
        acct_items.sort(key=lambda x: x["scheduled_utc"])
        n = len(acct_items)
        for i in range(n):
            for j in range(i + 1, n):
                delta = abs(acct_items[j]["scheduled_utc"] - acct_items[i]["scheduled_utc"])
                if delta < CONFLICT_WINDOW:
                    id_i = acct_items[i]["job"].id
                    id_j = acct_items[j]["job"].id
                    conflicts_by_id[id_i].append(id_j)
                    conflicts_by_id[id_j].append(id_i)
                else:
                    # Sorted by scheduled_utc, so no later item can be within CONFLICT_WINDOW of i
                    break

    events: list[dict[str, Any]] = []
    days_map: dict[str, list[dict[str, Any]]] = {d: [] for d in grid_dates}
    recent_events: list[dict[str, Any]] = []

    for item in parsed_items:
        job: PublishJob = item["job"]
        sched_utc: datetime = item["scheduled_utc"]
        event_date = sched_utc.date().isoformat()
        conflict_ids = conflicts_by_id.get(job.id, [])
        in_window = event_date in grid_date_set

        event_dict = {
            "id": job.id,
            "variant_id": job.variant_id,
            "variant_title": item["variant_title"],
            "account_id": job.account_id,
            "account_name": item["account_display_name"],
            "account_handle": item["account_handle"],
            "platform": job.platform,
            "status": job.status,
            "scheduled_at": sched_utc.isoformat(),
            "date": event_date,
            "time": sched_utc.strftime("%H:%M"),
            "in_window": in_window,
            "has_conflict": bool(conflict_ids),
            "conflict_with": conflict_ids,
            "external_url": job.external_url,
        }
        events.append(event_dict)
        if in_window:
            days_map[event_date].append(event_dict)
        else:
            recent_events.append(event_dict)

    conflict_count = sum(1 for e in events if e["has_conflict"])

    return {
        "start_date": grid_dates[0],
        "end_date": grid_dates[-1],
        "days_count": span_days,
        "total_events": len(events),
        "conflict_count": conflict_count,
        "events": events,
        "recent_events": recent_events,
        "days": [
            {
                "date": day_str,
                "events": days_map[day_str],
            }
            for day_str in grid_dates
        ],
        "golden_slots": GOLDEN_SLOTS,
    }


async def reschedule_calendar_job(
    db: AsyncSession,
    workspace_id: str,
    job_id: str,
    new_scheduled_at: datetime,
    *,
    force: bool = False,
    actor_user_id: str | None = None,
    actor_name: str = "admin",
) -> dict[str, Any]:
    """Reschedule a PublishJob with 30-minute same-account collision guard and AuditLog trail."""
    job = await db.get(PublishJob, job_id)
    if not job or job.workspace_id != workspace_id:
        raise LookupError("PublishJob not found")

    target_utc = _ensure_utc(new_scheduled_at)

    # Check other non-cancelled jobs on the same account within 30 minutes
    other_res = await db.execute(
        select(PublishJob).where(
            PublishJob.workspace_id == workspace_id,
            PublishJob.account_id == job.account_id,
            PublishJob.id != job.id,
            PublishJob.status != "cancelled",
        )
    )
    others = list(other_res.scalars().all())
    conflict_ids = [
        other.id
        for other in others
        if abs(_ensure_utc(other.scheduled_at) - target_utc) < CONFLICT_WINDOW
    ]

    if conflict_ids and not force:
        raise ScheduleConflictError(
            conflict_ids,
            account_id=job.account_id,
            requested_at=target_utc,
        )

    old_scheduled_iso = _ensure_utc(job.scheduled_at).isoformat() if job.scheduled_at else None
    job.scheduled_at = target_utc

    audit = await log_audit_event(
        db,
        workspace_id,
        actor_user_id=actor_user_id,
        actor_name=actor_name,
        action="calendar.rescheduled",
        resource_type="publish_job",
        resource_id=job.id,
        diff_json={
            "old_scheduled_at": old_scheduled_iso,
            "new_scheduled_at": target_utc.isoformat(),
            "forced": bool(force),
            "conflict_with": conflict_ids,
        },
    )

    await db.flush()

    return {
        "id": job.id,
        "variant_id": job.variant_id,
        "account_id": job.account_id,
        "platform": job.platform,
        "status": job.status,
        "old_scheduled_at": old_scheduled_iso,
        "scheduled_at": target_utc.isoformat(),
        "forced": bool(force),
        "has_conflict": bool(conflict_ids),
        "conflict_with": conflict_ids,
        "audit_id": audit.id,
    }
