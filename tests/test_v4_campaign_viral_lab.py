"""Comprehensive end-to-end tests for OmniMedia Studio v4.0 Track 2:
Creative Template Marketplace, One-Click Campaign Studio, 6-Axis Viral Hook Lab & v4 Visuals.
"""
from __future__ import annotations

from datetime import datetime

import pytest
import pytest_asyncio
from sqlalchemy import select

from backend.app.api.studio_v4 import router as studio_v4_router
from backend.app.database import get_session_factory
from backend.app.models import AuditLog, ContentVariant, PublishJob


@pytest_asyncio.fixture(scope="session", autouse=True)
async def mount_v4_router(test_env):
    """Mount studio_v4.router onto the FastAPI app without modifying backend/app/main.py."""
    app = test_env["app"]
    existing_paths = {getattr(r, "path", "") for r in app.routes}
    if "/api/v4/templates" not in existing_paths:
        app.include_router(studio_v4_router)
    yield


@pytest.mark.asyncio
async def test_builtin_templates_seeding_and_crud(client, api_key):
    headers = {"X-API-Key": api_key}

    # 1. Auto-seed 10 curated built-in templates on first list
    r1 = await client.get("/api/v4/templates", headers=headers)
    assert r1.status_code == 200, r1.text
    templates = r1.json()
    assert len(templates) == 10
    assert all(t["is_builtin"] is True for t in templates)

    categories = {t["category"] for t in templates}
    expected_cats = {
        "xiaohongshu_growth",
        "douyin_viral",
        "wechat_deep",
        "global_thread",
        "bilingual_launch",
        "product_review",
    }
    assert expected_cats.issubset(categories)

    for tpl in templates:
        assert tpl["hook_formula"]
        assert tpl["prompt_template"]
        assert "platforms" in tpl["structure"]
        assert "modalities" in tpl["structure"]
        assert "infographic_layout" in tpl["structure"]
        assert "expected_er" in tpl["sample_metrics"]
        assert "avg_saves" in tpl["sample_metrics"]
        assert "turnaround_sec" in tpl["sample_metrics"]

    # 2. Idempotent second list keeps exact count 10
    r2 = await client.get("/api/v4/templates", headers=headers)
    assert r2.status_code == 200
    assert len(r2.json()) == 10

    # 3. Category filter works
    r_cat = await client.get("/api/v4/templates?category=xiaohongshu_growth", headers=headers)
    assert r_cat.status_code == 200
    assert len(r_cat.json()) >= 2
    assert all(t["category"] == "xiaohongshu_growth" for t in r_cat.json())

    # 4. Create custom template
    r_create = await client.post(
        "/api/v4/templates",
        headers=headers,
        json={
            "name": "自定义·AI工具效率对比卡",
            "category": "product_review",
            "platform": "xiaohongshu",
            "modality": "image_cards",
            "theme": "azure_prism",
            "hook_formula": "实测 5 款 {Topic}，效率提升 3 倍的唯一选择拆解",
            "structure": {
                "platforms": ["xiaohongshu"],
                "modalities": ["image_cards"],
                "infographic_layout": "comparison_chart",
                "card_count": 3,
            },
            "prompt_template": "围绕 {topic} 做横向评测并输出可执行建议。",
            "sample_metrics": {"expected_er": 0.115, "avg_saves": 1200, "turnaround_sec": 17},
        },
    )
    assert r_create.status_code == 200, r_create.text
    created = r_create.json()
    assert created["is_builtin"] is False
    assert created["name"] == "自定义·AI工具效率对比卡"

    r_after_create = await client.get("/api/v4/templates", headers=headers)
    assert len(r_after_create.json()) == 11

    # 5. Delete custom template + 404 on missing template
    r_del = await client.delete(f"/api/v4/templates/{created['id']}", headers=headers)
    assert r_del.status_code == 200
    assert r_del.json()["ok"] is True

    r_del_missing = await client.delete("/api/v4/templates/tpl_nonexistent_xyz", headers=headers)
    assert r_del_missing.status_code == 404

    r_final = await client.get("/api/v4/templates", headers=headers)
    assert len(r_final.json()) == 10


