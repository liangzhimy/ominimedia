"""OmniMedia Studio v4.0 Six-Pillar Quality Diagnostics & Self-Healing Repair Engine."""
from __future__ import annotations

import importlib
import inspect
import os
import re
import shutil
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..core.events import event_bus
from ..core.security import decrypt_secret, encrypt_secret
from ..core.storage import get_storage
from ..core.telemetry import telemetry_collector
from ..database import get_engine
from ..models import (
    Account,
    AuditLog,
    CampaignRun,
    ComplianceRule,
    ContentVariant,
    CreativeTemplate,
    EventCluster,
    ExecutorNode,
    MasterContent,
    PublishJob,
    Signal,
    Source,
    User,
    ViralAnalysisRecord,
    Workspace,
    utcnow,
)
from .background_runner import background_runner
from .collab_audit import log_audit_event
from .compliance_guard import (
    DEFAULT_COMPLIANCE_RULES,
    audit_account_fingerprint_health,
    ensure_default_compliance_rules,
    scan_text_compliance,
)

TEMP_CACHE_DIR = Path("/tmp/omni_cache")
STUCK_JOB_THRESHOLD = timedelta(minutes=30)
CACHE_STALE_SECONDS = 24 * 3600

DEFAULT_REPAIR_ACTIONS: list[str] = [
    "unlock_stuck_jobs",
    "clean_temp_cache",
    "ensure_compliance_rules",
    "ensure_builtin_templates",
]

PILLAR_WEIGHTS: dict[str, float] = {
    "api_sla": 0.20,
    "db_integrity": 0.15,
    "media_pipeline": 0.15,
    "security_hygiene": 0.20,
    "content_quality": 0.15,
    "automation_health": 0.15,
}

_TEMPLATE_SERVICE_CANDIDATES: tuple[str, ...] = (
    ".template_campaign",
    ".template_studio",
    ".creative_templates",
    ".campaign_lab",
    ".templates",
)


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 1)


def _score_to_status(score: float) -> str:
    if score >= 90.0:
        return "excellent"
    if score >= 78.0:
        return "good"
    if score >= 60.0:
        return "warn"
    return "critical"


def _score_to_grade(score: float) -> str:
    if score >= 92.0:
        return "A+"
    if score >= 85.0:
        return "A"
    if score >= 78.0:
        return "B+"
    if score >= 70.0:
        return "B"
    return "C"


def _in_memory_default_compliance_passed(text_content: str, platform: str) -> bool:
    """Pure read-only fallback compliance check using built-in blocking rules."""
    plat = (platform or "all").strip().lower()
    src = text_content or ""
    for rule in DEFAULT_COMPLIANCE_RULES:
        if rule.get("severity") != "block":
            continue
        rp = (rule.get("platform") or "all").strip().lower()
        if rp != "all" and plat != "all":
            parts = [p.strip() for p in rp.split(",") if p.strip()]
            if "all" not in parts and plat not in parts:
                continue
        pat = rule.get("pattern", "")
        if pat and re.search(re.escape(pat), src, flags=re.IGNORECASE):
            return False
    return True


def _resolve_storage_root() -> Path:
    storage = get_storage()
    root = getattr(storage, "root", None)
    if isinstance(root, Path):
        return root
    return Path(get_settings().local_storage_dir).resolve()


def _probe_directory_writable(directory: Path) -> bool:
    probe_file = directory / f".omni_health_probe_{uuid.uuid4().hex[:8]}"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe_file.write_bytes(b"ok")
        return True
    except OSError:
        return False
    finally:
        try:
            if probe_file.exists():
                probe_file.unlink()
        except OSError:
            pass


def _measure_directory(directory: Path) -> tuple[int, int]:
    """Return (file_count, total_bytes) safely without following symlinks."""
    if not directory.exists() or not directory.is_dir():
        return 0, 0
    file_count = 0
    total_bytes = 0
    for root_dir, _dirs, files in os.walk(directory, followlinks=False):
        for fname in files:
            fpath = Path(root_dir) / fname
            try:
                if fpath.is_symlink():
                    continue
                st = fpath.stat()
                file_count += 1
                total_bytes += st.st_size
            except OSError:
                continue
    return file_count, total_bytes


# --- Pillar 1: API Performance & Error Budget ---


