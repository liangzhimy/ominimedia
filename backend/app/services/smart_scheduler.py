"""OmniMedia Studio v4.0 Smart Calendar Auto-Pilot: Golden-Slot Bin-Packing Scheduler with >=35m Anti-Collision."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Account, ContentVariant, PublishJob, utcnow
from .collab_audit import GOLDEN_SLOTS, log_audit_event
from .publish_scheduler import create_publish_job

MIN_ACCOUNT_SPACING = timedelta(minutes=35)

FALLBACK_GOLDEN_SLOTS: list[dict[str, str]] = [
    {"time": "09:00", "tz": "UTC", "label": "Morning Window"},
    {"time": "14:00", "tz": "UTC", "label": "Midday Peak"},
    {"time": "20:00", "tz": "UTC", "label": "Evening Prime"},
]

ACTIVE_JOB_STATUSES: tuple[str, ...] = (
    "pending",
    "queued",
    "running",
    "risk_paused",
    "published",
    "draft_saved",
    "awaiting_approval",
)


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_tz(tz_name: str | None):
    if not tz_name or tz_name.upper() == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def _get_platform_golden_slots(platform: str) -> list[dict[str, str]]:
    slots = GOLDEN_SLOTS.get((platform or "").strip())
    if slots:
        return list(slots)
    return list(FALLBACK_GOLDEN_SLOTS)


def generate_candidate_golden_slots(
    platform: str,
    *,
    now_utc: datetime | None = None,
    days: int = 7,
) -> list[tuple[datetime, str]]:
    """Generate sorted UTC candidate timestamps for a platform's golden windows over the next `days` days."""
    anchor = _ensure_utc(now_utc)
    span_days = max(1, min(int(days or 7), 60))
    min_start = anchor + timedelta(minutes=5)
    window_end = anchor + timedelta(days=span_days)

    slot_defs = _get_platform_golden_slots(platform)
    candidates: list[tuple[datetime, str]] = []
    seen_ts: set[int] = set()

    for slot in slot_defs:
        time_str = str(slot.get("time") or "12:00").strip()
        try:
            hh_str, mm_str = time_str.split(":", 1)
            hour, minute = int(hh_str), int(mm_str)
        except (ValueError, AttributeError):
            hour, minute = 12, 0

        tz = _resolve_tz(slot.get("tz"))
        label = str(slot.get("label") or f"{hour:02d}:{minute:02d}").strip()
        local_today = anchor.astimezone(tz).date()

        # Iterate -1 .. span_days + 1 to safely cover all timezone offsets
        for day_offset in range(-1, span_days + 2):
            target_date = local_today + timedelta(days=day_offset)
            local_dt = datetime(
                target_date.year,
                target_date.month,
                target_date.day,
                hour,
                minute,
                0,
                tzinfo=tz,
            )
            slot_utc = local_dt.astimezone(timezone.utc)
            if min_start <= slot_utc <= window_end:
                epoch = int(slot_utc.timestamp())
                if epoch not in seen_ts:
                    seen_ts.add(epoch)
                    candidates.append((slot_utc, f"{time_str} {label}".strip()))

    candidates.sort(key=lambda item: item[0])
    return candidates


def _is_slot_spaced(candidate_utc: datetime, occupied_times: list[datetime]) -> bool:
    for existing in occupied_times:
        if abs(candidate_utc - existing) < MIN_ACCOUNT_SPACING:
            return False
    return True


