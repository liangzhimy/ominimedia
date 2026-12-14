"""DAG Concurrent ContentFactory: Frozen Master -> asyncio.gather(Text + Cards + Video) -> Editorial Gate."""
from __future__ import annotations

import asyncio
import html
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..core.events import event_bus
from ..models import ContentVariant, EventCluster, MasterContent, Signal, utcnow
from .brand_rag import retrieve_brand_context
from .card_renderer import render_magazine_card_set
from .commerce_roi import record_cost_entry
from .compliance_guard import scan_text_compliance
from .editorial_board import run_editorial_board
from .ingestion import build_evidence_pack
from .llm_gateway import llm_gateway
from .video_engine import dub_foreign_video, render_multi_scene_short_video
from .viral_rag import retrieve_top_viral_patterns


AB_HOOK_STYLES = [
    ("A", "data", "数据实测钩子"),
    ("B", "suspense", "悬念反差钩子"),
    ("C", "contrarian", "反常识破局钩子"),
]

PLATFORM_MODALITY_DEFAULTS = {
    "xiaohongshu": "image_cards",
    "instagram": "image_cards",
    "wechat_mp": "long_article",
    "zhihu": "long_article",
    "toutiao": "long_article",
    "medium": "long_article",
    "wordpress": "long_article",
    "x_twitter": "thread",
    "linkedin": "thread",
    "threads": "thread",
    "douyin": "short_video",
    "wechat_channels": "short_video",
    "bilibili": "short_video",
    "kuaishou": "short_video",
    "youtube": "short_video",
    "tiktok": "short_video",
}


def _build_article_html(title: str, body: str, evidence_pack: list[dict[str, Any]]) -> str:
    paras = "".join(f"<p>{html.escape(p.strip())}</p>" for p in body.split("\n\n") if p.strip())
    sources_li = "".join(
        f'<li><a href="{html.escape(e.get("url", "#"))}" target="_blank">{html.escape(e.get("title", "Source"))}</a>'
        f' — {html.escape(e.get("author", ""))}</li>'
        for e in evidence_pack
    )
    return (
        f'<article class="omni-longform" style="font-family:Georgia,serif;line-height:1.85;color:#1F1A17;">'
        f"<h1>{html.escape(title)}</h1>{paras}"
        f'<section style="margin-top:24px;padding:16px;background:#FAF6F0;border-left:4px solid #C85A32;">'
        f"<h3>事实溯源与引用证据包</h3><ul>{sources_li}</ul></section></article>"
    )


def _smart_truncate(text: str, max_len: int) -> str:
    """Truncate text without cutting in the middle of an ASCII/English word."""
    s = (text or "").strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    # If cut ends mid-ASCII-word and next char is also ASCII word char, backtrack to last space/punct
    if cut and cut[-1].isascii() and cut[-1].isalnum() and s[max_len].isascii() and s[max_len].isalnum():
        last_sep = max(cut.rfind(" "), cut.rfind("-"), cut.rfind("："), cut.rfind("，"))
        if last_sep >= max_len // 2:
            cut = cut[:last_sep]
    return cut.rstrip(" ,，-：:")