def _audit_api_sla() -> tuple[dict[str, Any], list[str]]:
    snap = telemetry_collector.snapshot()
    window_size = int(snap.get("window_size", 0))
    error_count = int(snap.get("error_count", 0))
    error_rate_pct = float(snap.get("error_rate_pct", 0.0))
    lat = snap.get("latency_ms", {})
    p50_ms = float(lat.get("p50", 0.0))
    p95_ms = float(lat.get("p95", 0.0))
    p99_ms = float(lat.get("p99", 0.0))
    avg_ms = float(lat.get("avg", 0.0))

    recommendations: list[str] = []
    if window_size == 0:
        score = 98.0
        summary = "尚无 HTTP 采样流量，API 性能基线待热身 / Cold baseline (0 requests recorded yet)."
    else:
        score = 100.0
        if error_rate_pct > 0.0:
            score -= min(50.0, error_rate_pct * 5.0)
        if p95_ms > 200.0:
            score -= min(40.0, (p95_ms - 200.0) / 30.0)
        score = _clamp_score(score)
        summary = (
            f"窗口内 {window_size} 次请求，5xx 错误率 {error_rate_pct:.2f}%，P95 延迟 {p95_ms:.1f}ms / "
            f"{window_size} reqs, {error_rate_pct:.2f}% 5xx rate, P95 {p95_ms:.1f}ms."
        )
        if error_rate_pct >= 2.0:
            recommendations.append(
                f"API 5xx 错误率达到 {error_rate_pct:.2f}%（{error_count} 次），请优先排查异常热点路由。"
            )
        if p95_ms >= 500.0:
            recommendations.append(
                f"API P95 延迟偏高（{p95_ms:.1f}ms），建议优化慢查询或将重媒体渲染异步化。"
            )

    pillar = {
        "key": "api_sla",
        "name": "API 性能与错误预算 / API SLA & Error Budget",
        "score": _clamp_score(score),
        "weight": PILLAR_WEIGHTS["api_sla"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "uptime_seconds": snap.get("uptime_seconds", 0.0),
            "total_requests": snap.get("total_requests", 0),
            "window_size": window_size,
            "error_count": error_count,
            "error_rate_pct": error_rate_pct,
            "avg_ms": avg_ms,
            "p50_ms": p50_ms,
            "p95_ms": p95_ms,
            "p99_ms": p99_ms,
        },
    }
    return pillar, recommendations


# --- Pillar 2: Database & Migration Integrity ---


