"""PublishScheduler: 4-Engine Smart Fallback Chain, Geo-IP Isolation, Mutex Lock, Idempotency & Risk Takeover."""
from __future__ import annotations

import base64
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.alerts import send_alert
from ..core.events import event_bus
from ..core.locks import resource_locks
from ..core.security import decrypt_json_secret
from ..core.storage import get_storage
from ..drivers.api_driver import OfficialApiDriver
from ..drivers.base import BasePublishDriver, GeoIsolationError, RiskChallengeError
from ..drivers.chrome_cdp_driver import ChromeCDPDriver, cdp_warm_pool
from ..drivers.chrome_ext_driver import ChromeExtensionDriver
from ..drivers.mobile_emu_driver import MobileEmulatorDriver
from ..models import Account, ContentVariant, PublishJob, utcnow
from ..schemas import SignedMediaItem, UnifiedContentPackage


DRIVERS: dict[str, BasePublishDriver] = {
    "api": OfficialApiDriver(),
    "chrome_ext": ChromeExtensionDriver(),
    "chrome_cdp": ChromeCDPDriver(),
    "mobile_emu": MobileEmulatorDriver(),
}


def build_unified_package(
    job: PublishJob,
    variant: ContentVariant,
    account: Account,
    *,
    base_url: str | None = None,
) -> UnifiedContentPackage:
    """Build cross-network UnifiedContentPackage carrying HMAC signed media_urls + sha256."""
    storage = get_storage()
    signed_items: list[SignedMediaItem] = []
    local_files: list[str] = []

    for asset in (variant.media_assets_json or []):
        s_key = asset.get("storage_key", "")
        if not s_key:
            continue
        signed_url = storage.sign_url(s_key, base_url=base_url)
        signed_items.append(
            SignedMediaItem(
                storage_key=s_key,
                local_path=asset.get("local_path", ""),
                signed_url=signed_url,
                sha256=asset.get("sha256", ""),
                kind=asset.get("kind", "image"),
                width=int(asset.get("width", 0)),
                height=int(asset.get("height", 0)),
                duration=float(asset.get("duration", 0.0)),
                filename=asset.get("filename", s_key.split("/")[-1]),
            )
        )
        if asset.get("local_path"):
            local_files.append(asset["local_path"])

    return UnifiedContentPackage(
        job_id=job.id,
        variant_id=variant.id,
        workspace_id=job.workspace_id,
        platform=account.platform,
        modality=variant.modality,
        target_language=variant.target_language,
        title=variant.title,
        body=variant.body,
        html_body=variant.html_body or "",
        hashtags=list(variant.hashtags_json or []),
        publish_mode=account.publish_mode,
        scheduled_at=job.scheduled_at,
        media_files=local_files,
        media_urls=signed_items,
    )


async def create_publish_job(
    db: AsyncSession,
    workspace_id: str,
    *,
    variant: ContentVariant,
    account: Account,
    pipeline_id: str | None = None,
    scheduled_at: datetime | None = None,
    apply_jitter: bool = False,
    idempotency_key: str | None = None,
) -> tuple[PublishJob, bool]:
    """Create an idempotent PublishJob. Returns (job, created)."""
    idem = idempotency_key or f"{variant.id}:{account.id}"
    existing = await db.execute(
        select(PublishJob).where(
            PublishJob.workspace_id == workspace_id,
            PublishJob.idempotency_key == idem,
        )
    )
    found = existing.scalar_one_or_none()
    if found:
        return found, False

    jitter = random.randint(15, 180) if apply_jitter else 0
    sched = (scheduled_at or utcnow()) + timedelta(seconds=jitter)
    initial_status = "awaiting_approval" if account.publish_mode == "approval" else "pending"

    job = PublishJob(
        workspace_id=workspace_id,
        idempotency_key=idem,
        variant_id=variant.id,
        account_id=account.id,
        pipeline_id=pipeline_id,
        platform=account.platform,
        status=initial_status,
        scheduled_at=sched,
        jitter_seconds=jitter,
    )
    db.add(job)
    await db.flush()
    return job, True