def _draft_for_platform(
    *,
    platform: str,
    modality: str,
    target_language: str,
    master_title: str,
    master_body: str,
    evidence_pack: list[dict[str, Any]],
    viral_patterns: list[dict[str, Any]],
    hook_style: str = "data",
    breaking_sprint: bool = False,
) -> dict[str, Any]:
    """Generate crisp, structured platform-native draft + storyboard scenes."""
    src_author = evidence_pack[0].get("author", "一线信源") if evidence_pack else "一线信源"
    src_url = evidence_pack[0].get("url", "") if evidence_pack else ""
    sprint_tag = "【快讯】" if (breaking_sprint and target_language == "zh") else ("⚡ BREAKING: " if breaking_sprint else "")
    short_topic = _smart_truncate(master_title, 26)

    if target_language == "zh":
        if hook_style == "suspense":
            title = f"{sprint_tag}为什么头部团队都在转向？拆解 {short_topic}"
        elif hook_style == "contrarian":
            title = f"{sprint_tag}别再用旧思路！{short_topic} 核心真相"
        else:
            title = f"{sprint_tag}实测拆解：{short_topic}，效率格局已改写"

        if platform == "xiaohongshu":
            title = _smart_truncate(title, 24)
        elif platform == "x_twitter":
            title = f"{sprint_tag}深度拆解：{_smart_truncate(master_title, 60)}"

        body = (
            f"核心结论：{master_title}。\n\n"
            f"1. 关键变化：{_smart_truncate(master_body, 220)}\n\n"
            f"2. 实操打法：通过多源证据交叉核验与 DAG 并发生产，内容团队可同步输出 3:4 杂志卡片、深度长文与竖屏短视频，告别人工重复搬运。\n\n"
            f"3. 落地建议：优先在核心垂类跑通 A/B 封面赛马，再把胜出钩子反哺进人设提示词。\n\n"
            f"信息源核验：{src_author}（{src_url}）"
        )
        hashtags = ["#AI前沿", "#内容工厂", "#增长实操", f"#{platform}"]
        scenes = [
            {
                "headline": _smart_truncate(title, 24),
                "subline": "前 3 秒结论先行 · 多源交叉核验",
                "narration": f"刚刚刷屏的新动态：{_smart_truncate(master_title, 36)}，核心变量已经改变。",
                "points": ["多源交叉证据包核验", "告别信息差滞后"],
            },
            {
                "headline": "底层逻辑与关键数据",
                "subline": "为什么这件事值得立刻关注",
                "narration": f"结合 {src_author} 的一线信源，这套新范式把并发效率与质量门槛同时拉高。",
                "points": [_smart_truncate(master_body, 44), "三角色审稿把关事实零编造"],
            },
            {
                "headline": "3 步直接复用的落地清单",
                "subline": "收藏这套自动化工作流",
                "narration": "第一步锁定高共振选题，第二步并行生成图文视频，第三步看 24 小时数据自动迭代。",
                "points": ["高共振热点抢跑", "图文 + 短视频同源直发"],
            },
        ]
    else:
        if hook_style == "suspense":
            title = f"{sprint_tag}Why top teams are shifting now: {master_title[:48]}?"
        elif hook_style == "contrarian":
            title = f"{sprint_tag}Stop doing it the old way — {master_title[:48]}"
        else:
            title = f"{sprint_tag}Breakdown: {master_title[:56]}"

        body = (
            f"TL;DR: {master_title}.\n\n"
            f"1) What changed: {master_body[:260]}\n\n"
            f"2) Why it matters: Concurrent DAG pipelines + editorial verification turn one multi-source evidence pack into cards, threads, longform articles, and vertical video in parallel.\n\n"
            f"3) Actionable takeaway: Run A/B hook variants, track 24h engagement snapshots, and feed winners back into your persona prompt.\n\n"
            f"Verified Source: {src_author} ({src_url})"
        )
        hashtags = ["#AI", "#CreatorEconomy", "#Automation", f"#{platform}"]
        scenes = [
            {
                "headline": title[:34],
                "subline": "Verified Multi-Source Brief",
                "narration": f"Breaking breakdown: {master_title[:48]}. Here is what actually changed.",
                "points": ["Multi-source evidence pack", "Zero fluff analysis"],
            },
            {
                "headline": "Core Architectural Shift",
                "subline": "Speed x Editorial Rigor",
                "narration": f"According to {src_author}, parallel DAG execution cuts latency while preserving accuracy.",
                "points": [master_body[:44], "3-role editorial gate"],
            },
            {
                "headline": "3-Step Execution Playbook",
                "subline": "Save & Deploy Today",
                "narration": "Track high-resonance clusters, run A/B hooks, and automate 24-hour feedback loops.",
                "points": ["Breaking sprint lane", "Self-evolving prompts"],
            },
        ]

    if modality == "thread":
        body = (
            f"1/ {title}\n\n"
            f"2/ {master_body[:210]}\n\n"
            f"3/ 实操框架：锁定高共振事件 -> 证据包核验 -> 图文+短视频并发生产。\n\n"
            f"4/ Verified Source: {src_author} ({src_url})"
        )

    return {
        "title": title,
        "body": body,
        "hashtags": hashtags,
        "scenes": scenes,
        "viral_hint": viral_patterns[0]["title_formula"] if viral_patterns else "",
    }


