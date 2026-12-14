"""Competitor Radar: outlier detection (>=3x baseline), LLM/fallback deconstruction, ViralPattern promotion, and EventCluster conversion."""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import CompetitorAccount, CompetitorPost, ViralPattern, utcnow
from .ingestion import ingest_signal
from .llm_gateway import llm_gateway

VALID_HOOK_TYPES = ("data", "contrarian", "suspense", "tutorial")
CHINA_PLATFORMS = {"xiaohongshu", "douyin", "wechat_mp", "bilibili", "weibo", "zhihu"}
VIDEO_PLATFORMS = {"douyin", "tiktok", "youtube", "bilibili"}

PLATFORM_THEME_MAP = {
    "xiaohongshu": "editorial_warm",
    "douyin": "tech_blueprint",
    "wechat_mp": "minimal_ink",
    "x_twitter": "data_brief",
    "bilibili": "tech_blueprint",
    "youtube": "data_brief",
    "zhihu": "minimal_ink",
}


def serialize_competitor_post(post: CompetitorPost) -> dict[str, Any]:
    return {
        "id": post.id,
        "workspace_id": post.workspace_id,
        "competitor_id": post.competitor_id,
        "platform": post.platform,
        "title": post.title,
        "url": post.url,
        "views": post.views,
        "likes": post.likes,
        "engagement_rate": post.engagement_rate,
        "outlier_multiplier": post.outlier_multiplier,
        "is_outlier": post.outlier_multiplier >= 3.0,
        "deconstruction": post.deconstruction_json or {},
        "promoted_pattern_id": post.promoted_pattern_id,
        "created_at": post.created_at.isoformat() if post.created_at else None,
    }


def serialize_competitor(
    competitor: CompetitorAccount,
    posts: list[CompetitorPost] | None = None,
) -> dict[str, Any]:
    post_list = posts or []
    ser_posts = [serialize_competitor_post(p) for p in post_list]
    outlier_count = sum(1 for p in post_list if p.outlier_multiplier >= 3.0)
    return {
        "id": competitor.id,
        "workspace_id": competitor.workspace_id,
        "platform": competitor.platform,
        "handle": competitor.handle,
        "display_name": competitor.display_name,
        "niche": competitor.niche,
        "avg_engagement_rate": competitor.avg_engagement_rate,
        "enabled": competitor.enabled,
        "last_scanned_at": competitor.last_scanned_at.isoformat() if competitor.last_scanned_at else None,
        "created_at": competitor.created_at.isoformat() if competitor.created_at else None,
        "post_count": len(ser_posts),
        "outlier_count": outlier_count,
        "posts": ser_posts,
    }