@pytest.mark.asyncio
async def test_six_axis_viral_scoring_and_history(client, api_key):
    headers = {"X-API-Key": api_key}

    # Weak copy with multiple banned words, no concrete numbers, wall-of-text, no tags
    weak_resp = await client.post(
        "/api/v4/viral-lab/score",
        headers=headers,
        json={
            "platform": "xiaohongshu",
            "title": "全网第一！史上最牛工具加微信私信领钱",
            "body": "这个工具真的非常好用保证赚钱100%有效大家快来看看吧没有别的废话就是很好用快点来体验一下这个东西吧非常棒非常好",
            "hashtags": [],
            "save_record": True,
        },
    )
    assert weak_resp.status_code == 200, weak_resp.text
    weak = weak_resp.json()

    expected_dims = {
        "hook_curiosity",
        "data_density",
        "readability",
        "platform_fit",
        "compliance_safety",
        "emotional_resonance",
    }
    assert set(weak["dimensions"].keys()) == expected_dims
    assert weak["compliance_summary"]["passed"] is False
    assert weak["compliance_summary"]["block_count"] >= 3
    assert weak["dimensions"]["compliance_safety"] <= 20.0
    assert len(weak["suggestions"]) >= 3

    # High-data clean structured copy tuned for Xiaohongshu
    strong_resp = await client.post(
        "/api/v4/viral-lab/score",
        headers=headers,
        json={
            "platform": "xiaohongshu",
            "title": "实测14天！AI工作流提效68%清单",
            "body": (
                "先说反直觉结论：为什么 90% 的团队做内容总卡在反复返工？我们连续 14 天实测了 30 个真实项目，"
                "把端到端耗时下降了 68%，收藏率拉升 2.4 倍。\n\n"
                "1. 核心数据对比：传统人工流程单条耗时 3.5 小时，DAG 并发工作流压缩到 18 分钟，事实准确率达 92.4%。\n\n"
                "2. 直接抄作业的 3 步打法：先用多源信源（https://github.com/trending ）冻结证据包，"
                "再并行渲染 3:4 信息图和竖屏视频，最后做合规体检避坑。\n\n"
                "3. 帮你省下每周 12 小时重复劳动！建议先收藏这份清单，评论区聊聊你的团队最头疼哪一步？"
            ),
            "hashtags": ["#AI效率", "#内容工厂", "#工作流实测", "#自媒体增长"],
            "save_record": True,
        },
    )
    assert strong_resp.status_code == 200, strong_resp.text
    strong = strong_resp.json()

    assert strong["compliance_summary"]["passed"] is True
    assert strong["compliance_summary"]["block_count"] == 0
    assert strong["dimensions"]["compliance_safety"] == 100.0
    assert strong["dimensions"]["data_density"] >= 82.0
    assert strong["dimensions"]["hook_curiosity"] >= 80.0
    assert strong["dimensions"]["platform_fit"] >= 82.0
    assert strong["overall_score"] >= 84.0
    assert strong["grade"] in {"S", "A+"}

    # Big quantitative gap between strong clean copy and weak banned-word copy
    assert strong["overall_score"] - weak["overall_score"] >= 30.0

    # Verify history persisted both records
    hist_resp = await client.get("/api/v4/viral-lab/history?limit=10", headers=headers)
    assert hist_resp.status_code == 200
    history = hist_resp.json()
    ids = {item["id"] for item in history}
    assert weak["id"] in ids
    assert strong["id"] in ids