async def execute_publish_job(
    db: AsyncSession,
    job: PublishJob,
    *,
    simulate_risk: str = "",
    base_url: str | None = None,
    force_approve: bool = False,
) -> PublishJob:
    """Execute PublishJob through account's fallback driver chain with per-account/device/profile mutex lock."""
    account = await db.get(Account, job.account_id)
    variant = await db.get(ContentVariant, job.variant_id)
    if not account or not variant:
        job.status = "failed"
        job.error_message = "Account or ContentVariant not found"
        return job

    if job.status == "awaiting_approval" and not force_approve:
        return job

    if account.risk_locked and job.status != "risk_paused":
        job.status = "queued"
        job.error_message = f"Account '{account.display_name}' is risk-locked pending human takeover"
        return job

    if account.published_today >= account.daily_limit:
        job.status = "failed"
        job.error_message = f"Daily publish limit reached ({account.published_today}/{account.daily_limit})"
        return job

    # Lock keys prevent collisions on same account, ADB device, or Chrome profile
    lock_keys = [f"account:{account.id}"]
    if account.adb_device_id:
        lock_keys.append(f"device:{account.adb_device_id}")
    if account.chrome_profile:
        lock_keys.append(f"profile:{account.chrome_profile}")

    async with resource_locks.acquire(*lock_keys, holder=f"job:{job.id}"):
        job.status = "running"
        job.error_message = ""
        await db.flush()

        package = build_unified_package(job, variant, account, base_url=base_url)
        credentials = decrypt_json_secret(account.credentials_encrypted)
        driver_chain = list(account.driver_chain_json or ["chrome_ext", "chrome_cdp", "mobile_emu"])
        trace: list[dict[str, Any]] = []

        for drv_name in driver_chain:
            driver = DRIVERS.get(drv_name)
            if not driver:
                trace.append({"driver": drv_name, "result": "skipped", "reason": "unknown driver"})
                continue

            try:
                res = await driver.publish(
                    account,
                    package,
                    credentials=credentials,
                    simulate_risk=simulate_risk,
                )
                if res.ok:
                    trace.append(
                        {
                            "driver": drv_name,
                            "result": "success",
                            "status": res.status,
                            "executor_node_id": res.executor_node_id,
                            "metadata": res.metadata,
                        }
                    )
                    job.status = res.status
                    job.driver_used = drv_name
                    job.fallback_trace_json = trace
                    job.executor_node_id = res.executor_node_id
                    job.external_post_id = res.external_post_id
                    job.external_url = res.external_url
                    job.published_at = utcnow()
                    job.risk_type = ""
                    account.published_today += 1
                    account.risk_locked = False
                    account.session_status = "healthy"
                    variant.status = "published" if res.status == "published" else variant.status
                    await db.flush()
                    await event_bus.broadcast(
                        job.workspace_id,
                        "publish.completed",
                        {
                            "job_id": job.id,
                            "platform": job.platform,
                            "driver": drv_name,
                            "status": job.status,
                            "external_url": job.external_url,
                        },
                    )
                    return job

                trace.append({"driver": drv_name, "result": "fallback", "reason": res.error})

            except GeoIsolationError as geo_exc:
                trace.append({"driver": drv_name, "result": "geo_blocked", "reason": str(geo_exc)})
                continue

            except RiskChallengeError as risk_exc:
                trace.append(
                    {
                        "driver": drv_name,
                        "result": "risk_paused",
                        "risk_type": risk_exc.risk_type,
                        "reason": str(risk_exc),
                    }
                )
                screenshot_key = ""
                if risk_exc.screenshot_b64:
                    storage = get_storage()
                    stored = storage.put_bytes(
                        f"{job.workspace_id}/takeover/{job.id}_{uuid.uuid4().hex[:6]}.png",
                        base64.b64decode(risk_exc.screenshot_b64),
                        content_type="image/png",
                    )
                    screenshot_key = stored.storage_key
                    event_bus.update_takeover_frame(
                        job.id,
                        {
                            "job_id": job.id,
                            "account_id": account.id,
                            "platform": account.platform,
                            "driver": drv_name,
                            "executor_node_id": risk_exc.executor_node_id,
                            "risk_type": risk_exc.risk_type,
                            "screenshot_b64": risk_exc.screenshot_b64,
                            "signed_url": stored.signed_url,
                            "width": 1280,
                            "height": 800,
                        },
                    )

                # Pause job + lock account queue + dispatch real-time alert
                job.status = "risk_paused"
                job.driver_used = drv_name
                job.fallback_trace_json = trace
                job.executor_node_id = risk_exc.executor_node_id
                job.risk_type = risk_exc.risk_type
                job.risk_screenshot_key = screenshot_key
                job.error_message = str(risk_exc)
                account.risk_locked = True
                account.session_status = "risk_locked"
                await db.flush()

                await send_alert(
                    db,
                    job.workspace_id,
                    title=f"风控拦截需接管：{account.display_name} ({account.platform})",
                    message=f"触发 {risk_exc.risk_type} 验证，已暂停任务 {job.id} 并锁定该账号队列。请前往控制台实时画布交互验证后一键断点续跑。",
                    severity="critical",
                    extra={"job_id": job.id, "account_id": account.id, "risk_type": risk_exc.risk_type},
                )
                return job

            except Exception as exc:
                trace.append({"driver": drv_name, "result": "error", "reason": str(exc)})

        job.status = "failed"
        job.fallback_trace_json = trace
        job.error_message = trace[-1]["reason"] if trace else "All drivers in fallback chain failed"
        await db.flush()
        return job