async def list_competitors(
    db: AsyncSession,
    workspace_id: str,
    *,
    platform: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(CompetitorAccount).where(CompetitorAccount.workspace_id == workspace_id)
    if platform:
        stmt = stmt.where(CompetitorAccount.platform == platform)
    res = await db.execute(stmt.order_by(desc(CompetitorAccount.created_at)))
    competitors = list(res.scalars().all())
    if not competitors:
        return []

    comp_ids = [c.id for c in competitors]
    posts_res = await db.execute(
        select(CompetitorPost)
        .where(
            CompetitorPost.workspace_id == workspace_id,
            CompetitorPost.competitor_id.in_(comp_ids),
        )
        .order_by(desc(CompetitorPost.outlier_multiplier), desc(CompetitorPost.created_at))
    )
    posts_by_comp: dict[str, list[CompetitorPost]] = {cid: [] for cid in comp_ids}
    for post in posts_res.scalars().all():
        posts_by_comp.setdefault(post.competitor_id, []).append(post)

    return [serialize_competitor(c, posts_by_comp.get(c.id, [])) for c in competitors]


async def create_competitor(
    db: AsyncSession,
    workspace_id: str,
    *,
    platform: str,
    handle: str,
    display_name: str,
    niche: str = "ai_tech",
    avg_engagement_rate: float = 0.05,
    enabled: bool = True,
) -> CompetitorAccount:
    competitor = CompetitorAccount(
        workspace_id=workspace_id,
        platform=platform.strip().lower(),
        handle=handle.strip(),
        display_name=display_name.strip(),
        niche=(niche or "ai_tech").strip(),
        avg_engagement_rate=max(0.005, float(avg_engagement_rate)),
        enabled=enabled,
    )
    db.add(competitor)
    await db.flush()
    return competitor


async def delete_competitor(db: AsyncSession, workspace_id: str, competitor_id: str) -> bool:
    competitor = await db.get(CompetitorAccount, competitor_id)
    if not competitor or competitor.workspace_id != workspace_id:
        return False
    await db.execute(
        delete(CompetitorPost).where(
            CompetitorPost.workspace_id == workspace_id,
            CompetitorPost.competitor_id == competitor_id,
        )
    )
    await db.delete(competitor)
    await db.flush()
    return True


def _generate_realistic_niche_posts(competitor: CompetitorAccount) -> list[dict[str, Any]]:
    """Generate 4 deterministic realistic niche posts including >=3x outlier hits."""
    base_er = max(0.005, competitor.avg_engagement_rate)
    niche = competitor.niche or "ai_tech"
    handle_slug = re.sub(r"[^a-zA-Z0-9_-]", "", competitor.handle) or competitor.id
    is_china = competitor.platform in CHINA_PLATFORMS

    niche_label_zh = {
        "ai_tech": "AI Agent 工作流",
        "creator_growth": "多平台涨粉矩阵",
        "saas_growth": "SaaS 增长引擎",
        "finance": "个人资产配置",
        "ecommerce": "私域爆款选品",
    }.get(niche, f"{niche} 实战方法论")

    niche_label_en = {
        "ai_tech": "AI Agent Workflows",
        "creator_growth": "Creator Growth Systems",
        "saas_growth": "SaaS Acquisition Loops",
        "finance": "Portfolio Allocation",
        "ecommerce": "DTC Conversion Funnels",
    }.get(niche, niche.replace("_", " ").title())

    # 4 posts with multipliers ~1.1x, ~1.8x, ~3.6x (outlier), ~4.4x (super-outlier)
    if is_china:
        specs = [
            (
                f"每周复盘：{niche_label_zh} 常规工具清单与参数记录",
                14200,
                min(0.95, base_er * 1.1),
                "post-regular-1",
            ),
            (
                f"保姆级教程：3 步搭建个人专属 {niche_label_zh}（附配置模板）",
                26800,
                min(0.95, base_er * 1.8),
                "post-tutorial-2",
            ),
            (
                f"别再盲目堆人力了！实测 14 天：{niche_label_zh} 让团队产出翻 4.2 倍的底层真相",
                98500,
                min(0.95, base_er * 3.6),
                "post-outlier-3",
            ),
            (
                f"为什么 90% 的团队做不好 {niche_label_zh}？拆解 120 条爆款后我发现了 3 个反常识杠杆",
                164000,
                min(0.95, base_er * 4.4),
                "post-outlier-4",
            ),
        ]
    else:
        specs = [
            (
                f"Weekly roundup: practical notes on {niche_label_en} tooling",
                12800,
                min(0.95, base_er * 1.1),
                "post-regular-1",
            ),
            (
                f"Step-by-step tutorial: shipping production {niche_label_en} in 20 minutes",
                29400,
                min(0.95, base_er * 1.8),
                "post-tutorial-2",
            ),
            (
                f"Stop doing manual ops: we benchmarked 14 days of {niche_label_en} — 4.2x output gain",
                112000,
                min(0.95, base_er * 3.6),
                "post-outlier-3",
            ),
            (
                f"Why 90% of teams fail at {niche_label_en}: 3 contrarian levers from 120 viral audits",
                188000,
                min(0.95, base_er * 4.4),
                "post-outlier-4",
            ),
        ]

    generated: list[dict[str, Any]] = []
    for title, views, target_er, slug in specs:
        likes = max(1, int(round(views * target_er)))
        generated.append(
            {
                "title": title,
                "url": f"https://{competitor.platform}.example.com/{handle_slug}/{slug}",
                "views": views,
                "likes": likes,
                "engagement_rate": None,  # let scan_competitor compute likes / max(1, views)
            }
        )
    return generated


async def scan_competitor(
    db: AsyncSession,
    workspace_id: str,
    competitor: CompetitorAccount,
    posts_input: list[Any] | None = None,
) -> dict[str, Any]:
    """Ingest supplied posts (or 4 realistic niche posts) and compute outlier multipliers."""
    items: list[dict[str, Any]] = []
    if posts_input:
        for item in posts_input:
            if hasattr(item, "model_dump"):
                items.append(item.model_dump())
            elif isinstance(item, dict):
                items.append(dict(item))
    else:
        items = _generate_realistic_niche_posts(competitor)

    baseline = max(0.005, float(competitor.avg_engagement_rate or 0.05))
    created_posts: list[CompetitorPost] = []

    for item in items:
        title = str(item.get("title", "")).strip() or f"{competitor.display_name} Post"
        url = str(item.get("url", "") or "").strip()
        views = max(0, int(item.get("views", 10000) or 0))
        likes = max(0, int(item.get("likes", 0) or 0))
        raw_er = item.get("engagement_rate")
        if raw_er is None:
            engagement_rate = round(likes / max(1, views), 6)
        else:
            engagement_rate = round(max(0.0, float(raw_er)), 6)

        outlier_multiplier = round(engagement_rate / baseline, 2)
        post = CompetitorPost(
            workspace_id=workspace_id,
            competitor_id=competitor.id,
            platform=competitor.platform,
            title=title[:320],
            url=url[:1024],
            views=views,
            likes=likes,
            engagement_rate=engagement_rate,
            outlier_multiplier=outlier_multiplier,
            deconstruction_json={},
        )
        db.add(post)
        created_posts.append(post)

    competitor.last_scanned_at = utcnow()
    await db.flush()

    serialized = [serialize_competitor_post(p) for p in created_posts]
    outliers = [p for p in serialized if p["outlier_multiplier"] >= 3.0]
    return {
        "competitor": serialize_competitor(competitor, created_posts),
        "scanned_count": len(serialized),
        "outlier_count": len(outliers),
        "posts": serialized,
        "outliers": outliers,
    }


def _infer_hook_type(title: str) -> str:
    lower = (title or "").lower()
    if any(k in lower for k in ("别再", "反常识", "stop ", "contrarian", "mistake", "误区", "淘汰", "fail")):
        return "contrarian"
    if any(k in lower for k in ("教程", "保姆级", "指南", "step-by-step", "tutorial", "how to", "搭建", "攻略")):
        return "tutorial"
    if any(k in lower for k in ("为什么", "真相", "秘密", "why ", "secret", "揭秘", "到底", "背后")):
        return "suspense"
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|倍|天|小时|步|条|x|days|hours)", lower):
        return "data"
    return "data"


