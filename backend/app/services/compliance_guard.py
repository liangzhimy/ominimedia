"""Compliance Guard (China Advertising Law & Platform Ban Lexicon) + Account Fingerprint Health Auditor."""
from __future__ import annotations

import html
import re
from collections import defaultdict
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Account, ComplianceRule

# Built-in China Advertising Law extreme words & Xiaohongshu/Douyin platform ban rules
DEFAULT_COMPLIANCE_RULES: list[dict[str, str]] = [
    # China Advertising Law extreme words (category = ad_law)
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "最第一",
        "severity": "block",
        "replacement_hint": "行业领先",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "国家级",
        "severity": "block",
        "replacement_hint": "权威认可",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "全网第一",
        "severity": "block",
        "replacement_hint": "高口碑优选",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "100%有效",
        "severity": "block",
        "replacement_hint": "实测效果显著",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "绝对",
        "severity": "warn",
        "replacement_hint": "相对更",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "唯一",
        "severity": "warn",
        "replacement_hint": "少见的",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "史上最",
        "severity": "block",
        "replacement_hint": "近期高关注",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "顶级",
        "severity": "warn",
        "replacement_hint": "高阶",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "保证赚钱",
        "severity": "block",
        "replacement_hint": "辅助提升商业效率",
    },
    {
        "platform": "all",
        "category": "ad_law",
        "pattern": "包治百病",
        "severity": "block",
        "replacement_hint": "辅助改善日常体验",
    },
    # Xiaohongshu / Douyin platform bans (category = platform_ban)
    {
        "platform": "xiaohongshu,douyin",
        "category": "platform_ban",
        "pattern": "加微信",
        "severity": "block",
        "replacement_hint": "评论区交流",
    },
    {
        "platform": "xiaohongshu,douyin",
        "category": "platform_ban",
        "pattern": "私信领钱",
        "severity": "block",
        "replacement_hint": "关注获取公开资料",
    },
    {
        "platform": "xiaohongshu,douyin",
        "category": "platform_ban",
        "pattern": "站外引流",
        "severity": "block",
        "replacement_hint": "站内合集查看",
    },
    {
        "platform": "xiaohongshu,douyin",
        "category": "platform_ban",
        "pattern": "点击左下角免费领",
        "severity": "block",
        "replacement_hint": "查看主页置顶笔记了解详情",
    },
    {
        "platform": "xiaohongshu,douyin",
        "category": "platform_ban",
        "pattern": "刷单",
        "severity": "block",
        "replacement_hint": "自然增长优化",
    },
]

FINGERPRINT_FIELDS: tuple[tuple[str, str], ...] = (
    ("proxy_url", "代理出口 IP / Proxy URL"),
    ("cdp_endpoint", "指纹浏览器 CDP 端口"),
    ("adb_device_id", "真机/模拟器 ADB 设备号"),
    ("chrome_profile", "Chrome 配置文件 Profile"),
)