async def _audit_db_integrity(db: AsyncSession, workspace_id: str) -> tuple[dict[str, Any], list[str]]:
    recommendations: list[str] = []
    engine = get_engine()
    dialect = engine.dialect.name
    connected = False
    journal_mode = "n/a"
    foreign_keys_enabled: bool | None = None
    table_counts: dict[str, int] = {}

    try:
        ping = (await db.execute(text("SELECT 1"))).scalar_one_or_none()
        connected = ping == 1

        if dialect == "sqlite":
            jm = (await db.execute(text("PRAGMA journal_mode"))).scalar_one_or_none()
            journal_mode = str(jm or "unknown").lower()
            fk = (await db.execute(text("PRAGMA foreign_keys"))).scalar_one_or_none()
            foreign_keys_enabled = bool(fk == 1)

        scoped_models: list[tuple[str, Any]] = [
            ("sources", Source),
            ("event_clusters", EventCluster),
            ("signals", Signal),
            ("master_contents", MasterContent),
            ("content_variants", ContentVariant),
            ("accounts", Account),
            ("publish_jobs", PublishJob),
            ("compliance_rules", ComplianceRule),
            ("creative_templates", CreativeTemplate),
            ("campaign_runs", CampaignRun),
            ("viral_analysis_records", ViralAnalysisRecord),
            ("audit_logs", AuditLog),
        ]
        table_counts["workspaces"] = int(
            (await db.execute(select(func.count(Workspace.id)))).scalar_one() or 0
        )
        table_counts["users"] = int(
            (await db.execute(select(func.count(User.id)).where(User.workspace_id == workspace_id))).scalar_one()
            or 0
        )
        for label, model in scoped_models:
            cnt = (
                await db.execute(select(func.count(model.id)).where(model.workspace_id == workspace_id))
            ).scalar_one()
            table_counts[label] = int(cnt or 0)
    except Exception as exc:
        pillar = {
            "key": "db_integrity",
            "name": "数据库与迁移完整性 / Database Integrity",
            "score": 0.0,
            "weight": PILLAR_WEIGHTS["db_integrity"],
            "status": "critical",
            "summary": f"数据库连接或结构校验失败：{exc} / DB health check failed.",
            "metrics": {
                "connected": False,
                "dialect": dialect,
                "journal_mode": journal_mode,
                "table_counts": table_counts,
                "error": str(exc),
            },
        }
        recommendations.append("数据库连通性或核心表迁移异常，请立即检查 OMNI_DATABASE_URL 与建表状态。")
        return pillar, recommendations

    score = 100.0
    if not connected:
        score = 0.0
    if dialect == "sqlite":
        if journal_mode != "wal":
            score -= 15.0
            recommendations.append(
                f"SQLite 当前日志模式为 {journal_mode}，建议启用 WAL 模式以提升并发读写吞吐。"
            )
        if foreign_keys_enabled is False:
            score -= 10.0
            recommendations.append("SQLite PRAGMA foreign_keys 未开启，建议启用外键约束保护数据一致性。")
    if table_counts.get("compliance_rules", 0) == 0:
        score -= 8.0
        recommendations.append("工作区合规词库为空，建议执行一键自愈 `ensure_compliance_rules`。")

    score = _clamp_score(score)
    mode_desc = f"WAL={journal_mode}" if dialect == "sqlite" else f"engine={dialect}"
    total_rows = sum(table_counts.values())
    summary = (
        f"数据库连通正常（{dialect}, {mode_desc}），核心表累计 {total_rows} 条记录 / "
        f"DB connected ({dialect}, {mode_desc}), {total_rows} core rows verified."
    )

    pillar = {
        "key": "db_integrity",
        "name": "数据库与迁移完整性 / Database Integrity",
        "score": score,
        "weight": PILLAR_WEIGHTS["db_integrity"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "connected": connected,
            "dialect": dialect,
            "journal_mode": journal_mode,
            "wal_enabled": journal_mode == "wal" if dialect == "sqlite" else None,
            "foreign_keys_enabled": foreign_keys_enabled,
            "core_table_count": len(table_counts),
            "total_rows": total_rows,
            "table_counts": table_counts,
        },
    }
    return pillar, recommendations


# --- Pillar 3: Media Pipeline & Storage Health ---


def _audit_media_pipeline() -> tuple[dict[str, Any], list[str]]:
    recommendations: list[str] = []
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    storage_root = _resolve_storage_root()
    storage_writable = _probe_directory_writable(storage_root)
    file_count, total_bytes = _measure_directory(storage_root)
    total_mb = round(total_bytes / (1024 * 1024), 2)

    cache_files, cache_bytes = _measure_directory(TEMP_CACHE_DIR)
    cache_mb = round(cache_bytes / (1024 * 1024), 2)

    score = 100.0
    if not storage_writable:
        score -= 45.0
        recommendations.append(f"媒体存储目录不可写（{storage_root}），请检查磁盘挂载与写权限。")
    if not ffmpeg_path:
        score -= 20.0
        recommendations.append("未检测到 `ffmpeg` 可执行文件，短视频合成与音视频混流能力将受限。")
    if not ffprobe_path:
        score -= 10.0
        recommendations.append("未检测到 `ffprobe` 可执行文件，媒体元信息探测将降级。")
    if total_mb > 5000.0:
        score -= 10.0
        recommendations.append(f"本地媒体目录已占用 {total_mb:.1f} MB，建议定期归档至 S3/MinIO 对象存储。")
    if cache_mb > 512.0:
        score -= 5.0
        recommendations.append(f"临时缓存目录占用 {cache_mb:.1f} MB，建议运行自愈 `clean_temp_cache`。")

    score = _clamp_score(score)
    ff_status = "就绪" if (ffmpeg_path and ffprobe_path) else "部分缺失"
    summary = (
        f"FFmpeg/FFprobe {ff_status}，存储目录{'可写' if storage_writable else '异常'}（{file_count} 文件 / {total_mb:.2f} MB） / "
        f"ffmpeg={'ok' if ffmpeg_path else 'missing'}, ffprobe={'ok' if ffprobe_path else 'missing'}, "
        f"storage={'writable' if storage_writable else 'readonly'} ({file_count} files, {total_mb:.2f} MB)."
    )

    pillar = {
        "key": "media_pipeline",
        "name": "媒体渲染与存储健康 / Media Pipeline & Storage",
        "score": score,
        "weight": PILLAR_WEIGHTS["media_pipeline"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "ffmpeg_available": bool(ffmpeg_path),
            "ffmpeg_path": ffmpeg_path or "",
            "ffprobe_available": bool(ffprobe_path),
            "ffprobe_path": ffprobe_path or "",
            "storage_backend": get_settings().storage_backend,
            "storage_root": str(storage_root),
            "storage_writable": storage_writable,
            "storage_file_count": file_count,
            "storage_total_bytes": total_bytes,
            "storage_total_mb": total_mb,
            "temp_cache_files": cache_files,
            "temp_cache_mb": cache_mb,
        },
    }
    return pillar, recommendations