async def resume_risk_paused_job(
    db: AsyncSession,
    job: PublishJob,
    *,
    base_url: str | None = None,
) -> PublishJob:
    """Unlock account and resume a risk-paused publish job from its checkpoint."""
    account = await db.get(Account, job.account_id)
    if account:
        account.risk_locked = False
        account.session_status = "healthy"
    await cdp_warm_pool.close_takeover_page(job.id)
    job.retry_count += 1
    job.status = "queued"
    job.risk_type = ""
    await db.flush()
    return await execute_publish_job(db, job, simulate_risk="", base_url=base_url, force_approve=True)


async def patrol_account_sessions(db: AsyncSession, workspace_id: str | None = None) -> list[dict[str, Any]]:
    """Patrol all accounts every 6h and alert ahead of session expiration."""
    stmt = select(Account)
    if workspace_id:
        stmt = stmt.where(Account.workspace_id == workspace_id)
    res = await db.execute(stmt)
    accounts = list(res.scalars().all())
    reports: list[dict[str, Any]] = []

    for acc in accounts:
        creds = decrypt_json_secret(acc.credentials_encrypted)
        primary_drv = (acc.driver_chain_json or ["chrome_cdp"])[0]
        driver = DRIVERS.get(primary_drv, DRIVERS["chrome_cdp"])
        health = await driver.check_session(acc, credentials=creds)
        acc.last_checked_at = utcnow()
        if not acc.risk_locked:
            acc.session_status = health.status
        if health.expires_at:
            acc.session_expires_at = health.expires_at
        if health.status in {"expiring", "expired"}:
            await send_alert(
                db,
                acc.workspace_id,
                title=f"账号登录态预警：{acc.display_name}",
                message=f"平台 {acc.platform} 登录态状态为 {health.status}：{health.message}",
                severity="warning",
                extra={"account_id": acc.id, "platform": acc.platform},
            )
        reports.append(
            {
                "account_id": acc.id,
                "platform": acc.platform,
                "display_name": acc.display_name,
                "status": acc.session_status,
                "driver": primary_drv,
                "message": health.message,
            }
        )
    return reports