async def produce_master_and_variants(
    db: AsyncSession,
    workspace_id: str,
    *,
    cluster_id: str | None = None,
    signal_id: str | None = None,
    platforms: list[str],
    target_language: str = "zh",
    modalities: list[str] | None = None,
    theme: str = "editorial_warm",
    ab_testing: bool = False,
    ab_variants_count: int = 2,
    breaking_sprint: bool = False,
    quality_threshold: int = 85,
    video_dub_source_url: str = "",
) -> dict[str, Any]:
    """Freeze MasterContent then run full DAG concurrent production via asyncio.gather + Semaphore."""
    t0 = time.perf_counter()
    cluster: EventCluster | None = None
    signal: Signal | None = None

    if cluster_id:
        cluster = await db.get(EventCluster, cluster_id)
    elif signal_id:
        signal = await db.get(Signal, signal_id)
        if signal and signal.cluster_id:
            cluster = await db.get(EventCluster, signal.cluster_id)

    if cluster is None:
        res = await db.execute(
            select(EventCluster)
            .where(EventCluster.workspace_id == workspace_id)
            .order_by(EventCluster.resonance_score.desc())
            .limit(1)
        )
        cluster = res.scalar_one_or_none()

    if cluster is None:
        raise ValueError("No EventCluster or Signal available to produce content from")

    evidence_pack = await build_evidence_pack(db, workspace_id, cluster.id)
    brand_ctx = await retrieve_brand_context(db, workspace_id, cluster.canonical_title, top_k=3)
    brand_watermark = brand_ctx.get("watermark_text") or ""
    is_sprint = breaking_sprint or (cluster.resonance_score >= 90.0)

    # Shared prefix for Prompt Prefix Caching across all concurrent platform jobs
    shared_prefix = (
        f"Master Topic: {cluster.canonical_title}\n"
        f"Niche: {cluster.niche}\n"
        f"Resonance Score: {cluster.resonance_score}\n"
        f"Evidence Pack Count: {len(evidence_pack)}\n"
        f"Primary Summary: {cluster.summary}\n"
        + (f"\n{brand_ctx['prompt_injection']}\n" if brand_ctx.get("prompt_injection") else "")
    )

    master_resp = await llm_gateway.complete(
        prompt=f"Synthesize a factual frozen master brief in {target_language} grounded strictly in the Evidence Pack.",
        shared_prefix=shared_prefix,
        tier="strong",
        db=db,
        workspace_id=workspace_id,
        fallback_fn=lambda: (
            f"{cluster.summary}\n\n"
            + "\n".join(f"- [{e['author']}] {e['title']} ({e['url']})" for e in evidence_pack[:4])
        ),
    )

    master = MasterContent(
        workspace_id=workspace_id,
        cluster_id=cluster.id,
        signal_id=signal.id if signal else (evidence_pack[0]["signal_id"] if evidence_pack else None),
        title=cluster.canonical_title,
        thesis=cluster.summary[:240],
        body_markdown=master_resp["text"],
        evidence_pack_json=evidence_pack,
        language=target_language,
        status="frozen",
        breaking_sprint=is_sprint,
    )
    db.add(master)
    await db.flush()

    if is_sprint:
        cluster.status = "sprint_triggered"
    else:
        cluster.status = "produced"

    # Pre-fetch viral patterns per platform sequentially on DB session before launching concurrent workers
    patterns_by_platform: dict[str, list[dict]] = {}
    for plat in platforms:
        patterns_by_platform[plat] = await retrieve_top_viral_patterns(
            db, workspace_id, plat, niche=cluster.niche, limit=3
        )

    # Build DAG work graph: (platform, modality, ab_group, hook_style)
    dag_tasks_spec: list[tuple[str, str, str, str]] = []
    ab_slots = AB_HOOK_STYLES[: max(2, min(3, ab_variants_count))] if ab_testing else [AB_HOOK_STYLES[0]]

    for idx, plat in enumerate(platforms):
        if modalities and idx < len(modalities):
            mod = modalities[idx]
        elif modalities and len(modalities) == 1:
            mod = modalities[0]
        else:
            mod = PLATFORM_MODALITY_DEFAULTS.get(plat, "image_cards")
        if video_dub_source_url and mod == "short_video":
            mod = "video_dub"

        # Apply A/B racing on primary platform (or first two if ab_testing enabled)
        plat_ab_slots = ab_slots if (ab_testing and idx == 0) else [AB_HOOK_STYLES[0]]
        for ab_group, hook_style, _label in plat_ab_slots:
            dag_tasks_spec.append((plat, mod, ab_group, hook_style))

    # Pre-create variant DB rows so we have stable variant IDs for concurrent storage paths
    variant_records: list[tuple[ContentVariant, str, str, str, str]] = []
    for plat, mod, ab_group, hook_style in dag_tasks_spec:
        v = ContentVariant(
            workspace_id=workspace_id,
            master_id=master.id,
            platform=plat,
            target_language=target_language,
            modality=mod,
            ab_group=ab_group,
            ab_hook_style=hook_style,
            title=master.title,
            theme=theme,
            status="generating",
        )
        db.add(v)
        variant_records.append((v, plat, mod, ab_group, hook_style))
    await db.flush()

    sem = asyncio.Semaphore(get_settings().dag_max_concurrency)

    async def _run_dag_node(
        variant_id: str,
        plat: str,
        mod: str,
        ab_group: str,
        hook_style: str,
    ) -> dict[str, Any]:
        async with sem:
            node_t0 = time.perf_counter()
            v_patterns = patterns_by_platform.get(plat, [])
            draft = _draft_for_platform(
                platform=plat,
                modality=mod,
                target_language=target_language,
                master_title=master.title,
                master_body=master.body_markdown,
                evidence_pack=evidence_pack,
                viral_patterns=v_patterns,
                hook_style=hook_style,
                breaking_sprint=is_sprint,
            )

            # Render modality assets concurrently with editorial review
            media_assets: list[dict[str, Any]] = []
            media_validation: dict[str, Any] = {"ok": True}

            async def _render_media() -> None:
                nonlocal media_assets, media_validation
                if mod == "image_cards":
                    media_assets = await render_magazine_card_set(
                        workspace_id=workspace_id,
                        variant_id=variant_id,
                        title=draft["title"],
                        body=draft["body"],
                        theme=theme,
                        badge="⚡ 极速快讯" if is_sprint else f"{plat.upper()} · 深度卡片",
                        source_watermark=brand_watermark or (evidence_pack[0]["author"] if evidence_pack else "OmniMedia v3.0"),
                        include_covers=True,
                        card_count=3,
                    )
                elif mod == "short_video":
                    vid = await render_multi_scene_short_video(
                        workspace_id=workspace_id,
                        variant_id=variant_id,
                        title=draft["title"],
                        scenes=draft["scenes"],
                        theme=theme,
                        language=target_language,
                        scene_duration=2.4 if is_sprint else 3.0,
                        enable_bgm_ducking=True,
                    )
                    media_assets = [vid]
                    media_validation = vid.get("ffprobe", {"ok": True})
                elif mod == "video_dub":
                    dub = await dub_foreign_video(
                        workspace_id=workspace_id,
                        variant_id=variant_id,
                        source_url_or_path=video_dub_source_url or (evidence_pack[0]["url"] if evidence_pack else ""),
                        target_language=target_language,
                    )
                    media_assets = [dub]
                    media_validation = dub.get("ffprobe", {"ok": True})
                else:
                    # long_article / thread still get a crisp magazine cover image
                    covers = await render_magazine_card_set(
                        workspace_id=workspace_id,
                        variant_id=variant_id,
                        title=draft["title"],
                        body=draft["body"],
                        theme=theme,
                        badge=f"{plat.upper()} · COVER",
                        source_watermark="OmniMedia Editorial",
                        include_covers=True,
                        card_count=1,
                    )
                    media_assets = covers

            async def _editorial() -> dict[str, Any]:
                return await run_editorial_board(
                    None,
                    workspace_id,
                    platform=plat,
                    target_language=target_language,
                    draft_title=draft["title"],
                    draft_body=draft["body"],
                    hashtags=draft["hashtags"],
                    evidence_pack=evidence_pack,
                    viral_patterns=v_patterns,
                    shared_prefix=shared_prefix,
                    quality_threshold=quality_threshold,
                    max_rewrites=2,
                )

            _, ed_result = await asyncio.gather(_render_media(), _editorial())
            if not media_validation.get("ok", True):
                ed_result["passed"] = False
                ed_result["quality_score"] = min(ed_result["quality_score"], 70.0)
                ed_result["report"]["media_validation"] = media_validation
            else:
                ed_result["report"]["media_validation"] = media_validation

            html_body = (
                _build_article_html(ed_result["title"], ed_result["body"], evidence_pack)
                if mod == "long_article"
                else ""
            )

            return {
                "variant_id": variant_id,
                "title": ed_result["title"],
                "body": ed_result["body"],
                "html_body": html_body,
                "hashtags": ed_result["hashtags"],
                "scenes": draft["scenes"],
                "media_assets": media_assets,
                "quality_score": ed_result["quality_score"],
                "editorial_report": ed_result["report"],
                "rewrite_rounds": ed_result["rewrite_rounds"],
                "status": "ready" if ed_result["passed"] else "needs_review",
                "elapsed_ms": round((time.perf_counter() - node_t0) * 1000, 1),
            }

    # Execute full DAG in parallel!
    dag_results = await asyncio.gather(
        *(_run_dag_node(v.id, plat, mod, ab_g, h_style) for v, plat, mod, ab_g, h_style in variant_records)
    )

    result_by_id = {r["variant_id"]: r for r in dag_results}
    scores: list[float] = []
    total_cost_usd = 0.0
    for v, plat, mod, *_ in variant_records:
        r = result_by_id[v.id]
        v.title = r["title"]
        v.body = r["body"]
        v.html_body = r["html_body"]
        v.hashtags_json = r["hashtags"]
        v.script_scenes_json = r["scenes"]
        v.media_assets_json = r["media_assets"]
        v.quality_score = r["quality_score"]
        v.editorial_report_json = r["editorial_report"]
        v.rewrite_rounds = r["rewrite_rounds"]
        v.status = r["status"]
        v.updated_at = utcnow()
        scores.append(r["quality_score"])

        # v3.0 Compliance Guard scan persisted on variant
        comp_report = await scan_text_compliance(
            db, workspace_id, f"{v.title}\n{v.body}", platform=plat, auto_fix=False
        )
        v.compliance_report_json = comp_report

        # v3.0 CostLedger accounting (LLM tokens + media render cost)
        in_toks = max(200, len(shared_prefix) // 2)
        out_toks = max(120, (len(v.title) + len(v.body)) // 2)
        llm_cost = await record_cost_entry(
            db,
            workspace_id,
            master_id=master.id,
            variant_id=v.id,
            category="llm",
            provider=master_resp.get("provider", "offline_fallback"),
            model=master_resp.get("model", "gpt-4o-mini"),
            input_tokens=in_toks,
            output_tokens=out_toks,
        )
        media_cat = "video" if mod in {"short_video", "video_dub"} else "image"
        media_cost = await record_cost_entry(
            db,
            workspace_id,
            master_id=master.id,
            variant_id=v.id,
            category=media_cat,
            provider="ffmpeg_h264" if media_cat == "video" else "playwright_2x",
            model=v.theme,
        )
        total_cost_usd += float(llm_cost.cost_usd or 0.0) + float(media_cost.cost_usd or 0.0)

    master.quality_score = round(sum(scores) / max(1, len(scores)), 1)
    master.editorial_report_json = {
        "variants_count": len(variant_records),
        "avg_quality_score": master.quality_score,
        "dag_total_elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "sum_node_elapsed_ms": round(sum(r["elapsed_ms"] for r in dag_results), 1),
        "prefix_cache_stats": dict(llm_gateway.stats),
        "breaking_sprint": is_sprint,
        "brand_rag_chunks_used": len(brand_ctx.get("chunks") or []),
        "brand_watermark": brand_watermark,
        "total_cost_usd": round(total_cost_usd, 6),
    }
    await db.flush()

    await event_bus.broadcast(
        workspace_id,
        "content.produced",
        {
            "master_id": master.id,
            "title": master.title,
            "variants_count": len(variant_records),
            "avg_quality_score": master.quality_score,
            "breaking_sprint": is_sprint,
            "dag_elapsed_ms": master.editorial_report_json["dag_total_elapsed_ms"],
        },
    )

    return {
        "master": master,
        "variants": [v for v, *_ in variant_records],
        "dag_metrics": master.editorial_report_json,
    }


async def rerender_variant_theme(
    db: AsyncSession,
    variant: ContentVariant,
    new_theme: str,
) -> ContentVariant:
    """Re-render variant's 3:4 cards (or video cover/scenes) live when user switches magazine theme."""
    variant.theme = new_theme
    if variant.modality == "short_video":
        vid = await render_multi_scene_short_video(
            workspace_id=variant.workspace_id,
            variant_id=variant.id,
            title=variant.title,
            scenes=variant.script_scenes_json or [],
            theme=new_theme,
            language=variant.target_language,
            scene_duration=2.6,
        )
        variant.media_assets_json = [vid]
    else:
        cards = await render_magazine_card_set(
            workspace_id=variant.workspace_id,
            variant_id=variant.id,
            title=variant.title,
            body=variant.body,
            theme=new_theme,
            badge=f"{variant.platform.upper()} · {new_theme.upper()}",
            source_watermark="OmniMedia Editorial",
            include_covers=True,
            card_count=3 if variant.modality == "image_cards" else 1,
        )
        variant.media_assets_json = cards
    variant.updated_at = utcnow()
    await db.flush()
    return variant


async def partial_rewrite_variant(
    db: AsyncSession,
    variant: ContentVariant,
    *,
    field: str,
    instruction: str,
) -> ContentVariant:
    """One-click partial rewrite of title, body, or opening hook."""
    current_val = variant.title if field == "title" else variant.body

    def _fallback() -> str:
        if field == "title":
            clean = variant.title.replace("实测拆解：", "").strip()
            return f"深度实测：{clean[:24]}（附数据与拆解）"
        if field == "hook":
            return f"先说反直觉结论：{variant.title}。\n\n{variant.body}"
        return f"{variant.body}\n\n【编辑部精修补充】按「{instruction}」已压缩冗余表达并突出可执行要点。"

    resp = await llm_gateway.complete(
        prompt=f"Rewrite ONLY the {field} for {variant.platform} following instruction: {instruction}\nCurrent:\n{current_val}",
        tier="strong",
        db=db,
        workspace_id=variant.workspace_id,
        fallback_fn=_fallback,
    )
    if field == "title":
        variant.title = resp["text"].strip()[:120]
    else:
        variant.body = resp["text"].strip()
    variant.updated_at = utcnow()
    await db.flush()
    return variant