# --- Pillar 4: Security Hygiene & Account Anti-Association ---


async def _audit_security_hygiene(db: AsyncSession, workspace_id: str) -> tuple[dict[str, Any], list[str]]:
    recommendations: list[str] = []
    settings = get_settings()
    now = utcnow()

    aes_initialized = False
    aes_roundtrip_ok = False
    try:
        key_bytes = settings.resolved_aes_key()
        aes_initialized = isinstance(key_bytes, (bytes, bytearray)) and len(key_bytes) == 32
        if aes_initialized:
            probe = f"omni_aes_probe_{uuid.uuid4().hex[:8]}"
            encrypted = encrypt_secret(probe)
            aes_roundtrip_ok = encrypted.startswith("enc:v1:") and decrypt_secret(encrypted) == probe
    except Exception:
        aes_initialized = False
        aes_roundtrip_ok = False

    fp_report = await audit_account_fingerprint_health(db, workspace_id)

    acc_res = await db.execute(select(Account).where(Account.workspace_id == workspace_id))
    accounts = list(acc_res.scalars().all())
    expiring_sessions = 0
    expired_sessions = 0
    risk_locked_accounts = 0

    for acc in accounts:
        if acc.risk_locked or acc.session_status == "risk_locked":
            risk_locked_accounts += 1
        if acc.session_status == "expired":
            expired_sessions += 1
        elif acc.session_status == "expiring":
            expiring_sessions += 1
        elif acc.session_expires_at is not None:
            exp_utc = _ensure_utc(acc.session_expires_at)
            if exp_utc <= now:
                expired_sessions += 1
            elif exp_utc <= now + timedelta(hours=48):
                expiring_sessions += 1

    score = float(fp_report.get("score", 100.0))
    if not (aes_initialized and aes_roundtrip_ok):
        score -= 40.0
        recommendations.append("AES-256-GCM 主密钥初始化或加解密自检失败，请检查 OMNI_MASTER_ENCRYPTION_KEY。")
    if settings.is_production and settings.dev_auto_login:
        score -= 25.0
        recommendations.append("生产环境仍开启 OMNI_DEV_AUTO_LOGIN=true，请立即关闭以防未授权访问。")
    if fp_report.get("critical_count", 0) > 0:
        recommendations.append(
            f"检测到 {fp_report['critical_count']} 处同平台账号指纹碰撞（代理/CDP/ADB），请立即分配独立环境隔离。"
        )
    elif fp_report.get("warn_count", 0) > 0:
        recommendations.append(
            f"检测到 {fp_report['warn_count']} 处跨平台账号环境复用，建议为主力账号配置独立出口。"
        )
    if expired_sessions > 0:
        score -= min(20.0, expired_sessions * 10.0)
        recommendations.append(f"有 {expired_sessions} 个账号登录态已过期，请尽快续期 Cookie/会话。")
    if expiring_sessions > 0:
        score -= min(10.0, expiring_sessions * 5.0)
        recommendations.append(f"有 {expiring_sessions} 个账号会话将在 48 小时内过期，建议提前巡检保活。")
    if risk_locked_accounts > 0:
        score -= min(15.0, risk_locked_accounts * 8.0)
        recommendations.append(f"有 {risk_locked_accounts} 个账号处于风控锁定状态，请进入远程接管解除校验。")

    score = _clamp_score(score)
    summary = (
        f"AES-256-GCM {'正常' if aes_roundtrip_ok else '异常'}，账号防关联评分 {fp_report['score']}/100"
        f"（冲突 {fp_report['conflict_count']}，过期/将过期会话 {expired_sessions + expiring_sessions}） / "
        f"AES-GCM={'ok' if aes_roundtrip_ok else 'failed'}, fingerprint={fp_report['score']}/100, "
        f"conflicts={fp_report['conflict_count']}, expiring_or_expired={expired_sessions + expiring_sessions}."
    )

    pillar = {
        "key": "security_hygiene",
        "name": "安全加密与账号防关联 / Security & Anti-Association",
        "score": score,
        "weight": PILLAR_WEIGHTS["security_hygiene"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "aes_key_initialized": aes_initialized,
            "aes_roundtrip_ok": aes_roundtrip_ok,
            "is_production": settings.is_production,
            "dev_auto_login": settings.dev_auto_login,
            "total_accounts": fp_report["total_accounts"],
            "fingerprint_score": fp_report["score"],
            "fingerprint_conflicts": fp_report["conflict_count"],
            "fingerprint_critical": fp_report["critical_count"],
            "fingerprint_warn": fp_report["warn_count"],
            "expiring_sessions": expiring_sessions,
            "expired_sessions": expired_sessions,
            "risk_locked_accounts": risk_locked_accounts,
        },
    }
    return pillar, recommendations