@pytest.mark.asyncio
async def test_one_click_campaign_launch_and_hooks_and_visual_v4(client, api_key):
    headers = {"X-API-Key": api_key}

    # Fetch built-in templates to use one in the one-click campaign
    tpl_resp = await client.get("/api/v4/templates", headers=headers)
    assert tpl_resp.status_code == 200
    tpl_xhs = next(t for t in tpl_resp.json() if t["category"] == "xiaohongshu_growth")
    initial_usage = tpl_xhs["usage_count"]

    # 1. Full One-Click Campaign Launch (all 5 steps enabled!)
    launch_resp = await client.post(
        "/api/v4/campaigns/launch",
        headers=headers,
        json={
            "name": "Prism Atelier v4 首发实测战役",
            "template_id": tpl_xhs["id"],
            "platforms": ["xiaohongshu", "douyin"],
            "modalities": ["image_cards", "short_video"],
            "target_language": "zh",
            "theme": "coral_sunset",
            "render_infographic": True,
            "infographic_layout": "comparison_chart",
            "auto_fix_compliance": True,
            "auto_schedule": True,
        },
    )
    assert launch_resp.status_code == 200, launch_resp.text
    data = launch_resp.json()

    assert data["campaign"]["name"] == "Prism Atelier v4 首发实测战役"
    assert data["campaign"]["template_id"] == tpl_xhs["id"]
    assert data["campaign"]["status"] == "completed"
    assert data["master"]["id"].startswith("mst_")
    assert len(data["variants"]) == 2
    assert data["viral_score_avg"] > 0
    assert data["auto_scheduled_count"] >= 2

    # Verify 5-step trace
    trace_by_step = {s["step"]: s for s in data["steps_trace"]}
    for step_name in ("produce_dag", "infographic", "compliance_autofix", "viral_scoring", "auto_schedule"):
        assert step_name in trace_by_step
        assert trace_by_step[step_name]["status"] == "completed"

    # Verify infographic appended to primary image variant
    xhs_variant = next(v for v in data["variants"] if v["platform"] == "xiaohongshu")
    infographic_assets = [a for a in xhs_variant["media_assets"] if a.get("kind") == "infographic"]
    assert len(infographic_assets) >= 1
    assert infographic_assets[0]["signed_url"]

    # Verify CampaignRun listed in GET /api/v4/campaigns
    camps_resp = await client.get("/api/v4/campaigns", headers=headers)
    assert camps_resp.status_code == 200
    camp_ids = {c["id"] for c in camps_resp.json()}
    assert data["campaign"]["id"] in camp_ids

    # Verify template usage_count incremented
    tpl_after = await client.get("/api/v4/templates", headers=headers)
    updated_tpl = next(t for t in tpl_after.json() if t["id"] == tpl_xhs["id"])
    assert updated_tpl["usage_count"] == initial_usage + 1

    # Verify scheduled PublishJobs exist in DB and are spaced >= 40 minutes apart
    factory = get_session_factory()
    async with factory() as db:
        job_ids = [j["job_id"] for j in data["scheduled_jobs"]]
        rows = (await db.execute(select(PublishJob).where(PublishJob.id.in_(job_ids)))).scalars().all()
        assert len(rows) == data["auto_scheduled_count"]
        times = sorted(j.scheduled_at for j in rows)
        for i in range(1, len(times)):
            delta_min = (times[i] - times[i - 1]).total_seconds() / 60.0
            assert delta_min >= 40.0

    # 2. Generate 5 viral hooks across all 5 styles, sorted descending by predicted_score
    hooks_resp = await client.post(
        "/api/v4/viral-lab/generate-hooks",
        headers=headers,
        json={
            "variant_id": xhs_variant["id"],
            "platform": "xiaohongshu",
            "topic": "DAG 并发内容工厂提效 68%",
            "current_title": xhs_variant["title"],
            "target_language": "zh",
            "count": 5,
        },
    )
    assert hooks_resp.status_code == 200, hooks_resp.text
    hooks_data = hooks_resp.json()
    hooks = hooks_data["hooks"]
    assert len(hooks) == 5
    assert {h["style"] for h in hooks} == {"data", "contrarian", "suspense", "story", "checklist"}
    scores = [h["predicted_score"] for h in hooks]
    assert scores == sorted(scores, reverse=True)
    assert all(s > 0 for s in scores)

    # 3. Apply top winning hook to the real variant & verify DB + AuditLog
    winner = hooks[0]
    apply_resp = await client.post(
        f"/api/v4/viral-lab/variants/{xhs_variant['id']}/apply-hook",
        headers=headers,
        json={
            "title": winner["title"],
            "hook_opening": winner["hook_opening"],
        },
    )
    assert apply_resp.status_code == 200, apply_resp.text
    applied = apply_resp.json()
    assert applied["ok"] is True
    assert applied["title"] == winner["title"]
    assert applied["body"].startswith(winner["hook_opening"])
    assert applied["audit_id"].startswith("aud_")

    async with factory() as db:
        db_var = await db.get(ContentVariant, xhs_variant["id"])
        assert db_var is not None
        assert db_var.title == winner["title"]
        assert db_var.body.startswith(winner["hook_opening"])
        audit = await db.get(AuditLog, applied["audit_id"])
        assert audit is not None
        assert audit.action == "viral_lab.hook_applied"

    # 4. Render v4 vibrant visual (dynamic Track 1 import or clean infographic fallback)
    assets_before = len(xhs_variant["media_assets"])
    render_v4_resp = await client.post(
        f"/api/v4/visuals/variants/{xhs_variant['id']}/render-v4",
        headers=headers,
        json={
            "layout": "radar_scorecard",
            "theme": "coral_sunset",
            "title": winner["title"],
            "subtitle": "6维爆款潜质雷达评分卡",
            "dimensions": winner["dimensions"],
            "overall_score": winner["predicted_score"],
            "watermark_text": "OmniMedia v4.0",
            "anti_dup": True,
        },
    )
    assert render_v4_resp.status_code == 200, render_v4_resp.text
    v4_vis = render_v4_resp.json()
    assert v4_vis["ok"] is True
    assert v4_vis["variant_id"] == xhs_variant["id"]
    assert v4_vis["layout"] == "radar_scorecard"
    assert v4_vis["theme"] == "coral_sunset"
    assert v4_vis["asset"]["storage_key"]
    assert v4_vis["asset"]["signed_url"]

    async with factory() as db:
        db_var = await db.get(ContentVariant, xhs_variant["id"])
        assert db_var is not None
        assert len(db_var.media_assets_json or []) == assets_before + 1

    # 5. Also verify quote_poster layout on render-v4
    quote_resp = await client.post(
        f"/api/v4/visuals/variants/{xhs_variant['id']}/render-v4",
        headers=headers,
        json={
            "layout": "quote_poster",
            "theme": "azure_prism",
            "title": "DAG 并发内容工厂实战金句",
            "quote": "多源证据核验 + 并行出片，把单条生产耗时压缩 68%。",
            "watermark_text": "Prism Atelier",
        },
    )
    assert quote_resp.status_code == 200, quote_resp.text
    assert quote_resp.json()["ok"] is True
    assert quote_resp.json()["asset"]["signed_url"]