async def auto_fill_golden_calendar(
    db: AsyncSession,
    workspace_id: str,
    *,
    days: int = 7,
    max_jobs: int = 8,
    dry_run: bool = False,
    platform: str | None = None,
    actor_user_id: str | None = None,
    actor_name: str = "admin",
) -> dict[str, Any]:
    """Auto-schedule unscheduled ready/needs_review variants into platform golden windows with >=35m spacing."""
    span_days = max(1, min(int(days or 7), 60))
    job_cap = max(1, min(int(max_jobs or 8), 100))
    platform_filter = (platform or "").strip() or None
    now_utc = utcnow()

    # 1. Load variants that already have an active/pending/queued/published PublishJob
    active_jobs_res = await db.execute(
        select(PublishJob.variant_id).where(
            PublishJob.workspace_id == workspace_id,
            PublishJob.status.in_(ACTIVE_JOB_STATUSES),
        )
    )
    already_scheduled_variant_ids = {row[0] for row in active_jobs_res.all() if row[0]}

    # 2. Load candidate ContentVariants
    variant_stmt = select(ContentVariant).where(
        ContentVariant.workspace_id == workspace_id,
        ContentVariant.status.in_(("ready", "needs_review")),
    )
    if platform_filter:
        variant_stmt = variant_stmt.where(ContentVariant.platform == platform_filter)
    variant_stmt = variant_stmt.order_by(asc(ContentVariant.created_at), asc(ContentVariant.id))

    all_ready_variants = list((await db.execute(variant_stmt)).scalars().all())
    candidate_variants = [v for v in all_ready_variants if v.id not in already_scheduled_variant_ids]

    # 3. Load all non-risk_locked workspace Accounts grouped by platform
    accounts_res = await db.execute(
        select(Account)
        .where(
            Account.workspace_id == workspace_id,
            Account.risk_locked.is_(False),
            Account.session_status != "risk_locked",
        )
        .order_by(asc(Account.created_at), asc(Account.id))
    )
    all_accounts = list(accounts_res.scalars().all())
    accounts_by_platform: dict[str, list[Account]] = {}
    for acc in all_accounts:
        accounts_by_platform.setdefault(acc.platform, []).append(acc)

    # 4. Load all existing non-cancelled PublishJobs to track occupied timestamps per account
    occupied_by_account: dict[str, list[datetime]] = {acc.id: [] for acc in all_accounts}
    if all_accounts:
        existing_jobs_res = await db.execute(
            select(PublishJob.account_id, PublishJob.scheduled_at).where(
                PublishJob.workspace_id == workspace_id,
                PublishJob.status != "cancelled",
            )
        )
        for acc_id, sched_at in existing_jobs_res.all():
            if acc_id in occupied_by_account and sched_at is not None:
                occupied_by_account[acc_id].append(_ensure_utc(sched_at))

    # Cache candidate golden slots per platform
    slots_cache: dict[str, list[tuple[datetime, str]]] = {}
    planned_jobs: list[dict[str, Any]] = []
    skipped_count = 0

    for variant in candidate_variants:
        if len(planned_jobs) >= job_cap:
            break

        target_accounts = accounts_by_platform.get(variant.platform) or all_accounts
        if not target_accounts:
            skipped_count += 1
            continue

        if variant.platform not in slots_cache:
            slots_cache[variant.platform] = generate_candidate_golden_slots(
                variant.platform,
                now_utc=now_utc,
                days=span_days,
            )
        platform_slots = slots_cache[variant.platform]

        # Pick earliest available (slot_utc, load, account, slot_label) across candidate accounts
        chosen: tuple[datetime, str, Account] | None = None
        for slot_utc, slot_label in platform_slots:
            eligible_accounts = [
                acc
                for acc in target_accounts
                if _is_slot_spaced(slot_utc, occupied_by_account.get(acc.id, []))
            ]
            if eligible_accounts:
                eligible_accounts.sort(key=lambda a: (len(occupied_by_account.get(a.id, [])), a.id))
                chosen = (slot_utc, slot_label, eligible_accounts[0])
                break

        if chosen is None:
            skipped_count += 1
            continue

        slot_utc, slot_label, account = chosen
        occupied_by_account.setdefault(account.id, []).append(slot_utc)

        job_id: str | None = None
        if not dry_run:
            job, created = await create_publish_job(
                db,
                workspace_id,
                variant=variant,
                account=account,
                scheduled_at=slot_utc,
                apply_jitter=False,
            )
            if not created:
                # Previous cancelled/failed job used the default idempotency key; allocate fresh autopilot key
                job, _ = await create_publish_job(
                    db,
                    workspace_id,
                    variant=variant,
                    account=account,
                    scheduled_at=slot_utc,
                    apply_jitter=False,
                    idempotency_key=f"autopilot:{variant.id}:{account.id}:{int(slot_utc.timestamp())}",
                )
            job_id = job.id

        planned_jobs.append(
            {
                "job_id": job_id,
                "variant_id": variant.id,
                "account_id": account.id,
                "account_name": account.display_name,
                "platform": variant.platform,
                "title": variant.title,
                "scheduled_at": slot_utc.isoformat(),
                "slot_label": slot_label,
            }
        )

    if not dry_run:
        await log_audit_event(
            db,
            workspace_id,
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            action="calendar.auto_filled",
            resource_type="calendar",
            resource_id=workspace_id,
            diff_json={
                "days": span_days,
                "max_jobs": job_cap,
                "platform": platform_filter,
                "scheduled_count": len(planned_jobs),
                "skipped_count": skipped_count,
                "job_ids": [item["job_id"] for item in planned_jobs if item["job_id"]],
            },
        )
        await db.flush()

    return {
        "dry_run": bool(dry_run),
        "days": span_days,
        "scheduled_count": len(planned_jobs),
        "skipped_count": skipped_count,
        "jobs": planned_jobs,
    }