# --- Pillar 5: Content Quality & Compliance Pass Rate ---


async def _audit_content_quality(db: AsyncSession, workspace_id: str) -> tuple[dict[str, Any], list[str]]:
    recommendations: list[str] = []

    rule_count = int(
        (
            await db.execute(
                select(func.count(ComplianceRule.id)).where(
                    ComplianceRule.workspace_id == workspace_id,
                    ComplianceRule.enabled.is_(True),
                )
            )
        ).scalar_one()
        or 0
    )

    v_res = await db.execute(
        select(ContentVariant)
        .where(ContentVariant.workspace_id == workspace_id)
        .order_by(desc(ContentVariant.created_at))
    )
    variants = list(v_res.scalars().all())
    total_variants = len(variants)

    if total_variants == 0:
        score = 88.0 if rule_count > 0 else 80.0
        if rule_count == 0:
            recommendations.append("尚未初始化默认合规拦截规则，建议执行自愈 `ensure_compliance_rules`。")
        summary = (
            f"暂无内容变体待评估，已启用 {rule_count} 条合规守卫规则 / "
            f"No variants yet; {rule_count} active compliance rules configured."
        )
        pillar = {
            "key": "content_quality",
            "name": "内容质检与合规通过率 / Content Quality & Compliance",
            "score": score,
            "weight": PILLAR_WEIGHTS["content_quality"],
            "status": _score_to_status(score),
            "summary": summary,
            "metrics": {
                "total_variants": 0,
                "evaluated_variants": 0,
                "avg_quality_score": 0.0,
                "compliance_passed_count": 0,
                "compliance_blocked_count": 0,
                "compliance_pass_rate_pct": 100.0,
                "active_compliance_rules": rule_count,
            },
        }
        return pillar, recommendations

    sample = variants[:50]
    avg_quality_score = round(
        sum(float(v.quality_score or 0.0) for v in variants) / total_variants, 1
    )

    passed_count = 0
    blocked_count = 0
    for variant in sample:
        stored = variant.compliance_report_json
        if isinstance(stored, dict) and "passed" in stored:
            passed = bool(stored["passed"])
        elif rule_count > 0:
            scan = await scan_text_compliance(
                db,
                workspace_id,
                f"{variant.title or ''}\n{variant.body or ''}",
                platform=variant.platform or "xiaohongshu",
                auto_fix=False,
            )
            passed = bool(scan.get("passed", True))
        else:
            passed = _in_memory_default_compliance_passed(
                f"{variant.title or ''}\n{variant.body or ''}",
                variant.platform or "xiaohongshu",
            )
        if passed:
            passed_count += 1
        else:
            blocked_count += 1

    evaluated = len(sample)
    compliance_pass_rate_pct = round((passed_count / evaluated) * 100.0, 1) if evaluated else 100.0
    score = _clamp_score(avg_quality_score * 0.55 + compliance_pass_rate_pct * 0.45)

    if avg_quality_score < 80.0:
        recommendations.append(
            f"内容变体平均质量分为 {avg_quality_score:.1f}，建议调高流水线 `quality_threshold` 或优化提示词。"
        )
    if compliance_pass_rate_pct < 95.0:
        recommendations.append(
            f"合规通过率为 {compliance_pass_rate_pct:.1f}%（{blocked_count} 条触发拦截词），请使用合规卫士一键替换。"
        )
    if rule_count == 0:
        recommendations.append("工作区未持久化合规规则，建议运行自愈 `ensure_compliance_rules`。")

    summary = (
        f"共 {total_variants} 条内容变体，均分 {avg_quality_score:.1f}，合规通过率 {compliance_pass_rate_pct:.1f}% / "
        f"{total_variants} variants, avg quality {avg_quality_score:.1f}, compliance pass {compliance_pass_rate_pct:.1f}%."
    )

    pillar = {
        "key": "content_quality",
        "name": "内容质检与合规通过率 / Content Quality & Compliance",
        "score": score,
        "weight": PILLAR_WEIGHTS["content_quality"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "total_variants": total_variants,
            "evaluated_variants": evaluated,
            "avg_quality_score": avg_quality_score,
            "compliance_passed_count": passed_count,
            "compliance_blocked_count": blocked_count,
            "compliance_pass_rate_pct": compliance_pass_rate_pct,
            "active_compliance_rules": rule_count,
        },
    }
    return pillar, recommendations


