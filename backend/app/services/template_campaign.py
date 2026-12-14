"""OmniMedia Studio v4.0 — Creative Template Marketplace & One-Click Campaign Orchestrator.

Manages 10 curated cross-platform viral playbooks and executes a traced 5-step
one-click campaign pipeline:
  1. produce_dag       — Frozen Master + concurrent multi-platform DAG production
  2. infographic       — 2x DPR magazine-grade infographic card attachment
  3. compliance_autofix — China Ad Law & platform ban scan + auto-remediation
  4. viral_scoring     — 6-axis quantitative viral potential scoring & persistence
  5. auto_schedule     — Golden-slot PublishJob scheduling spaced >= 40 min apart
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.storage import get_storage
from ..models import (
    Account,
    CampaignRun,
    ContentVariant,
    CreativeTemplate,
    MasterContent,
    PublishJob,
    utcnow,
)
from ..schemas import CampaignLaunchRequest, CreativeTemplateCreateRequest
from .card_renderer import THEMES
from .collab_audit import GOLDEN_SLOTS, log_audit_event
from .compliance_guard import scan_text_compliance
from .content_factory import produce_master_and_variants
from .infographic_renderer import VALID_LAYOUTS, render_infographic_card
from .viral_lab import analyze_viral_potential

V4_THEME_FALLBACK_MAP: dict[str, str] = {
    "coral_sunset": "editorial_warm",
    "azure_prism": "tech_blueprint",
    "emerald_botanical": "data_brief",
}

SHANGHAI_TZ = timezone(timedelta(hours=8))
MIN_SLOT_GAP = timedelta(minutes=45)


def resolve_safe_render_theme(theme: str | None) -> str:
    """Safely map v4 vibrant theme keys to available card_renderer THEMES so rendering never errors."""
    key = (theme or "").strip()
    if key in THEMES:
        return key
    mapped = V4_THEME_FALLBACK_MAP.get(key)
    if mapped and mapped in THEMES:
        return mapped
    return "editorial_warm"


# 10 richly curated cross-platform viral playbooks across 6 core categories
BUILTIN_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "小红书·数据实测对比爆款卡",
        "category": "xiaohongshu_growth",
        "platform": "xiaohongshu",
        "modality": "image_cards",
        "theme": "coral_sunset",
        "hook_formula": "实测 {N} 天！为什么 {Topic} 把效率拉满 {X} 倍？附 3 组真实对比图",
        "structure_json": {
            "platforms": ["xiaohongshu", "douyin"],
            "modalities": ["image_cards", "short_video"],
            "infographic_layout": "comparison_chart",
            "card_count": 4,
            "target_language": "zh",
            "sections": ["首图反差结论", "横向实测对比柱状图", "3步避坑清单", "收藏评论CTA"],
        },
        "prompt_template": (
            "以小红书高收藏数据博主视角拆解 {topic}：首图 24 字内给数字结论，"
            "第 2 页用横向对比指标证明提效倍差，第 3 页给可直接复用的 3 步避坑清单，末尾引导收藏交流。"
        ),
        "sample_metrics_json": {"expected_er": 0.128, "avg_saves": 1840, "turnaround_sec": 19},
    },
    {
        "name": "小红书·保姆级抄作业清单流",
        "category": "xiaohongshu_growth",
        "platform": "xiaohongshu",
        "modality": "image_cards",
        "theme": "emerald_botanical",
        "hook_formula": "别再自己摸索！{Topic} 5 步直接抄作业清单（建议先收藏）",
        "structure_json": {
            "platforms": ["xiaohongshu"],
            "modalities": ["image_cards"],
            "infographic_layout": "timeline_flow",
            "card_count": 5,
            "target_language": "zh",
            "sections": ["痛点共鸣封面", "STEP 1-4 时间轴流程图", "工具参数表", "避坑总结与互动提问"],
        },
        "prompt_template": (
            "面向效率创作者输出 {topic} 极简抄作业清单：去除空泛概念，用 4-5 个明确编号步骤和量化验收标准呈现，"
            "配合时间轴信息图与 4 个精准垂类标签。"
        ),
        "sample_metrics_json": {"expected_er": 0.119, "avg_saves": 2260, "turnaround_sec": 16},
    },
    {
        "name": "抖音·前3秒反常识强节奏口播",
        "category": "douyin_viral",
        "platform": "douyin",
        "modality": "short_video",
        "theme": "azure_prism",
        "hook_formula": "别再用老办法做 {Topic} 了！前 3 秒看懂头部团队如何省下 70% 时间",
        "structure_json": {
            "platforms": ["douyin", "xiaohongshu"],
            "modalities": ["short_video", "image_cards"],
            "infographic_layout": "comparison_chart",
            "card_count": 3,
            "target_language": "zh",
            "sections": ["0-3s 反常识黄金钩子", "4-18s 实测数据对比画面", "19-35s 3步可落地打法", "结尾互动留资"],
        },
        "prompt_template": (
            "编写 35 秒抖音高完播竖屏脚本解读 {topic}：首句 25 字内直接抛反常识结论，"
            "每句控制在 18-30 字强口语节奏，中段插入量化对比数据，结尾设开放问题拉升评论率。"
        ),
        "sample_metrics_json": {"expected_er": 0.142, "avg_saves": 1650, "turnaround_sec": 24},
    },
    {
        "name": "抖音·快讯热点极速抢跑冲刺",
        "category": "douyin_viral",
        "platform": "douyin",
        "modality": "short_video",
        "theme": "coral_sunset",
        "hook_formula": "刚刚刷屏！{Topic} 实测落地，为什么 90% 运营还没意识到变化？",
        "structure_json": {
            "platforms": ["douyin", "bilibili"],
            "modalities": ["short_video", "short_video"],
            "infographic_layout": "hero_overlay",
            "card_count": 3,
            "target_language": "zh",
            "sections": ["突发信源快讯钩子", "3大关键变化提炼", "对普通团队的直接影响", "毛玻璃金句封底"],
        },
        "prompt_template": (
            "针对突发热点 {topic} 生成极速快讯短视频：严格锚定多源事实证据包，前 3 秒点出核心变量，"
            "用 3 个短镜头拆解影响与应对动作，杜绝夸大违禁词。"
        ),
        "sample_metrics_json": {"expected_er": 0.134, "avg_saves": 1290, "turnaround_sec": 15},
    },
    {
        "name": "公众号·硅谷一线深度研报长文",
        "category": "wechat_deep",
        "platform": "wechat_mp",
        "modality": "long_article",
        "theme": "editorial_warm",
        "hook_formula": "深度复盘：拆解 {Topic} 背后的架构跃迁与 3 组关键基准数据",
        "structure_json": {
            "platforms": ["wechat_mp", "xiaohongshu"],
            "modalities": ["long_article", "image_cards"],
            "infographic_layout": "timeline_flow",
            "card_count": 3,
            "target_language": "zh",
            "sections": ["执行摘要 TL;DR", "多源证据交叉核验", "架构演进时间轴", "团队落地ROI测算与参考信源"],
        },
        "prompt_template": (
            "以资深科技商业主笔口吻撰写 {topic} 深度长文：开篇给出核心判断，主体分 3 章层层拆解底层逻辑、"
            "实测数据与商业闭环，文末附完整可溯源信源清单。"
        ),
        "sample_metrics_json": {"expected_er": 0.098, "avg_saves": 1520, "turnaround_sec": 22},
    },
    {
        "name": "公众号·反焦虑方法论与案例拆解",
        "category": "wechat_deep",
        "platform": "wechat_mp",
        "modality": "long_article",
        "theme": "minimal_ink",
        "hook_formula": "我们实测 30 天后发现：{Topic} 真正拉开差距的不是工具，而是这 3 步",
        "structure_json": {
            "platforms": ["wechat_mp", "zhihu"],
            "modalities": ["long_article", "long_article"],
            "infographic_layout": "hero_overlay",
            "card_count": 2,
            "target_language": "zh",
            "sections": ["真实踩坑复盘", "反直觉核心洞察", "可复用 SOP 模板", "金句海报总结"],
        },
        "prompt_template": (
            "用克制、高信息密度笔法复盘 {topic} 30 天实践：讲清前后耗时/质量对比，"
            "提炼 3 条反常识方法论与可执行 SOP，生成毛玻璃金句封面。"
        ),
        "sample_metrics_json": {"expected_er": 0.092, "avg_saves": 1380, "turnaround_sec": 21},
    },
    {
        "name": "X / Twitter·高信噪比英文 Benchmark Thread",
        "category": "global_thread",
        "platform": "x_twitter",
        "modality": "thread",
        "theme": "azure_prism",
        "hook_formula": "We benchmarked {Topic} across 6 live workflows. Exact numbers & architecture (Thread):",
        "structure_json": {
            "platforms": ["x_twitter", "youtube"],
            "modalities": ["thread", "short_video"],
            "infographic_layout": "comparison_chart",
            "card_count": 4,
            "target_language": "en",
            "sections": ["1/ Upfront metric hook", "2/ Architecture shift", "3/ Comparison chart proof", "4/ Open playbook & verified sources"],
        },
        "prompt_template": (
            "Write a crisp 4-6 beat English X thread analyzing {topic}: lead with verified latency/accuracy numbers in 1/, "
            "avoid marketing fluff, cite primary URLs, and close with a bookmark-worthy checklist."
        ),
        "sample_metrics_json": {"expected_er": 0.109, "avg_saves": 1140, "turnaround_sec": 14},
    },
    {
        "name": "X / LinkedIn·创始人实战拆解长帖",
        "category": "global_thread",
        "platform": "x_twitter",
        "modality": "thread",
        "theme": "data_brief",
        "hook_formula": "Why top AI creator teams rebuilt {Topic} in 2026 — 4 hard lessons:",
        "structure_json": {
            "platforms": ["x_twitter", "linkedin"],
            "modalities": ["thread", "thread"],
            "infographic_layout": "timeline_flow",
            "card_count": 3,
            "target_language": "en",
            "sections": ["1/ Contrarian thesis", "2/ 4-stage execution map", "3/ Quantified team impact", "4/ Actionable CTA"],
        },
        "prompt_template": (
            "Craft an operator-grade English thread on {topic} tailored for founders and growth leads: "
            "highlight concrete before/after metrics, 4 clear lessons, and a clean timeline visual."
        ),
        "sample_metrics_json": {"expected_er": 0.104, "avg_saves": 980, "turnaround_sec": 15},
    },
    {
        "name": "出海同源·中英双语全平台首发矩阵",
        "category": "bilingual_launch",
        "platform": "xiaohongshu",
        "modality": "image_cards",
        "theme": "coral_sunset",
        "hook_formula": "新品首发实测：{Topic} 一键打通图文 + 信息图 + 竖屏视频全链路",
        "structure_json": {
            "platforms": ["xiaohongshu", "douyin", "wechat_mp", "x_twitter"],
            "modalities": ["image_cards", "short_video", "long_article", "thread"],
            "infographic_layout": "comparison_chart",
            "card_count": 4,
            "target_language": "zh",
            "sections": ["全平台母本统一主张", "小红书3:4数据对比卡", "抖音高节奏短视频", "公众号深度稿 + X快讯"],
        },
        "prompt_template": (
            "针对产品/版本发布 {topic} 执行四端同源首发：统一事实证据包与核心卖点，"
            "按各平台原生语感与合规规则分别生成高转化封面、脚本与信息图。"
        ),
        "sample_metrics_json": {"expected_er": 0.136, "avg_saves": 2540, "turnaround_sec": 29},
    },
    {
        "name": "硬核评测·横评打分与避坑决策指南",
        "category": "product_review",
        "platform": "bilibili",
        "modality": "image_cards",
        "theme": "emerald_botanical",
        "hook_formula": "花 72 小时横评 {Topic}：5 项实测指标打分，哪套方案最值得用？",
        "structure_json": {
            "platforms": ["xiaohongshu", "bilibili"],
            "modalities": ["image_cards", "short_video"],
            "infographic_layout": "comparison_chart",
            "card_count": 4,
            "target_language": "zh",
            "sections": ["评测样本与测试条件", "量化柱状对比图", "适用人群矩阵", "真实优缺点与选型结论"],
        },
        "prompt_template": (
            "以客观评测视角对比 {topic} 主流方案：明确测试环境与 4 组量化指标，拒绝绝对化广告违禁词，"
            "输出清晰的优缺点与不同预算团队的选型建议。"
        ),
        "sample_metrics_json": {"expected_er": 0.124, "avg_saves": 1960, "turnaround_sec": 23},
    },
]


def serialize_template(tpl: CreativeTemplate) -> dict[str, Any]:
    return {
        "id": tpl.id,
        "workspace_id": tpl.workspace_id,
        "name": tpl.name,
        "category": tpl.category,
        "platform": tpl.platform,
        "modality": tpl.modality,
        "theme": tpl.theme,
        "hook_formula": tpl.hook_formula,
        "structure": dict(tpl.structure_json or {}),
        "prompt_template": tpl.prompt_template,
        "sample_metrics": dict(tpl.sample_metrics_json or {}),
        "is_builtin": bool(tpl.is_builtin),
        "usage_count": int(tpl.usage_count or 0),
        "created_at": tpl.created_at.isoformat() if tpl.created_at else None,
    }


def serialize_campaign_run(run: CampaignRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "name": run.name,
        "template_id": run.template_id,
        "cluster_id": run.cluster_id,
        "master_id": run.master_id,
        "status": run.status,
        "platforms": list(run.platforms_json or []),
        "steps_trace": list(run.steps_trace_json or []),
        "viral_score_avg": float(run.viral_score_avg or 0.0),
        "auto_scheduled_count": int(run.auto_scheduled_count or 0),
        "export_bundle_key": run.export_bundle_key or "",
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


def _sign_asset(asset: dict[str, Any], base_url: str) -> dict[str, Any]:
    item = dict(asset)
    if base_url and item.get("storage_key"):
        item["signed_url"] = get_storage().sign_url(item["storage_key"], base_url=base_url)
    return item


def _serialize_master(m: MasterContent) -> dict[str, Any]:
    return {
        "id": m.id,
        "cluster_id": m.cluster_id,
        "title": m.title,
        "thesis": m.thesis,
        "body_markdown": m.body_markdown,
        "evidence_pack": list(m.evidence_pack_json or []),
        "language": m.language,
        "status": m.status,
        "quality_score": float(m.quality_score or 0.0),
        "editorial_report": dict(m.editorial_report_json or {}),
        "breaking_sprint": bool(m.breaking_sprint),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _serialize_variant(
    v: ContentVariant,
    base_url: str = "",
    viral_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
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
        "script_scenes": list(v.script_scenes_json or []),
        "theme": v.theme,
        "media_assets": [_sign_asset(a, base_url) for a in (v.media_assets_json or []) if isinstance(a, dict)],
        "quality_score": float(v.quality_score or 0.0),
        "editorial_report": dict(v.editorial_report_json or {}),
        "compliance_report": dict(v.compliance_report_json or {}),
        "status": v.status,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }
    if viral_analysis is not None:
        out["viral_score"] = viral_analysis["overall_score"]
        out["viral_grade"] = viral_analysis["grade"]
        out["viral_dimensions"] = viral_analysis["dimensions"]
    return out


async def ensure_builtin_templates(
    db: AsyncSession,
    workspace_id: str,
) -> list[CreativeTemplate]:
    """Idempotently seed the 10 curated built-in CreativeTemplate playbooks if workspace has none."""
    existing = await db.execute(
        select(CreativeTemplate.id)
        .where(CreativeTemplate.workspace_id == workspace_id)
        .limit(1)
    )
    if existing.scalar_one_or_none() is not None:
        return []

    created: list[CreativeTemplate] = []
    for item in BUILTIN_TEMPLATES:
        tpl = CreativeTemplate(
            workspace_id=workspace_id,
            name=item["name"],
            category=item["category"],
            platform=item["platform"],
            modality=item["modality"],
            theme=item["theme"],
            hook_formula=item["hook_formula"],
            structure_json=dict(item["structure_json"]),
            prompt_template=item["prompt_template"],
            sample_metrics_json=dict(item["sample_metrics_json"]),
            is_builtin=True,
            usage_count=0,
        )
        db.add(tpl)
        created.append(tpl)
    await db.flush()
    return created


async def list_templates(
    db: AsyncSession,
    workspace_id: str,
    *,
    category: str | None = None,
    platform: str | None = None,
) -> list[CreativeTemplate]:
    await ensure_builtin_templates(db, workspace_id)
    stmt = select(CreativeTemplate).where(CreativeTemplate.workspace_id == workspace_id)
    if category:
        stmt = stmt.where(CreativeTemplate.category == category.strip())
    if platform:
        stmt = stmt.where(CreativeTemplate.platform == platform.strip().lower())
    stmt = stmt.order_by(
        desc(CreativeTemplate.is_builtin),
        desc(CreativeTemplate.usage_count),
        desc(CreativeTemplate.created_at),
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def create_template(
    db: AsyncSession,
    workspace_id: str,
    payload: CreativeTemplateCreateRequest,
) -> CreativeTemplate:
    await ensure_builtin_templates(db, workspace_id)
    name = (payload.name or "").strip()
    if not name:
        raise ValueError("Template name cannot be empty")

    tpl = CreativeTemplate(
        workspace_id=workspace_id,
        name=name[:180],
        category=(payload.category or "xiaohongshu_growth").strip()[:64],
        platform=(payload.platform or "xiaohongshu").strip().lower()[:48],
        modality=(payload.modality or "image_cards").strip()[:32],
        theme=(payload.theme or "coral_sunset").strip()[:48],
        hook_formula=(payload.hook_formula or "").strip()[:280],
        structure_json=dict(payload.structure or {}),
        prompt_template=(payload.prompt_template or "").strip(),
        sample_metrics_json=dict(payload.sample_metrics or {}),
        is_builtin=False,
        usage_count=0,
    )
    db.add(tpl)
    await db.flush()
    return tpl


async def delete_template(
    db: AsyncSession,
    workspace_id: str,
    template_id: str,
) -> bool:
    """Delete a CreativeTemplate belonging strictly to workspace_id (rejects missing/cross-workspace)."""
    tpl = await db.get(CreativeTemplate, template_id)
    if not tpl or tpl.workspace_id != workspace_id:
        return False
    await db.delete(tpl)
    await db.flush()
    return True


async def list_campaigns(
    db: AsyncSession,
    workspace_id: str,
    limit: int = 30,
) -> list[CampaignRun]:
    safe_limit = max(1, min(int(limit or 30), 100))
    res = await db.execute(
        select(CampaignRun)
        .where(CampaignRun.workspace_id == workspace_id)
        .order_by(desc(CampaignRun.created_at))
        .limit(safe_limit)
    )
    return list(res.scalars().all())


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _pick_next_golden_slot(
    platform: str,
    now_utc: datetime,
    occupied_slots: list[datetime],
) -> datetime:
    """Pick the earliest future platform golden slot spaced >= 45 min from all occupied slots."""
    slot_defs = GOLDEN_SLOTS.get(platform) or [
        {"time": "09:00", "tz": "Asia/Shanghai", "label": "早间推荐档"},
        {"time": "14:00", "tz": "Asia/Shanghai", "label": "午后流量档"},
        {"time": "20:00", "tz": "Asia/Shanghai", "label": "晚间黄金档"},
    ]
    min_future = now_utc + timedelta(minutes=20)
    candidates: list[datetime] = []

    for day_offset in range(0, 14):
        for sdef in slot_defs:
            hh_str, mm_str = sdef["time"].split(":")
            hh, mm = int(hh_str), int(mm_str)
            tz_obj = SHANGHAI_TZ if sdef.get("tz") == "Asia/Shanghai" else timezone.utc
            local_base = now_utc.astimezone(tz_obj).date() + timedelta(days=day_offset)
            local_dt = datetime(local_base.year, local_base.month, local_base.day, hh, mm, tzinfo=tz_obj)
            cand_utc = local_dt.astimezone(timezone.utc)
            if cand_utc >= min_future:
                candidates.append(cand_utc)

    candidates.sort()
    for cand in candidates:
        if all(abs(cand - occ) >= MIN_SLOT_GAP for occ in occupied_slots):
            return cand

    # Fallback if 14-day golden slots are completely saturated
    anchor = max([min_future, *occupied_slots])
    return anchor + MIN_SLOT_GAP


async def launch_one_click_campaign(
    db: AsyncSession,
    workspace_id: str,
    payload: CampaignLaunchRequest,
    *,
    actor_user_id: str | None = None,
    actor_name: str = "admin",
    base_url: str = "",
) -> dict[str, Any]:
    """Orchestrate the full 5-step One-Click Campaign pipeline and persist CampaignRun + AuditLog."""
    await ensure_builtin_templates(db, workspace_id)

    fields_set = set(getattr(payload, "model_fields_set", set()) or set())

    template: CreativeTemplate | None = None
    if payload.template_id:
        template = await db.get(CreativeTemplate, payload.template_id)
        if not template or template.workspace_id != workspace_id:
            raise LookupError(f"CreativeTemplate not found: {payload.template_id}")
        template.usage_count = int(template.usage_count or 0) + 1

    # Resolve effective configuration (applying template defaults when caller left defaults)
    tpl_struct = dict(template.structure_json or {}) if template else {}

    effective_platforms = list(payload.platforms or ["xiaohongshu", "douyin"])
    if template and "platforms" not in fields_set and tpl_struct.get("platforms"):
        effective_platforms = [str(p).strip() for p in tpl_struct["platforms"] if str(p).strip()]

    effective_modalities = list(payload.modalities or ["image_cards", "short_video"])
    if template and "modalities" not in fields_set and tpl_struct.get("modalities"):
        effective_modalities = [str(m).strip() for m in tpl_struct["modalities"] if str(m).strip()]

    effective_theme = payload.theme
    if template and "theme" not in fields_set and template.theme:
        effective_theme = template.theme

    effective_layout = payload.infographic_layout
    if template and "infographic_layout" not in fields_set and tpl_struct.get("infographic_layout"):
        effective_layout = str(tpl_struct["infographic_layout"])
    if effective_layout not in VALID_LAYOUTS:
        effective_layout = "comparison_chart"

    effective_language = payload.target_language
    if template and "target_language" not in fields_set and tpl_struct.get("target_language"):
        effective_language = str(tpl_struct["target_language"])

    render_theme = resolve_safe_render_theme(effective_theme)
    steps_trace: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Step 1: produce_dag
    # ------------------------------------------------------------------
    s1_t0 = time.perf_counter()
    prod_res = await produce_master_and_variants(
        db,
        workspace_id,
        cluster_id=payload.cluster_id,
        platforms=effective_platforms,
        target_language=effective_language,
        modalities=effective_modalities,
        theme=render_theme,
    )
    master: MasterContent = prod_res["master"]
    variants: list[ContentVariant] = list(prod_res["variants"])
    steps_trace.append(
        {
            "step": "produce_dag",
            "label": "DAG 并发内容工厂",
            "status": "completed",
            "elapsed_ms": round((time.perf_counter() - s1_t0) * 1000, 1),
            "detail": {
                "master_id": master.id,
                "variants_count": len(variants),
                "platforms": effective_platforms,
                "modalities": effective_modalities,
                "requested_theme": effective_theme,
                "render_theme": render_theme,
                "template_id": template.id if template else None,
            },
        }
    )

    # ------------------------------------------------------------------
    # Step 2: infographic
    # ------------------------------------------------------------------
    s2_t0 = time.perf_counter()
    if payload.render_infographic and variants:
        primary_variant = next((v for v in variants if v.modality == "image_cards"), variants[0])
        info_asset = await render_infographic_card(
            workspace_id=workspace_id,
            variant_id=primary_variant.id,
            layout=effective_layout,
            title=primary_variant.title,
            body=primary_variant.body or "",
            theme=render_theme,
            watermark_text=f"OmniMedia Studio v4.0 · {effective_theme}",
            anti_dup=True,
        )
        signed_info = _sign_asset(info_asset, base_url)
        primary_variant.media_assets_json = [*(primary_variant.media_assets_json or []), signed_info]
        primary_variant.updated_at = utcnow()
        steps_trace.append(
            {
                "step": "infographic",
                "label": "2x HD 信息图渲染",
                "status": "completed",
                "elapsed_ms": round((time.perf_counter() - s2_t0) * 1000, 1),
                "detail": {
                    "variant_id": primary_variant.id,
                    "layout": effective_layout,
                    "theme": render_theme,
                    "storage_key": signed_info.get("storage_key", ""),
                },
            }
        )
    else:
        steps_trace.append(
            {
                "step": "infographic",
                "label": "2x HD 信息图渲染",
                "status": "skipped",
                "elapsed_ms": 0.0,
                "detail": {"reason": "render_infographic=False or no variants"},
            }
        )

    # ------------------------------------------------------------------
    # Step 3: compliance_autofix
    # ------------------------------------------------------------------
    s3_t0 = time.perf_counter()
    if payload.auto_fix_compliance:
        blocks_fixed = 0
        warns_fixed = 0
        variants_modified = 0
        for v in variants:
            title_scan = await scan_text_compliance(
                db, workspace_id, v.title or "", platform=v.platform, auto_fix=True
            )
            body_scan = await scan_text_compliance(
                db, workspace_id, v.body or "", platform=v.platform, auto_fix=True
            )
            had_issues = (
                title_scan["block_count"]
                + title_scan["warn_count"]
                + body_scan["block_count"]
                + body_scan["warn_count"]
            ) > 0
            if had_issues:
                blocks_fixed += int(title_scan["block_count"]) + int(body_scan["block_count"])
                warns_fixed += int(title_scan["warn_count"]) + int(body_scan["warn_count"])
                v.title = (title_scan["fixed_text"] or v.title)[:320]
                v.body = body_scan["fixed_text"] if body_scan["fixed_text"] is not None else v.body
                variants_modified += 1
            # Persist fresh post-fix compliance report on every variant
            post_report = await scan_text_compliance(
                db, workspace_id, f"{v.title}\n{v.body}", platform=v.platform, auto_fix=False
            )
            v.compliance_report_json = post_report
            v.updated_at = utcnow()
        steps_trace.append(
            {
                "step": "compliance_autofix",
                "label": "合规违禁词自动体检修复",
                "status": "completed",
                "elapsed_ms": round((time.perf_counter() - s3_t0) * 1000, 1),
                "detail": {
                    "variants_scanned": len(variants),
                    "variants_modified": variants_modified,
                    "blocks_fixed": blocks_fixed,
                    "warns_fixed": warns_fixed,
                },
            }
        )
    else:
        steps_trace.append(
            {
                "step": "compliance_autofix",
                "label": "合规违禁词自动体检修复",
                "status": "skipped",
                "elapsed_ms": 0.0,
                "detail": {"reason": "auto_fix_compliance=False"},
            }
        )

    # ------------------------------------------------------------------
    # Step 4: viral_scoring
    # ------------------------------------------------------------------
    s4_t0 = time.perf_counter()
    viral_by_variant: dict[str, dict[str, Any]] = {}
    scores: list[float] = []
    for v in variants:
        analysis = await analyze_viral_potential(
            db,
            workspace_id,
            title=v.title,
            body=v.body,
            platform=v.platform,
            hashtags=list(v.hashtags_json or []),
            variant_id=v.id,
            save_record=True,
        )
        viral_by_variant[v.id] = analysis
        scores.append(float(analysis["overall_score"]))

    viral_score_avg = round(sum(scores) / max(1, len(scores)), 1)
    steps_trace.append(
        {
            "step": "viral_scoring",
            "label": "6 维爆款潜质打分",
            "status": "completed",
            "elapsed_ms": round((time.perf_counter() - s4_t0) * 1000, 1),
            "detail": {
                "variants_scored": len(variants),
                "viral_score_avg": viral_score_avg,
                "per_variant": [
                    {
                        "variant_id": v.id,
                        "platform": v.platform,
                        "score": viral_by_variant[v.id]["overall_score"],
                        "grade": viral_by_variant[v.id]["grade"],
                    }
                    for v in variants
                ],
            },
        }
    )

    # ------------------------------------------------------------------
    # Step 5: auto_schedule
    # ------------------------------------------------------------------
    s5_t0 = time.perf_counter()
    auto_scheduled_count = 0
    scheduled_jobs_info: list[dict[str, Any]] = []

    if payload.auto_schedule and variants:
        acc_res = await db.execute(
            select(Account)
            .where(Account.workspace_id == workspace_id, Account.risk_locked.is_(False))
            .order_by(Account.created_at)
        )
        accounts = list(acc_res.scalars().all())
        accounts_by_platform: dict[str, list[Account]] = {}
        for acc in accounts:
            accounts_by_platform.setdefault(acc.platform.lower(), []).append(acc)

        # Load existing non-cancelled PublishJobs to guarantee >=45 min spacing on each account
        existing_jobs_res = await db.execute(
            select(PublishJob).where(
                PublishJob.workspace_id == workspace_id,
                PublishJob.status != "cancelled",
            )
        )
        occupied_by_account: dict[str, list[datetime]] = {}
        for j in existing_jobs_res.scalars().all():
            occupied_by_account.setdefault(j.account_id, []).append(_ensure_utc(j.scheduled_at))

        campaign_slots_used: list[datetime] = []
        now_utc = utcnow()
        batch_uid = uuid.uuid4().hex[:10]

        for idx, v in enumerate(variants):
            plat_accounts = accounts_by_platform.get(v.platform.lower()) or []
            if not plat_accounts:
                continue
            acc = plat_accounts[idx % len(plat_accounts)]
            acc_occupied = occupied_by_account.setdefault(acc.id, [])
            # Enforce >= 45 min spacing both per-account and across jobs scheduled in this campaign
            combined_occupied = [*acc_occupied, *campaign_slots_used]
            chosen_slot = _pick_next_golden_slot(v.platform.lower(), now_utc, combined_occupied)
            acc_occupied.append(chosen_slot)
            campaign_slots_used.append(chosen_slot)

            job = PublishJob(
                workspace_id=workspace_id,
                idempotency_key=f"cmp_{batch_uid}_{v.id}",
                variant_id=v.id,
                account_id=acc.id,
                platform=v.platform,
                status="pending",
                scheduled_at=chosen_slot,
                jitter_seconds=0,
            )
            db.add(job)
            await db.flush()
            auto_scheduled_count += 1
            scheduled_jobs_info.append(
                {
                    "job_id": job.id,
                    "variant_id": v.id,
                    "account_id": acc.id,
                    "account_handle": acc.handle,
                    "platform": v.platform,
                    "status": job.status,
                    "scheduled_at": chosen_slot.isoformat(),
                }
            )

        steps_trace.append(
            {
                "step": "auto_schedule",
                "label": "黄金时段自动排期",
                "status": "completed",
                "elapsed_ms": round((time.perf_counter() - s5_t0) * 1000, 1),
                "detail": {
                    "auto_scheduled_count": auto_scheduled_count,
                    "min_slot_gap_minutes": int(MIN_SLOT_GAP.total_seconds() // 60),
                    "jobs": scheduled_jobs_info,
                },
            }
        )
    else:
        steps_trace.append(
            {
                "step": "auto_schedule",
                "label": "黄金时段自动排期",
                "status": "skipped",
                "elapsed_ms": 0.0,
                "detail": {"auto_scheduled_count": 0},
            }
        )

    # Persist CampaignRun + AuditLog
    default_name = (
        f"{template.name} · {master.title[:28]}"
        if template
        else f"一键战役 · {master.title[:36]}"
    )
    campaign_name = (payload.name or "").strip()[:220] or default_name[:220]

    campaign = CampaignRun(
        workspace_id=workspace_id,
        name=campaign_name,
        template_id=template.id if template else None,
        cluster_id=master.cluster_id,
        master_id=master.id,
        status="completed",
        platforms_json=effective_platforms,
        steps_trace_json=steps_trace,
        viral_score_avg=viral_score_avg,
        auto_scheduled_count=auto_scheduled_count,
    )
    db.add(campaign)
    await db.flush()

    await log_audit_event(
        db,
        workspace_id,
        actor_user_id=actor_user_id,
        actor_name=actor_name,
        action="campaign.launched",
        resource_type="campaign_run",
        resource_id=campaign.id,
        diff_json={
            "campaign_name": campaign.name,
            "template_id": campaign.template_id,
            "master_id": master.id,
            "platforms": effective_platforms,
            "variants_count": len(variants),
            "viral_score_avg": viral_score_avg,
            "auto_scheduled_count": auto_scheduled_count,
        },
    )
    await db.flush()

    return {
        "campaign": serialize_campaign_run(campaign),
        "master": _serialize_master(master),
        "variants": [
            _serialize_variant(v, base_url=base_url, viral_analysis=viral_by_variant.get(v.id))
            for v in variants
        ],
        "steps_trace": steps_trace,
        "viral_score_avg": viral_score_avg,
        "auto_scheduled_count": auto_scheduled_count,
        "scheduled_jobs": scheduled_jobs_info,
    }