def _build_deterministic_deconstruction(post: CompetitorPost, niche: str) -> dict[str, Any]:
    hook_type = _infer_hook_type(post.title)
    is_china = post.platform in CHINA_PLATFORMS or bool(re.search(r"[\u4e00-\u9fff]", post.title or ""))

    if hook_type == "contrarian":
        title_formula = (
            "别再{OldHabit}了！实测{Duration}：{Topic}让{TargetAudience}实现{MetricLift}的底层真相"
            if is_china
            else "Stop {OldHabit}: {Duration} benchmark proving {Topic} drives {MetricLift} for {TargetAudience}"
        )
        emotion_curve = [0.84, 0.58, 0.76, 0.94, 0.89]
    elif hook_type == "tutorial":
        title_formula = (
            "保姆级实操：{StepCount}步搞定{Topic}，{TargetAudience}直接抄作业（附{AssetBonus}）"
            if is_china
            else "Step-by-step playbook: ship {Topic} in {StepCount} steps for {TargetAudience} (+ {AssetBonus})"
        )
        emotion_curve = [0.72, 0.68, 0.81, 0.90, 0.86]
    elif hook_type == "suspense":
        title_formula = (
            "为什么{Percent}的{TargetAudience}做不好{Topic}？拆解{SampleSize}个样本后的{Count}个关键发现"
            if is_china
            else "Why {Percent} of {TargetAudience} miss the mark on {Topic}: {Count} insights from {SampleSize} audits"
        )
        emotion_curve = [0.88, 0.65, 0.79, 0.95, 0.87]
    else:
        title_formula = (
            "实测{Duration}数据复盘：{Topic}实现{MetricLift}的{Count}个核心杠杆"
            if is_china
            else "Tested over {Duration}: {Count} levers behind a {MetricLift} jump in {Topic}"
        )
        emotion_curve = [0.80, 0.70, 0.83, 0.92, 0.88]

    hook_analysis = (
        f"该内容在 {post.platform} 达到 {post.outlier_multiplier}x 爆款倍率（互动率 {round(post.engagement_rate * 100, 2)}%，"
        f"{post.views} 曝光 / {post.likes} 点赞）。核心钩子属于 `{hook_type}` 型：开篇即制造认知反差或量化承诺，"
        f"用具体数字与可验证结果锁住前 3 秒注意力，随后用结构化拆解推动收藏与转发。"
        if is_china
        else f"Achieved {post.outlier_multiplier}x outlier lift on {post.platform} ({round(post.engagement_rate * 100, 2)}% ER, "
        f"{post.views} views / {post.likes} likes). Uses a `{hook_type}` opening hook combining concrete quantification "
        f"with high information density to maximize 3-second retention and save-to-view ratio."
    )

    storyboard_pacing = [
        {
            "beat": 1,
            "timestamp": "00:00-00:03",
            "stage": "Hook / 黄金3秒破冰",
            "visual": "高对比数据大字卡 + 核心结果前后对比画面",
            "objective": f"抛出 `{hook_type}` 核心冲突，止滑率拉升至头部区间",
        },
        {
            "beat": 2,
            "timestamp": "00:03-00:12",
            "stage": "Pain & Proof / 痛点共鸣与实测证据",
            "visual": "真实工作流录屏或关键指标截图特写",
            "objective": "用可验证数据建立专业可信度，消除受众怀疑",
        },
        {
            "beat": 3,
            "timestamp": "00:12-00:35",
            "stage": "Core Breakdown / 三段式方法论拆解",
            "visual": "信息图分步卡片（1-2-3 清晰编号与视觉锚点）",
            "objective": "高密度交付可复用框架，拉高完播与收藏意愿",
        },
        {
            "beat": 4,
            "timestamp": "00:35-00:48",
            "stage": "Payoff & CTA / 结论收束与评论互动",
            "visual": "一页总结清单 + 引导讨论的开放式提问卡",
            "objective": "触发评论区观点碰撞与二次传播",
        },
    ]

    replication_playbook = (
        f"1. 标题复用：沿用公式「{title_formula}」，替换为你所在 {niche} 细分场景的真实实测数字；\n"
        f"2. 开篇前 3 秒：直接给出量化结果对比，切忌铺垫背景，强化 `{hook_type}` 钩子张力；\n"
        f"3. 证据升级：补充至少 2 组一手案例/截图与品牌知识库术语，形成差异化护城河；\n"
        f"4. 合规与转化：发布前跑一次广告法与平台禁词体检，结尾用合规提问引导自然互动。"
    )

    return {
        "title_formula": title_formula,
        "hook_type": hook_type,
        "hook_analysis": hook_analysis,
        "storyboard_pacing": storyboard_pacing,
        "emotion_curve": emotion_curve,
        "replication_playbook": replication_playbook,
    }