# --- Pillar 6: Automation Engine & Self-Healing Posture ---


async def _audit_automation_health(db: AsyncSession, workspace_id: str) -> tuple[dict[str, Any], list[str]]:
    recommendations: list[str] = []
    now = utcnow()
    cutoff = now - STUCK_JOB_THRESHOLD

    runner_status = background_runner.status()
    scheduler_running = bool(runner_status.get("running", False))
    scheduled_job_count = len(runner_status.get("jobs", []))

    online_executors = event_bus.list_online_executors(workspace_id)
    online_executors_count = len(online_executors)
    registered_executors_count = int(
        (
            await db.execute(
                select(func.count(ExecutorNode.id)).where(
                    ExecutorNode.workspace_id == workspace_id,
                    ExecutorNode.is_revoked.is_(False),
                )
            )
        ).scalar_one()
        or 0
    )

    j_res = await db.execute(select(PublishJob).where(PublishJob.workspace_id == workspace_id))
    jobs = list(j_res.scalars().all())
    total_jobs = len(jobs)
    running_jobs = 0
    queued_jobs = 0
    published_jobs = 0
    failed_jobs = 0
    risk_paused_jobs = 0
    stuck_job_ids: list[str] = []

    for job in jobs:
        st = (job.status or "").lower()
        if st == "running":
            running_jobs += 1
            ref_ts = _ensure_utc(job.updated_at or job.created_at)
            if ref_ts < cutoff:
                stuck_job_ids.append(job.id)
        elif st in {"queued", "pending"}:
            queued_jobs += 1
        elif st in {"published", "draft_saved"}:
            published_jobs += 1
        elif st == "failed":
            failed_jobs += 1
        elif st == "risk_paused":
            risk_paused_jobs += 1

    score = 100.0
    if stuck_job_ids:
        score -= min(40.0, len(stuck_job_ids) * 20.0)
        recommendations.append(
            f"发现 {len(stuck_job_ids)} 个卡死超过 30 分钟的运行中发布任务，请立即执行自愈 `unlock_stuck_jobs`。"
        )
    if failed_jobs > 0:
        score -= min(25.0, failed_jobs * 5.0)
        recommendations.append(f"存在 {failed_jobs} 个失败发布任务，建议排查驱动回退日志或重新入队。")
    if risk_paused_jobs > 0:
        score -= min(15.0, risk_paused_jobs * 5.0)
        recommendations.append(f"有 {risk_paused_jobs} 个发布任务因风控暂停，需人工接管处理。")
    if not scheduler_running:
        if get_settings().enable_scheduler:
            score -= 15.0
            recommendations.append("后台调度引擎未运行（enable_scheduler=true），请检查 lifespan 初始化状态。")
        else:
            score -= 5.0

    score = _clamp_score(score)
    summary = (
        f"调度器{'运行中' if scheduler_running else '未启动'}，在线执行节点 {online_executors_count}/{registered_executors_count}，"
        f"卡死任务 {len(stuck_job_ids)}，失败任务 {failed_jobs} / "
        f"scheduler={'up' if scheduler_running else 'idle'}, online_executors={online_executors_count}, "
        f"stuck_jobs={len(stuck_job_ids)}, failed_jobs={failed_jobs}."
    )

    pillar = {
        "key": "automation_health",
        "name": "调度引擎与任务自愈态势 / Automation & Self-Healing",
        "score": score,
        "weight": PILLAR_WEIGHTS["automation_health"],
        "status": _score_to_status(score),
        "summary": summary,
        "metrics": {
            "scheduler_running": scheduler_running,
            "scheduled_cron_jobs": scheduled_job_count,
            "scheduler_stats": runner_status.get("stats", {}),
            "online_executors_count": online_executors_count,
            "registered_executors_count": registered_executors_count,
            "total_publish_jobs": total_jobs,
            "queued_jobs": queued_jobs,
            "running_jobs": running_jobs,
            "published_jobs": published_jobs,
            "failed_jobs": failed_jobs,
            "risk_paused_jobs": risk_paused_jobs,
            "stuck_jobs_count": len(stuck_job_ids),
            "stuck_job_ids": stuck_job_ids,
        },
    }
    return pillar, recommendations