def serialize_compliance_rule(rule: ComplianceRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "workspace_id": rule.workspace_id,
        "platform": rule.platform,
        "category": rule.category,
        "pattern": rule.pattern,
        "severity": rule.severity,
        "replacement_hint": rule.replacement_hint,
        "enabled": rule.enabled,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


def _platform_matches(rule_platform: str, target_platform: str) -> bool:
    rp = (rule_platform or "all").strip().lower()
    tp = (target_platform or "all").strip().lower()
    if rp == "all" or tp == "all":
        return True
    parts = [p.strip() for p in rp.split(",") if p.strip()]
    return "all" in parts or tp in parts


async def ensure_default_compliance_rules(
    db: AsyncSession,
    workspace_id: str,
) -> list[ComplianceRule]:
    """Idempotently seed default China Ad Law & platform ban rules if workspace has none."""
    existing = await db.execute(
        select(ComplianceRule.id).where(ComplianceRule.workspace_id == workspace_id).limit(1)
    )
    if existing.scalar_one_or_none() is not None:
        return []

    created: list[ComplianceRule] = []
    for item in DEFAULT_COMPLIANCE_RULES:
        rule = ComplianceRule(
            workspace_id=workspace_id,
            platform=item["platform"],
            category=item["category"],
            pattern=item["pattern"],
            severity=item["severity"],
            replacement_hint=item["replacement_hint"],
            enabled=True,
        )
        db.add(rule)
        created.append(rule)
    await db.flush()
    return created


async def list_compliance_rules(
    db: AsyncSession,
    workspace_id: str,
    *,
    platform: str | None = None,
) -> list[ComplianceRule]:
    await ensure_default_compliance_rules(db, workspace_id)
    res = await db.execute(
        select(ComplianceRule)
        .where(ComplianceRule.workspace_id == workspace_id)
        .order_by(desc(ComplianceRule.created_at))
    )
    rules = list(res.scalars().all())
    if platform:
        rules = [r for r in rules if _platform_matches(r.platform, platform)]
    return rules


async def create_compliance_rule(
    db: AsyncSession,
    workspace_id: str,
    *,
    platform: str = "all",
    category: str = "ad_law",
    pattern: str,
    severity: str = "warn",
    replacement_hint: str = "",
    enabled: bool = True,
) -> ComplianceRule:
    await ensure_default_compliance_rules(db, workspace_id)
    sev = severity.strip().lower() if severity else "warn"
    if sev not in {"block", "warn"}:
        sev = "warn"
    rule = ComplianceRule(
        workspace_id=workspace_id,
        platform=(platform or "all").strip().lower(),
        category=(category or "ad_law").strip().lower(),
        pattern=pattern.strip(),
        severity=sev,
        replacement_hint=(replacement_hint or "").strip(),
        enabled=enabled,
    )
    db.add(rule)
    await db.flush()
    return rule


async def delete_compliance_rule(db: AsyncSession, workspace_id: str, rule_id: str) -> bool:
    rule = await db.get(ComplianceRule, rule_id)
    if not rule or rule.workspace_id != workspace_id:
        return False
    await db.delete(rule)
    await db.flush()
    return True


def _compile_rule_pattern(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error:
        return re.compile(re.escape(pattern), re.IGNORECASE)


async def scan_text_compliance(
    db: AsyncSession,
    workspace_id: str,
    text: str,
    *,
    platform: str = "xiaohongshu",
    auto_fix: bool = False,
) -> dict[str, Any]:
    """Run character-level compliance scan across enabled rules matching platform or 'all'."""
    await ensure_default_compliance_rules(db, workspace_id)
    res = await db.execute(
        select(ComplianceRule).where(
            ComplianceRule.workspace_id == workspace_id,
            ComplianceRule.enabled.is_(True),
        )
    )
    rules = [r for r in res.scalars().all() if _platform_matches(r.platform, platform)]

    source_text = text or ""
    raw_candidates: list[dict[str, Any]] = []

    for rule in rules:
        pat = (rule.pattern or "").strip()
        if not pat:
            continue
        regex = _compile_rule_pattern(pat)
        for m in regex.finditer(source_text):
            start, end = m.span()
            if end <= start:
                continue
            raw_candidates.append(
                {
                    "start": start,
                    "end": end,
                    "matched_text": source_text[start:end],
                    "pattern": rule.pattern,
                    "category": rule.category,
                    "severity": rule.severity if rule.severity in {"block", "warn"} else "warn",
                    "replacement_hint": rule.replacement_hint or "",
                }
            )

    # Sort deterministically: earliest start first, then block before warn, then longest span first
    raw_candidates.sort(
        key=lambda item: (
            item["start"],
            0 if item["severity"] == "block" else 1,
            -(item["end"] - item["start"]),
            item["pattern"],
        )
    )

    # De-overlap spans while preserving start order
    spans: list[dict[str, Any]] = []
    last_end = 0
    for cand in raw_candidates:
        if cand["start"] >= last_end:
            spans.append(cand)
            last_end = cand["end"]

    # Build escaped highlighted HTML & safely replaced fixed_text in a single forward pass
    html_parts: list[str] = []
    fixed_parts: list[str] = []
    cursor = 0
    for span in spans:
        s, e = span["start"], span["end"]
        if s > cursor:
            plain = source_text[cursor:s]
            html_parts.append(html.escape(plain))
            fixed_parts.append(plain)

        sev = span["severity"]
        css_cls = "compliance-mark-block" if sev == "block" else "compliance-mark-warn"
        escaped_match = html.escape(span["matched_text"])
        escaped_hint = html.escape(span["replacement_hint"], quote=True)
        escaped_cat = html.escape(span["category"], quote=True)
        html_parts.append(
            f'<mark class="{css_cls}" data-category="{escaped_cat}" '
            f'data-replacement="{escaped_hint}">{escaped_match}</mark>'
        )
        fixed_parts.append(span["replacement_hint"] if span["replacement_hint"] else "")
        cursor = e

    if cursor < len(source_text):
        tail = source_text[cursor:]
        html_parts.append(html.escape(tail))
        fixed_parts.append(tail)

    highlighted_html = "".join(html_parts)
    fixed_text = "".join(fixed_parts)

    block_count = sum(1 for sp in spans if sp["severity"] == "block")
    warn_count = sum(1 for sp in spans if sp["severity"] == "warn")
    if block_count > 0:
        risk_level = "blocked"
    elif warn_count > 0:
        risk_level = "warn"
    else:
        risk_level = "clean"

    passed = block_count == 0
    return {
        "platform": platform,
        "auto_fix": auto_fix,
        "original_text": source_text,
        "text": fixed_text if auto_fix else source_text,
        "fixed_text": fixed_text,
        "highlighted_html": highlighted_html,
        "spans": spans,
        "matches": spans,
        "block_count": block_count,
        "warn_count": warn_count,
        "risk_level": risk_level,
        "passed": passed,
    }


async def audit_account_fingerprint_health(
    db: AsyncSession,
    workspace_id: str,
) -> dict[str, Any]:
    """Audit Account matrix for shared proxy/CDP/ADB/Chrome profile fingerprint collisions."""
    res = await db.execute(
        select(Account).where(Account.workspace_id == workspace_id).order_by(Account.platform, Account.handle)
    )
    accounts = list(res.scalars().all())

    # Group accounts by (field_name, normalized_non_empty_value)
    buckets: dict[tuple[str, str], list[Account]] = defaultdict(list)
    for acc in accounts:
        for field_name, _label in FINGERPRINT_FIELDS:
            val = (getattr(acc, field_name, "") or "").strip()
            if val:
                buckets[(field_name, val)].append(acc)

    field_labels = dict(FINGERPRINT_FIELDS)
    conflicts: list[dict[str, Any]] = []
    account_severity: dict[str, str] = {}  # account_id -> "critical" | "warn"
    account_conflicts: dict[str, list[str]] = defaultdict(list)

    for (field_name, val), group in sorted(buckets.items()):
        if len(group) < 2:
            continue
        platforms = [a.platform for a in group]
        unique_platforms = sorted(set(platforms))
        same_platform_collision = len(unique_platforms) < len(group)
        severity = "critical" if same_platform_collision else "warn"

        recommendation = (
            f"同平台多账号共享 {field_labels[field_name]}（{val}），极易触发平台关联风控，请立即分配独立环境隔离。"
            if same_platform_collision
            else f"跨平台账号复用 {field_labels[field_name]}（{val}），建议高权重主号绑定独立出口与指纹隔离。"
        )
        conflict_entry = {
            "field": field_name,
            "field_label": field_labels[field_name],
            "value": val,
            "severity": severity,
            "same_platform_collision": same_platform_collision,
            "platforms": unique_platforms,
            "account_ids": [a.id for a in group],
            "handles": [a.handle for a in group],
            "recommendation": recommendation,
        }
        conflicts.append(conflict_entry)

        for acc in group:
            prev = account_severity.get(acc.id)
            if severity == "critical" or prev is None:
                account_severity[acc.id] = severity
            account_conflicts[acc.id].append(f"{field_name}:{val} ({severity})")

    # Sort critical conflicts first
    conflicts.sort(key=lambda c: (0 if c["severity"] == "critical" else 1, c["field"], c["value"]))

    account_reports: list[dict[str, Any]] = []
    healthy_count = 0
    for acc in accounts:
        sev = account_severity.get(acc.id)
        if sev is None:
            health_status = "healthy"
            healthy_count += 1
        else:
            health_status = sev
        account_reports.append(
            {
                "id": acc.id,
                "platform": acc.platform,
                "handle": acc.handle,
                "display_name": acc.display_name,
                "proxy_url": acc.proxy_url,
                "cdp_endpoint": acc.cdp_endpoint,
                "adb_device_id": acc.adb_device_id,
                "chrome_profile": acc.chrome_profile,
                "session_status": acc.session_status,
                "risk_locked": acc.risk_locked,
                "health_status": health_status,
                "conflicts": account_conflicts.get(acc.id, []),
            }
        )

    critical_count = sum(1 for c in conflicts if c["severity"] == "critical")
    warn_count = sum(1 for c in conflicts if c["severity"] == "warn")
    score = max(0, min(100, 100 - critical_count * 25 - warn_count * 10))

    return {
        "score": score,
        "total_accounts": len(accounts),
        "healthy_count": healthy_count,
        "conflict_count": len(conflicts),
        "critical_count": critical_count,
        "warn_count": warn_count,
        "conflicts": conflicts,
        "accounts": account_reports,
    }