@pytest.mark.asyncio
async def test_english_hooks_and_platform_specific_scoring(client, api_key):
    headers = {"X-API-Key": api_key}

    # English X-thread viral scoring
    en_score = await client.post(
        "/api/v4/viral-lab/score",
        headers=headers,
        json={
            "platform": "x_twitter",
            "title": "Why 82% of AI teams rebuilt their DAG content stack (68% faster)",
            "body": (
                "1/ Benchmark first: our 14-day test cut content latency by 68% and boosted accuracy to 92.4%.\n\n"
                "2/ Stop rebuilding templates manually — verified source: https://news.ycombinator.com/item?id=42900101\n\n"
                "3/ Save & bookmark this 3-step playbook for your growth team! #AI #CreatorEconomy #Growth"
            ),
            "hashtags": ["#AI", "#CreatorEconomy", "#Growth"],
            "save_record": False,
        },
    )
    assert en_score.status_code == 200, en_score.text
    en_data = en_score.json()
    assert en_data["id"] is None  # save_record=False did not persist
    assert en_data["overall_score"] >= 82.0
    assert en_data["dimensions"]["platform_fit"] >= 82.0
    assert en_data["compliance_summary"]["passed"] is True

    # English 5-style viral hook generation
    en_hooks_resp = await client.post(
        "/api/v4/viral-lab/generate-hooks",
        headers=headers,
        json={
            "platform": "x_twitter",
            "topic": "Parallel DAG Content Factory",
            "target_language": "en",
            "count": 5,
        },
    )
    assert en_hooks_resp.status_code == 200, en_hooks_resp.text
    en_hooks = en_hooks_resp.json()["hooks"]
    assert len(en_hooks) == 5
    assert [h["predicted_score"] for h in en_hooks] == sorted(
        [h["predicted_score"] for h in en_hooks], reverse=True
    )