# --- Public Diagnostic Orchestrator ---


async def run_quality_diagnostics(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    """Execute full 6-pillar quality diagnostics and return weighted overall score & grade."""
    now = utcnow()
    recommendations: list[str] = []

    p_api, r_api = _audit_api_sla()
    p_db, r_db = await _audit_db_integrity(db, workspace_id)
    p_media, r_media = _audit_media_pipeline()
    p_sec, r_sec = await _audit_security_hygiene(db, workspace_id)
    p_content, r_content = await _audit_content_quality(db, workspace_id)
    p_auto, r_auto = await _audit_automation_health(db, workspace_id)

    pillars = [p_api, p_db, p_media, p_sec, p_content, p_auto]
    for rec_list in (r_api, r_db, r_media, r_sec, r_content, r_auto):
        recommendations.extend(rec_list)

    weighted_total = sum(p["score"] * p["weight"] for p in pillars)
    total_weight = sum(p["weight"] for p in pillars) or 1.0
    overall_score = _clamp_score(weighted_total / total_weight)
    grade = _score_to_grade(overall_score)

    return {
        "workspace_id": workspace_id,
        "overall_score": overall_score,
        "grade": grade,
        "status": _score_to_status(overall_score),
        "pillars": pillars,
        "pillars_by_key": {p["key"]: p for p in pillars},
        "recommendations": recommendations,
        "checked_at": now.isoformat(),
    }


# --- Self-Healing Repair Engine ---


async def _repair_unlock_stuck_jobs(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    now = utcnow()
    cutoff = now - STUCK_JOB_THRESHOLD
    res = await db.execute(
        select(PublishJob).where(
            PublishJob.workspace_id == workspace_id,
            PublishJob.status == "running",
        )
    )
    running_jobs = list(res.scalars().all())
    recovered_ids: list[str] = []
    note = f"[self-repair {now.isoformat()}] Unlocked stuck running job (stale > 30m) and re-queued."

    for job in running_jobs:
        ref_ts = _ensure_utc(job.updated_at or job.created_at)
        if ref_ts < cutoff:
            job.status = "queued"
            job.error_message = f"{job.error_message}\n{note}".strip() if job.error_message else note
            job.updated_at = now
            recovered_ids.append(job.id)

    if recovered_ids:
        await db.flush()

    return {
        "action": "unlock_stuck_jobs",
        "status": "completed",
        "fixed_count": len(recovered_ids),
        "recovered_job_ids": recovered_ids,
    }


def _repair_clean_temp_cache(cache_dir: Path | None = None) -> dict[str, Any]:
    target = (cache_dir or TEMP_CACHE_DIR).resolve()
    if not target.exists() or not target.is_dir():
        return {
            "action": "clean_temp_cache",
            "status": "completed",
            "fixed_count": 0,
            "removed_files": 0,
            "reclaimed_bytes": 0,
            "reclaimed_mb": 0.0,
            "cache_dir": str(target),
        }

    now_ts = time.time()
    removed_files = 0
    reclaimed_bytes = 0

    for root_dir, _dirs, files in os.walk(target, followlinks=False):
        for fname in files:
            fpath = Path(root_dir) / fname
            try:
                if fpath.is_symlink():
                    continue
                resolved = fpath.resolve()
                if not str(resolved).startswith(str(target)):
                    continue
                st = fpath.stat()
                is_empty = st.st_size == 0
                is_stale = (now_ts - st.st_mtime) > CACHE_STALE_SECONDS
                if is_empty or is_stale:
                    size = st.st_size
                    fpath.unlink()
                    removed_files += 1
                    reclaimed_bytes += size
            except OSError:
                continue

    return {
        "action": "clean_temp_cache",
        "status": "completed",
        "fixed_count": removed_files,
        "removed_files": removed_files,
        "reclaimed_bytes": reclaimed_bytes,
        "reclaimed_mb": round(reclaimed_bytes / (1024 * 1024), 4),
        "cache_dir": str(target),
    }


async def _repair_ensure_compliance_rules(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    created = await ensure_default_compliance_rules(db, workspace_id)
    total_rules = int(
        (
            await db.execute(
                select(func.count(ComplianceRule.id)).where(ComplianceRule.workspace_id == workspace_id)
            )
        ).scalar_one()
        or 0
    )
    return {
        "action": "ensure_compliance_rules",
        "status": "completed",
        "fixed_count": len(created),
        "created_count": len(created),
        "total_rules": total_rules,
    }


async def _repair_ensure_builtin_templates(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    ensure_fn = None
    for mod_path in _TEMPLATE_SERVICE_CANDIDATES:
        try:
            mod = importlib.import_module(mod_path, package=__package__)
        except ImportError:
            continue
        candidate = getattr(mod, "ensure_builtin_templates", None)
        if callable(candidate):
            ensure_fn = candidate
            break

    if ensure_fn is None:
        return {
            "action": "ensure_builtin_templates",
            "status": "skipped_not_installed",
            "fixed_count": 0,
            "created_count": 0,
            "detail": "Builtin template service is not installed in this deployment.",
        }

    result = ensure_fn(db, workspace_id)
    if inspect.isawaitable(result):
        result = await result

    created_count = len(result) if isinstance(result, (list, tuple, set)) else int(result or 0)
    return {
        "action": "ensure_builtin_templates",
        "status": "completed",
        "fixed_count": created_count,
        "created_count": created_count,
    }


async def run_self_repair(
    db: AsyncSession,
    workspace_id: str,
    *,
    actions: list[str] | None = None,
    actor_name: str = "admin",
    actor_user_id: str | None = None,
) -> dict[str, Any]:
    """Execute requested self-healing repair actions and record a single AuditLog trail."""
    now = utcnow()
    requested = list(actions) if actions is not None and len(actions) > 0 else list(DEFAULT_REPAIR_ACTIONS)

    results: list[dict[str, Any]] = []
    for action_name in requested:
        clean_action = (action_name or "").strip()
        if clean_action == "unlock_stuck_jobs":
            results.append(await _repair_unlock_stuck_jobs(db, workspace_id))
        elif clean_action == "clean_temp_cache":
            results.append(_repair_clean_temp_cache())
        elif clean_action == "ensure_compliance_rules":
            results.append(await _repair_ensure_compliance_rules(db, workspace_id))
        elif clean_action == "ensure_builtin_templates":
            results.append(await _repair_ensure_builtin_templates(db, workspace_id))
        else:
            results.append(
                {
                    "action": clean_action,
                    "status": "unknown_action",
                    "fixed_count": 0,
                }
            )

    total_fixed = sum(int(r.get("fixed_count", 0)) for r in results)

    audit = await log_audit_event(
        db,
        workspace_id,
        actor_user_id=actor_user_id,
        actor_name=actor_name or "admin",
        action="quality.self_repair",
        resource_type="workspace",
        resource_id=workspace_id,
        diff_json={
            "requested_actions": requested,
            "results": results,
            "total_fixed": total_fixed,
        },
    )

    return {
        "workspace_id": workspace_id,
        "actor_name": audit.actor_name,
        "actions_executed": requested,
        "results": results,
        "results_by_action": {r["action"]: r for r in results},
        "total_fixed": total_fixed,
        "audit_id": audit.id,
        "executed_at": now.isoformat(),
    }
