"""Idempotent first-boot bootstrap: default Workspace, Admin user, API key, global+China sources, viral patterns, accounts, pipelines."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import BASE_DIR, get_settings
from ..core.security import encrypt_json_secret, generate_api_key, hash_password
from ..models import (
    Account,
    ApiKey,
    Pipeline,
    PromptVersion,
    Source,
    User,
    ViralPattern,
    Workspace,
    utcnow,
)
from .ingestion import ingest_signal


async def ensure_bootstrap_data(db: AsyncSession) -> dict[str, str]:
    """Initialize default workspace, admin account, API key, and rich v2.0 showcase data if DB is empty."""
    settings = get_settings()
    ws_res = await db.execute(select(Workspace).where(Workspace.slug == "flagship"))
    ws = ws_res.scalar_one_or_none()
    if ws is not None:
        return {"workspace_id": ws.id, "bootstrapped": "existing"}

    ws = Workspace(name="OmniMedia 旗舰编辑部", slug="flagship", plan="private_flagship")
    db.add(ws)
    await db.flush()

    admin = User(
        workspace_id=ws.id,
        username=settings.bootstrap_admin_username,
        email="admin@omnimedia.local",
        password_hash=hash_password(settings.bootstrap_admin_password),
        role="admin",
    )
    db.add(admin)
    await db.flush()

    raw_key, key_prefix, key_hash = generate_api_key()
    api_key = ApiKey(
        workspace_id=ws.id,
        user_id=admin.id,
        name="Bootstrap Admin MCP/CLI Key",
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=["read", "write", "mcp", "publish", "admin"],
    )
    db.add(api_key)

    key_file = BASE_DIR / "data" / ".bootstrap_api_key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(raw_key, encoding="utf-8")

    # Seed Global + China Sources
    seed_sources = [
        ("Hacker News Frontpage", "global", "hackernews", "https://hnrss.org/frontpage", "en", "ai_tech", 20, 1.3),
        ("GitHub AI Trending", "global", "github_trending", "https://github.com/trending", "en", "ai_tech", 30, 1.25),
        ("arXiv cs.AI Daily", "global", "arxiv", "https://rss.arxiv.org/rss/cs.AI", "en", "ai_tech", 60, 1.2),
        ("Product Hunt Tech", "global", "producthunt", "https://www.producthunt.com/feed", "en", "saas_growth", 45, 1.1),
        ("X / AI Founders List", "global", "x_twitter", "https://x.com/i/lists/ai-founders", "en", "ai_tech", 15, 1.35),
        ("YouTube AI Breakdown", "global", "youtube", "https://www.youtube.com/feeds/videos.xml?channel_id=UCbfYPyITQ-7l4upoX8nvctg", "en", "ai_tech", 60, 1.15),
        ("微博科技热榜", "china", "weibo_hot", "https://s.weibo.com/top/summary", "zh", "ai_tech", 15, 1.1),
        ("知乎热榜 · 科技数码", "china", "zhihu_hot", "https://www.zhihu.com/hot", "zh", "ai_tech", 20, 1.2),
        ("抖音热点宝 · AI 效率", "china", "douyin_hot", "https://trendinsight.oceanengine.com/", "zh", "creator_growth", 20, 1.15),
        ("36氪快讯 · 人工智能", "china", "kr36", "https://36kr.com/feed", "zh", "ai_tech", 25, 1.2),
        ("小红书垂类热搜词", "china", "xiaohongshu", "https://www.xiaohongshu.com/explore", "zh", "creator_growth", 30, 1.25),
        ("B站科技区热门", "china", "bilibili", "https://www.bilibili.com/v/popular/all", "zh", "ai_tech", 30, 1.15),
    ]
    created_sources: list[Source] = []
    for name, region, stype, url, lang, niche, interval, weight in seed_sources:
        src = Source(
            workspace_id=ws.id,
            name=name,
            region=region,
            source_type=stype,
            url=url,
            language=lang,
            niche=niche,
            poll_interval_minutes=interval,
            weight=weight,
        )
        db.add(src)
        created_sources.append(src)
    await db.flush()

    # Seed Viral Patterns (RAG Library)
    seed_patterns = [
        ("xiaohongshu", "ai_tech", "data", "实测 {N} 小时！把海外爆火的 {Topic} 搬回国内有多香？", "先放实测对比图：效率直接拉满 6 倍，避坑指南在图 3。", "editorial_warm", 0.118),
        ("douyin", "ai_tech", "contrarian", "别再手动剪辑了！{Topic} 正在悄悄淘汰 90% 的传统运营", "前 3 秒直接甩出成品对比画面，再拆解 3 步自动化工作流。", "tech_blueprint", 0.132),
        ("wechat_mp", "ai_tech", "suspense", "深度复盘：为什么头部团队都在押注 {Topic}？", "从 3 份海外一手报告交叉核验，拆清底层架构与商业闭环。", "minimal_ink", 0.096),
        ("x_twitter", "ai_tech", "data", "We tested {Topic} across 6 platforms. Here are the exact numbers (Thread):", "1/ Concrete benchmark numbers first, architecture diagram second, open playbook third.", "data_brief", 0.104),
        ("bilibili", "ai_tech", "tutorial", "保姆级硬核拆解：{Topic} 从 0 到 1 私有化落地实测", "不废话直接跑压测与真机演示，附开源配置清单。", "tech_blueprint", 0.112),
    ]
    for plat, niche, htype, formula, tpl, theme, er in seed_patterns:
        db.add(
            ViralPattern(
                workspace_id=ws.id,
                platform=plat,
                niche=niche,
                hook_type=htype,
                title_formula=formula,
                hook_template=tpl,
                visual_theme=theme,
                avg_engagement_rate=er,
            )
        )

    # Seed Multi-Platform Accounts with 3-Mode Fallback Chains
    seed_accounts = [
        ("xiaohongshu", "china", "@omni_ai_lab", "星际效率实验室（小红书）", ["chrome_ext", "chrome_cdp", "mobile_emu"], "auto", "小红书资深 AI 效率博主，偏好高颜值 3:4 杂志风卡片与数据对比，克制不浮夸。"),
        ("douyin", "china", "@omni_growth_dy", "全媒增长研究所（抖音）", ["chrome_cdp", "mobile_emu"], "auto", "抖音硬核科技口播号，前 3 秒反差抛结论，节奏紧凑信息密度高。"),
        ("wechat_mp", "china", "omni_editorial_mp", "硅谷与东岸深度简报（公众号）", ["api", "chrome_cdp"], "draft", "深度科技商业主笔，严守多源事实核验，拒绝空泛 AI 腔。"),
        ("bilibili", "china", "UP_OmniStudio", "全媒架构师（B站）", ["chrome_cdp", "mobile_emu"], "auto", "B站工程向硬核 UP 主，善用实测基准和清晰分镜讲透复杂系统。"),
        ("x_twitter", "global", "@OmniMediaOS", "OmniMedia Global (X)", ["api", "chrome_cdp"], "auto", "Sharp, concise tech analyst writing high-signal English threads with verified sources."),
        ("youtube", "global", "@OmniMediaShorts", "OmniMedia Shorts (YouTube)", ["api", "chrome_cdp"], "auto", "Fast-paced 45s tech explainer Shorts with crisp bilingual visuals."),
    ]
    created_accounts: list[Account] = []
    for plat, region, handle, dname, chain, pmode, persona in seed_accounts:
        acc = Account(
            workspace_id=ws.id,
            platform=plat,
            region=region,
            handle=handle,
            display_name=dname,
            driver_chain_json=chain,
            publish_mode=pmode,
            daily_limit=12,
            session_status="healthy",
            session_expires_at=utcnow() + timedelta(days=18),
            credentials_encrypted=encrypt_json_secret({"initialized": True, "platform": plat}),
            chrome_profile=f"profile_{plat}",
            adb_device_id="emulator-5554" if region == "china" else "",
            persona_prompt=persona,
            auto_engage_enabled=True,
            warmup_enabled=(plat in {"xiaohongshu", "douyin"}),
        )
        db.add(acc)
        created_accounts.append(acc)
    await db.flush()

    for acc in created_accounts:
        db.add(
            PromptVersion(
                workspace_id=ws.id,
                account_id=acc.id,
                version_number=1,
                persona_prompt=acc.persona_prompt,
                source_weights_json={s.id: s.weight for s in created_sources[:4]},
                rationale="初始旗舰编辑部人设基线 v1",
                metrics_baseline_json={"avg_er": 0.088, "total_views": 0},
                is_active=True,
            )
        )

    # Seed Automated Pipelines
    db.add(
        Pipeline(
            workspace_id=ws.id,
            name="外转中 · 硅谷前沿信息差全自动矩阵",
            description="抓取海外 HN/GitHub/X/arXiv 高共振事件 -> 深度中文改写 -> 同步产出小红书 3:4 卡片 + 抖音短视频 + 公众号长文",
            source_ids_json=[s.id for s in created_sources if s.region == "global"],
            target_account_ids_json=[a.id for a in created_accounts if a.region == "china"][:3],
            target_languages_json=["zh"],
            modalities_json=["image_cards", "short_video", "long_article"],
            schedule_cron="0 */2 * * *",
            breaking_sprint_enabled=True,
            ab_testing_enabled=True,
            ab_variants_count=2,
            quality_threshold=85,
            theme="editorial_warm",
        )
    )
    db.add(
        Pipeline(
            workspace_id=ws.id,
            name="同源双语 · 全球科技出海矩阵 (X + YouTube Shorts)",
            description="汇总国内外高热信号 -> 同步输出英文深度 Thread 与 YouTube Shorts 动效短视频",
            source_ids_json=[s.id for s in created_sources[:6]],
            target_account_ids_json=[a.id for a in created_accounts if a.region == "global"],
            target_languages_json=["en"],
            modalities_json=["thread", "short_video"],
            schedule_cron="30 */3 * * *",
            breaking_sprint_enabled=True,
            ab_testing_enabled=True,
            ab_variants_count=2,
            quality_threshold=85,
            theme="tech_blueprint",
        )
    )

    # Seed 2 initial high-signal EventClusters (one with multi-source resonance >= 91 ready for Breaking Sprint!)
    await ingest_signal(
        db,
        ws.id,
        title="Open-Weight Multimodal Agent Stack Cuts Production Latency by 68% with Parallel DAG Execution",
        url="https://news.ycombinator.com/item?id=42900101",
        content=(
            "Benchmark report published today shows combining Prompt Prefix Caching, parallel DAG media rendering, "
            "and a 3-role editorial verification gate reduces end-to-end content factory latency by 68% while lifting factual accuracy to 92.4%."
        ),
        author="Hacker News Frontpage",
        language="en",
        region="global",
        niche="ai_tech",
        heat_score=84.0,
        source_id=created_sources[0].id,
    )
    # Second corroborating signal on same topic -> semantic clustering merges and pushes resonance > 90!
    await ingest_signal(
        db,
        ws.id,
        title="Open-Weight Multimodal Agent Stack Parallel DAG Execution Cuts Latency 68% in 2026 Benchmarks",
        url="https://github.com/trending/multimodal-dag-agents",
        content=(
            "GitHub Trending #1 repo confirms 68% latency drop and 92.4% verification accuracy across multi-platform media pipelines, "
            "attracting 4,800 stars in 12 hours."
        ),
        author="GitHub AI Trending",
        language="en",
        region="global",
        niche="ai_tech",
        heat_score=88.0,
        source_id=created_sources[1].id,
    )
    await ingest_signal(
        db,
        ws.id,
        title="国内 AI 自媒体矩阵转向本地加密伴侣 + 云端 DAG 混排架构，单人日产 40 条图文视频",
        url="https://36kr.com/p/20261213-omni-mcn-os",
        content=(
            "据 36氪调研，2026 年头部 AI MCN 团队全面采用地域网络隔离 + 本地 AES-GCM 插件 + 自动风控接管架构，"
            "账号封禁率下降 85%，24 小时平均互动率提升至 9.4%。"
        ),
        author="36氪快讯",
        language="zh",
        region="china",
        niche="creator_growth",
        heat_score=83.0,
        source_id=created_sources[9].id,
    )

    await db.commit()
    return {"workspace_id": ws.id, "bootstrapped": "created", "api_key": raw_key}