def _normalize_deconstruction(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    hook_type = str(raw.get("hook_type", "")).strip().lower()
    if hook_type not in VALID_HOOK_TYPES:
        hook_type = fallback["hook_type"]

    title_formula = str(raw.get("title_formula", "")).strip() or fallback["title_formula"]
    hook_analysis = str(raw.get("hook_analysis", "")).strip() or fallback["hook_analysis"]

    pacing = raw.get("storyboard_pacing")
    if not isinstance(pacing, list) or len(pacing) != 4:
        pacing = fallback["storyboard_pacing"]

    curve_raw = raw.get("emotion_curve")
    emotion_curve: list[float] = []
    if isinstance(curve_raw, list) and len(curve_raw) == 5:
        try:
            emotion_curve = [round(max(0.0, min(1.0, float(v))), 3) for v in curve_raw]
        except (TypeError, ValueError):
            emotion_curve = []
    if len(emotion_curve) != 5:
        emotion_curve = fallback["emotion_curve"]

    playbook = raw.get("replication_playbook")
    if isinstance(playbook, list):
        playbook = "\n".join(str(x) for x in playbook if str(x).strip())
    playbook_str = str(playbook or "").strip() or fallback["replication_playbook"]

    return {
        "title_formula": title_formula,
        "hook_type": hook_type,
        "hook_analysis": hook_analysis,
        "storyboard_pacing": pacing,
        "emotion_curve": emotion_curve,
        "replication_playbook": playbook_str,
    }


async def deconstruct_competitor_post(
    db: AsyncSession,
    workspace_id: str,
    post: CompetitorPost,
) -> dict[str, Any]:
    """Reverse-engineer title formula, hook, 4-beat storyboard, 5-point emotion curve, and playbook."""
    competitor = await db.get(CompetitorAccount, post.competitor_id)
    niche = competitor.niche if competitor else "ai_tech"
    fallback = _build_deterministic_deconstruction(post, niche)

    prompt = (
        "Reverse-engineer this high-performing competitor social media post and return strict JSON with keys: "
        "title_formula (string), hook_type (one of data|contrarian|suspense|tutorial), hook_analysis (string), "
        "storyboard_pacing (array of 4 beat objects with beat, timestamp, stage, visual, objective), "
        "emotion_curve (array of 5 floats between 0.0 and 1.0), replication_playbook (string).\n"
        f"Platform: {post.platform}\nNiche: {niche}\nTitle: {post.title}\n"
        f"Views: {post.views}, Likes: {post.likes}, ER: {post.engagement_rate}, Outlier: {post.outlier_multiplier}x"
    )

    llm_res = await llm_gateway.complete(
        prompt,
        shared_prefix="You are a senior viral content strategist. Output valid JSON only.",
        tier="fast",
        db=db,
        workspace_id=workspace_id,
        fallback_fn=lambda: json.dumps(fallback, ensure_ascii=False),
    )

    parsed: dict[str, Any] = {}
    text = llm_res.get("text", "")
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            candidate = json.loads(match.group(0))
            if isinstance(candidate, dict):
                parsed = candidate
        except json.JSONDecodeError:
            parsed = {}

    deconstruction = _normalize_deconstruction(parsed, fallback)
    deconstruction["mode"] = llm_res.get("mode", "offline_fallback")
    deconstruction["outlier_multiplier"] = post.outlier_multiplier
    deconstruction["deconstructed_at"] = utcnow().isoformat()

    post.deconstruction_json = deconstruction
    await db.flush()
    return deconstruction


async def promote_post_to_viral_pattern(
    db: AsyncSession,
    workspace_id: str,
    post: CompetitorPost,
) -> dict[str, Any]:
    """Create a reusable ViralPattern from a competitor post and save post.promoted_pattern_id."""
    decon = post.deconstruction_json or {}
    if not decon.get("title_formula") or not decon.get("hook_type"):
        decon = await deconstruct_competitor_post(db, workspace_id, post)

    competitor = await db.get(CompetitorAccount, post.competitor_id)
    niche = competitor.niche if competitor else "ai_tech"
    visual_theme = PLATFORM_THEME_MAP.get(post.platform, "editorial_warm")

    pattern = ViralPattern(
        workspace_id=workspace_id,
        platform=post.platform,
        niche=niche,
        hook_type=decon.get("hook_type", "data"),
        title_formula=str(decon.get("title_formula", post.title))[:240],
        hook_template=str(decon.get("hook_analysis", post.title)),
        structure_json={
            "storyboard_pacing": decon.get("storyboard_pacing", []),
            "emotion_curve": decon.get("emotion_curve", []),
            "replication_playbook": decon.get("replication_playbook", ""),
            "source_competitor_post_id": post.id,
            "outlier_multiplier": post.outlier_multiplier,
        },
        visual_theme=visual_theme,
        avg_engagement_rate=max(0.01, round(float(post.engagement_rate or 0.08), 4)),
    )
    db.add(pattern)
    await db.flush()

    post.promoted_pattern_id = pattern.id
    await db.flush()

    return {
        "post_id": post.id,
        "promoted_pattern_id": pattern.id,
        "pattern": {
            "id": pattern.id,
            "platform": pattern.platform,
            "niche": pattern.niche,
            "hook_type": pattern.hook_type,
            "title_formula": pattern.title_formula,
            "hook_template": pattern.hook_template,
            "structure": pattern.structure_json,
            "visual_theme": pattern.visual_theme,
            "avg_engagement_rate": pattern.avg_engagement_rate,
        },
    }


async def convert_post_to_cluster(
    db: AsyncSession,
    workspace_id: str,
    post: CompetitorPost,
) -> dict[str, Any]:
    """Ingest a competitor outlier post into the EventCluster pool via ingest_signal."""
    competitor = await db.get(CompetitorAccount, post.competitor_id)
    niche = competitor.niche if competitor else "ai_tech"
    author = competitor.display_name if competitor else f"Competitor ({post.platform})"
    is_china = post.platform in CHINA_PLATFORMS or bool(re.search(r"[\u4e00-\u9fff]", post.title or ""))

    decon = post.deconstruction_json or {}
    decon_note = ""
    if decon.get("hook_analysis"):
        decon_note = f"\nHook Analysis: {decon['hook_analysis']}\nTitle Formula: {decon.get('title_formula', '')}"

    content = (
        f"Competitor Outlier Signal from {author} ({post.platform}). "
        f"Views: {post.views}, Likes: {post.likes}, Engagement Rate: {round(post.engagement_rate * 100, 2)}%, "
        f"Outlier Multiplier: {post.outlier_multiplier}x."
        f"{decon_note}"
    )
    post_url = post.url or f"https://competitor.omnimedia.local/{post.platform}/{post.id}"
    heat_score = round(min(98.0, max(75.0, 72.0 + post.outlier_multiplier * 6.5)), 1)

    signal, cluster, is_new = await ingest_signal(
        db,
        workspace_id,
        title=post.title,
        url=post_url,
        content=content,
        author=author,
        language="zh" if is_china else "en",
        region="china" if is_china else "global",
        niche=niche,
        media_type="video" if post.platform in VIDEO_PLATFORMS else "article",
        heat_score=heat_score,
        metadata={
            "origin": "competitor_radar",
            "competitor_id": post.competitor_id,
            "competitor_post_id": post.id,
            "outlier_multiplier": post.outlier_multiplier,
        },
    )

    return {
        "post_id": post.id,
        "is_new": is_new,
        "signal": {
            "id": signal.id,
            "cluster_id": cluster.id,
            "title": signal.title,
            "url": signal.url,
            "heat_score": signal.heat_score,
        },
        "cluster": {
            "id": cluster.id,
            "canonical_title": cluster.canonical_title,
            "summary": cluster.summary,
            "niche": cluster.niche,
            "resonance_score": cluster.resonance_score,
            "signal_count": cluster.signal_count,
            "status": cluster.status,
        },
    }
