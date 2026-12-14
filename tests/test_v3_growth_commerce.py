"""Comprehensive test suite for OmniMedia Studio v3.0 Growth Commerce, ROI, Calendar & Collab Audit."""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.app.api import commerce_calendar
from backend.app.database import get_session_factory
from backend.app.models import (
    Account,
    ContentVariant,
    MasterContent,
    MetricSnapshot,
    PublishJob,
    new_id,
    utcnow,
)


@pytest_asyncio.fixture(scope="module")
async def v3_app(test_env):
    """Mount v3 commerce_calendar routers on the FastAPI app in-memory without editing main.py."""
    app = test_env["app"]
    existing_paths = {getattr(route, "path", "") for route in app.routes}
    if "/api/v3/commerce/roi-summary" not in existing_paths:
        app.include_router(commerce_calendar.router)
    if "/r/{short_code}" not in existing_paths:
        app.include_router(commerce_calendar.redirect_router)
    return app


@pytest_asyncio.fixture
async def v3_client(v3_app):
    transport = ASGITransport(app=v3_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture(scope="module")
async def seeded_entities(test_env):
    """Create workspace-scoped MasterContent, ContentVariants, PublishJobs, and MetricSnapshot."""
    ws_id = test_env["boot"]["workspace_id"]
    factory = get_session_factory()
    async with factory() as db:
        accounts = list(
            (
                await db.execute(
                    select(Account)
                    .where(Account.workspace_id == ws_id)
                    .order_by(Account.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        assert len(accounts) >= 2
        acc_xhs = accounts[0]
        acc_dy = accounts[1]

        master = MasterContent(
            workspace_id=ws_id,
            title="AI Agent Studio 2026 Growth Playbook",
            thesis="Multi-platform DAG pipelines double creator output while cutting per-post cost by 60%.",
            body_markdown="## Executive Summary\nVerified benchmark numbers across 6 channels.",
            evidence_pack_json=[{"url": "https://example.com/bench", "claim": "60% cost reduction"}],
            language="zh",
            status="frozen",
            quality_score=93.5,
        )
        db.add(master)
        await db.flush()

        variant_a = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform=acc_xhs.platform,
            target_language="zh",
            modality="image_cards",
            ab_group="A",
            ab_hook_style="data",
            title="实测 72 小时：AI 矩阵把单篇成本压低 60%",
            body="完整数据拆解与落地清单。",
            hashtags_json=["#AI增长", "#自媒体矩阵"],
            quality_score=91.0,
            status="ready",
            cost_usd=0.0,
        )
        variant_b = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform=acc_dy.platform,
            target_language="zh",
            modality="short_video",
            ab_group="B",
            ab_hook_style="contrarian",
            title="别再手工做内容了：3 步跑通全自动矩阵",
            body="45 秒硬核口播脚本。",
            hashtags_json=["#短视频自动化"],
            quality_score=89.5,
            status="ready",
            cost_usd=0.0,
        )
        db.add_all([variant_a, variant_b])
        await db.flush()

        base_day = (utcnow() + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
        job_1 = PublishJob(
            workspace_id=ws_id,
            idempotency_key=f"v3_cal_{new_id('k1')}",
            variant_id=variant_a.id,
            account_id=acc_xhs.id,
            platform=acc_xhs.platform,
            status="queued",
            scheduled_at=base_day,
        )
        job_2 = PublishJob(
            workspace_id=ws_id,
            idempotency_key=f"v3_cal_{new_id('k2')}",
            variant_id=variant_a.id,
            account_id=acc_xhs.id,
            platform=acc_xhs.platform,
            status="queued",
            scheduled_at=base_day + timedelta(hours=3),
        )
        job_3_other_acc = PublishJob(
            workspace_id=ws_id,
            idempotency_key=f"v3_cal_{new_id('k3')}",
            variant_id=variant_b.id,
            account_id=acc_dy.id,
            platform=acc_dy.platform,
            status="queued",
            scheduled_at=base_day + timedelta(minutes=10),
        )
        job_4_cancelled = PublishJob(
            workspace_id=ws_id,
            idempotency_key=f"v3_cal_{new_id('k4')}",
            variant_id=variant_a.id,
            account_id=acc_xhs.id,
            platform=acc_xhs.platform,
            status="cancelled",
            scheduled_at=base_day + timedelta(minutes=5),
        )
        db.add_all([job_1, job_2, job_3_other_acc, job_4_cancelled])
        await db.flush()

        snap = MetricSnapshot(
            workspace_id=ws_id,
            publish_job_id=job_1.id,
            account_id=acc_xhs.id,
            platform=acc_xhs.platform,
            horizon="24h",
            views=12500,
            likes=980,
            comments=142,
            shares=210,
            saves=640,
            engagement_rate=0.1578,
        )
        db.add(snap)
        await db.commit()

        return {
            "workspace_id": ws_id,
            "acc_xhs": acc_xhs.id,
            "acc_dy": acc_dy.id,
            "acc_xhs_platform": acc_xhs.platform,
            "master_id": master.id,
            "variant_a_id": variant_a.id,
            "variant_b_id": variant_b.id,
            "job_1_id": job_1.id,
            "job_2_id": job_2.id,
            "job_3_id": job_3_other_acc.id,
            "job_4_cancelled_id": job_4_cancelled.id,
            "base_day": base_day,
        }


@pytest.mark.asyncio
async def test_conversion_link_redirect_utm_atomic_clicks_and_leads(v3_client, api_key, seeded_entities):
    headers = {"X-API-Key": api_key}

    # 1. Create conversion link with existing query params + utm_campaign + custom short_code
    create_resp = await v3_client.post(
        "/api/v3/commerce/links",
        headers=headers,
        json={
            "target_url": "https://shop.omnimedia.example/pro?ref=launch&tier=annual#pricing",
            "publish_job_id": seeded_entities["job_1_id"],
            "account_id": seeded_entities["acc_xhs"],
            "utm_campaign": "spring_q4_growth",
            "short_code": "promo2026",
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    link = create_resp.json()
    assert link["short_code"] == "promo2026"
    assert link["clicks"] == 0
    assert link["leads_count"] == 0
    assert link["revenue_usd"] == 0.0

    # Duplicate custom short_code rejected with 409
    dup_resp = await v3_client.post(
        "/api/v3/commerce/links",
        headers=headers,
        json={
            "target_url": "https://shop.omnimedia.example/other",
            "short_code": "promo2026",
        },
    )
    assert dup_resp.status_code == 409

    # Auto-generated short_code link
    auto_resp = await v3_client.post(
        "/api/v3/commerce/links",
        headers=headers,
        json={
            "target_url": "https://shop.omnimedia.example/docs",
            "utm_campaign": "docs_cta",
        },
    )
    assert auto_resp.status_code == 200
    assert len(auto_resp.json()["short_code"]) >= 6

    # 2. Public redirect /r/{short_code} without auth (follow_redirects=False -> 307 + UTM params)
    for _ in range(3):
        redir = await v3_client.get(
            "/r/promo2026",
            headers={"X-Force-Auth": "1"},
            follow_redirects=False,
        )
        assert redir.status_code == 307
        location = redir.headers["location"]
        parsed = urlsplit(location)
        qs = parse_qs(parsed.query)
        assert parsed.scheme == "https"
        assert parsed.netloc == "shop.omnimedia.example"
        assert parsed.path == "/pro"
        assert parsed.fragment == "pricing"
        assert qs["ref"] == ["launch"]
        assert qs["tier"] == ["annual"]
        assert qs["utm_source"] == ["omnimedia"]
        assert qs["utm_campaign"] == ["spring_q4_growth"]

    # Unknown short_code returns 404
    missing_redir = await v3_client.get("/r/does_not_exist_999", follow_redirects=False)
    assert missing_redir.status_code == 404

    # 3. Record 2 leads and verify revenue + JSON array mutation persistence
    lead1_resp = await v3_client.post(
        f"/api/v3/commerce/links/{link['id']}/leads",
        headers=headers,
        json={
            "name": "Alice Chen",
            "contact": "alice@example.com",
            "source_note": "XHS pinned CTA",
            "revenue_usd": 199.0,
        },
    )
    assert lead1_resp.status_code == 200, lead1_resp.text
    lead1_data = lead1_resp.json()
    assert lead1_data["clicks"] == 3
    assert lead1_data["leads_count"] == 1
    assert lead1_data["revenue_usd"] == pytest.approx(199.0)
    assert len(lead1_data["leads"]) == 1
    assert lead1_data["latest_lead"]["name"] == "Alice Chen"

    lead2_resp = await v3_client.post(
        f"/api/v3/commerce/links/{link['id']}/leads",
        headers=headers,
        json={
            "name": "Bob Wu",
            "contact": "wechat:bob_wu",
            "source_note": "DM consultation",
            "revenue_usd": 301.5,
        },
    )
    assert lead2_resp.status_code == 200
    lead2_data = lead2_resp.json()
    assert lead2_data["leads_count"] == 2
    assert lead2_data["revenue_usd"] == pytest.approx(500.5)
    assert len(lead2_data["leads"]) == 2

    # Verify via GET /api/v3/commerce/links (fresh DB query confirms JSON mutation committed)
    list_resp = await v3_client.get("/api/v3/commerce/links", headers=headers)
    assert list_resp.status_code == 200
    found = [row for row in list_resp.json() if row["id"] == link["id"]]
    assert len(found) == 1
    assert found[0]["clicks"] == 3
    assert found[0]["leads_count"] == 2
    assert found[0]["revenue_usd"] == pytest.approx(500.5)
    assert [l["name"] for l in found[0]["leads"]] == ["Alice Chen", "Bob Wu"]


@pytest.mark.asyncio
async def test_cost_ledger_variant_update_and_roi_summary(v3_client, api_key, seeded_entities):
    headers = {"X-API-Key": api_key}
    variant_id = seeded_entities["variant_a_id"]
    master_id = seeded_entities["master_id"]

    before_roi_resp = await v3_client.get("/api/v3/commerce/roi-summary", headers=headers)
    assert before_roi_resp.status_code == 200
    baseline_cost = float(before_roi_resp.json()["total_cost_usd"])

    # Record LLM cost with auto-estimation: 10000*0.0000015 + 2000*0.000006 = 0.015 + 0.012 = 0.027
    llm_resp = await v3_client.post(
        "/api/v3/commerce/costs",
        headers=headers,
        json={
            "master_id": master_id,
            "variant_id": variant_id,
            "category": "llm",
            "provider": "openai",
            "model": "gpt-4.1-mini",
            "input_tokens": 10000,
            "output_tokens": 2000,
        },
    )
    assert llm_resp.status_code == 200, llm_resp.text
    llm_entry = llm_resp.json()
    assert llm_entry["cost_usd"] == pytest.approx(0.027)

    # Record image cost with auto-estimation (0.015) + video cost (0.04) + explicit tts cost (0.018)
    img_resp = await v3_client.post(
        "/api/v3/commerce/costs",
        headers=headers,
        json={"variant_id": variant_id, "category": "image", "provider": "flux", "model": "flux-pro"},
    )
    assert img_resp.status_code == 200
    assert img_resp.json()["cost_usd"] == pytest.approx(0.015)

    vid_resp = await v3_client.post(
        "/api/v3/commerce/costs",
        headers=headers,
        json={"variant_id": seeded_entities["variant_b_id"], "category": "video", "provider": "ffmpeg"},
    )
    assert vid_resp.status_code == 200
    assert vid_resp.json()["cost_usd"] == pytest.approx(0.04)

    tts_resp = await v3_client.post(
        "/api/v3/commerce/costs",
        headers=headers,
        json={
            "variant_id": variant_id,
            "category": "tts",
            "provider": "edge_tts",
            "cost_usd": 0.018,
        },
    )
    assert tts_resp.status_code == 200
    assert tts_resp.json()["cost_usd"] == pytest.approx(0.018)

    # Verify ContentVariant.cost_usd accumulated atomically: 0.027 + 0.015 + 0.018 = 0.06
    factory = get_session_factory()
    async with factory() as db:
        refreshed_variant = await db.get(ContentVariant, variant_id)
        assert refreshed_variant is not None
        assert refreshed_variant.cost_usd == pytest.approx(0.06)

    # List costs filtered by variant
    costs_resp = await v3_client.get(
        "/api/v3/commerce/costs",
        headers=headers,
        params={"variant_id": variant_id},
    )
    assert costs_resp.status_code == 200
    assert len(costs_resp.json()) == 3

    # Verify ROI Summary endpoint
    roi_resp = await v3_client.get("/api/v3/commerce/roi-summary", headers=headers)
    assert roi_resp.status_code == 200, roi_resp.text
    roi = roi_resp.json()

    assert roi["total_cost_usd"] - baseline_cost == pytest.approx(0.10, abs=1e-5)
    assert roi["total_revenue_usd"] >= 500.5
    assert roi["total_views"] >= 12500
    assert roi["total_clicks"] >= 3
    assert roi["total_leads"] >= 2
    assert roi["net_roi_pct"] > 0
    assert roi["cpl_usd"] == pytest.approx(roi["total_cost_usd"] / roi["total_leads"], abs=1e-4)
    assert roi["cpm_usd"] == pytest.approx((roi["total_cost_usd"] / roi["total_views"]) * 1000.0, abs=1e-4)

    assert "llm" in roi["by_category"]
    assert "image" in roi["by_category"]
    assert "video" in roi["by_category"]
    assert "tts" in roi["by_category"]
    assert seeded_entities["acc_xhs_platform"] in roi["by_platform"]

    # 7-day trend array suitable for SVG charts
    assert len(roi["trend"]) == 7
    for point in roi["trend"]:
        assert set(point.keys()) == {"date", "views", "clicks", "cost_usd", "revenue_usd"}
    today_point = roi["trend"][-1]
    assert today_point["views"] >= 12500
    assert today_point["clicks"] >= 3
    assert today_point["cost_usd"] >= 0.099
    assert today_point["revenue_usd"] >= 500.5


@pytest.mark.asyncio
async def test_calendar_14day_grid_conflict_detection_and_reschedule(v3_client, api_key, seeded_entities):
    headers = {"X-API-Key": api_key}
    base_day = seeded_entities["base_day"]
    job_1_id = seeded_entities["job_1_id"]
    job_2_id = seeded_entities["job_2_id"]

    # 1. Fetch 14-day calendar grid
    cal_resp = await v3_client.get("/api/v3/calendar/events", headers=headers, params={"days": 14})
    assert cal_resp.status_code == 200, cal_resp.text
    cal = cal_resp.json()

    assert cal["days_count"] == 14
    assert len(cal["days"]) == 14
    assert set(cal["golden_slots"].keys()) >= {
        "xiaohongshu",
        "douyin",
        "wechat_mp",
        "bilibili",
        "x_twitter",
        "youtube",
    }

    # Verify joined account_name and variant_title; job_1 should NOT conflict with job_3 (different account) or job_4 (cancelled)
    ev_map = {e["id"]: e for e in cal["events"]}
    assert job_1_id in ev_map
    assert job_2_id in ev_map
    assert ev_map[job_1_id]["account_name"] != ""
    assert "AI 矩阵" in ev_map[job_1_id]["variant_title"]
    assert ev_map[job_1_id]["has_conflict"] is False
    assert ev_map[job_2_id]["has_conflict"] is False

    # 2. Attempt to reschedule job_2 within 15 minutes of job_1 on the SAME account -> 409 Conflict!
    colliding_time = (base_day + timedelta(minutes=15)).isoformat()
    conflict_resp = await v3_client.patch(
        f"/api/v3/calendar/jobs/{job_2_id}/reschedule",
        headers=headers,
        json={"scheduled_at": colliding_time, "force": False},
    )
    assert conflict_resp.status_code == 409, conflict_resp.text
    detail = conflict_resp.json()["detail"]
    assert job_1_id in detail["conflict_job_ids"]

    # 3. Reschedule cleanly outside 30-minute window (+45 min) -> 200 OK
    safe_time = (base_day + timedelta(minutes=45)).isoformat()
    safe_resp = await v3_client.patch(
        f"/api/v3/calendar/jobs/{job_2_id}/reschedule",
        headers=headers,
        json={"scheduled_at": safe_time, "force": False},
    )
    assert safe_resp.status_code == 200, safe_resp.text
    safe_data = safe_resp.json()
    assert safe_data["id"] == job_2_id
    assert safe_data["has_conflict"] is False
    assert safe_data["audit_id"]

    # 4. Force reschedule job_2 into 15-minute window of job_1 with force=True -> 200 OK
    force_resp = await v3_client.patch(
        f"/api/v3/calendar/jobs/{job_2_id}/reschedule",
        headers=headers,
        json={"scheduled_at": colliding_time, "force": True},
    )
    assert force_resp.status_code == 200, force_resp.text
    force_data = force_resp.json()
    assert force_data["forced"] is True
    assert force_data["has_conflict"] is True
    assert job_1_id in force_data["conflict_with"]

    # 5. Re-fetch calendar grid and verify both job_1 and job_2 now report has_conflict=True
    cal_after = (await v3_client.get("/api/v3/calendar/events", headers=headers)).json()
    after_map = {e["id"]: e for e in cal_after["events"]}
    assert after_map[job_1_id]["has_conflict"] is True
    assert job_2_id in after_map[job_1_id]["conflict_with"]
    assert after_map[job_2_id]["has_conflict"] is True
    assert job_1_id in after_map[job_2_id]["conflict_with"]
    assert cal_after["conflict_count"] >= 2


@pytest.mark.asyncio
async def test_audit_logs_structured_diff_and_unauthenticated_readonly_shares(v3_client, api_key, seeded_entities):
    headers = {"X-API-Key": api_key}

    # 1. Structured revision diff
    before_text = "Line 1: Intro\nLine 2: Old claim 30%\nLine 3: Keep me\nLine 4: Remove me"
    after_text = "Line 1: Intro\nLine 2: Verified claim 68%\nLine 3: Keep me\nLine 5: Added CTA"
    diff_resp = await v3_client.post(
        "/api/v3/audit/diff",
        headers=headers,
        json={
            "before_text": before_text,
            "after_text": after_text,
            "label": "master_script.md",
        },
    )
    assert diff_resp.status_code == 200, diff_resp.text
    diff = diff_resp.json()
    assert diff["label"] == "master_script.md"
    assert diff["added_lines"] == 2
    assert diff["removed_lines"] == 2
    assert 0.0 < diff["similarity_ratio"] < 1.0
    assert "--- a/master_script.md" in diff["unified_diff"]
    assert "+++ b/master_script.md" in diff["unified_diff"]
    tags = {h["tag"] for h in diff["hunks"]}
    assert "equal" in tags
    assert "replace" in tags

    # 2. Create read-only share for MasterContent
    share_resp = await v3_client.post(
        "/api/v3/audit/shares",
        headers=headers,
        json={
            "resource_type": "master_content",
            "resource_id": seeded_entities["master_id"],
            "note": "Client review copy for Friday launch",
        },
    )
    assert share_resp.status_code == 200, share_resp.text
    share_info = share_resp.json()
    token = share_info["share_token"]
    assert token.startswith("shr_")

    # 3. Access share WITHOUT any auth (and with X-Force-Auth: 1 to disable dev_auto_login)
    public_resp = await v3_client.get(
        f"/api/v3/audit/share/{token}",
        headers={"X-Force-Auth": "1"},
    )
    assert public_resp.status_code == 200, public_resp.text
    preview = public_resp.json()
    assert preview["readonly"] is True
    assert preview["resource_type"] == "master_content"
    assert preview["note"] == "Client review copy for Friday launch"
    assert preview["master"]["id"] == seeded_entities["master_id"]
    assert len(preview["variants"]) == 2
    # Ensure no sensitive fields leaked
    serialized_preview = str(preview)
    assert "credentials_encrypted" not in serialized_preview
    assert "password_hash" not in serialized_preview
    assert "key_hash" not in serialized_preview

    # 4. Create read-only share for a single ContentVariant and fetch publicly
    var_share_resp = await v3_client.post(
        "/api/v3/audit/shares",
        headers=headers,
        json={
            "resource_type": "content_variant",
            "resource_id": seeded_entities["variant_a_id"],
            "note": "XHS card copy preview",
        },
    )
    assert var_share_resp.status_code == 200
    var_token = var_share_resp.json()["share_token"]
    var_public = await v3_client.get(
        f"/api/v3/audit/share/{var_token}",
        headers={"X-Force-Auth": "1"},
    )
    assert var_public.status_code == 200
    var_preview = var_public.json()
    assert var_preview["readonly"] is True
    assert var_preview["variant"]["id"] == seeded_entities["variant_a_id"]
    assert var_preview["master"]["id"] == seeded_entities["master_id"]

    # Invalid share token returns 404
    bad_share = await v3_client.get("/api/v3/audit/share/shr_invalid_token_000")
    assert bad_share.status_code == 404

    # 5. Audit logs contain reschedule, share.created, and commerce events
    logs_resp = await v3_client.get("/api/v3/audit/logs", headers=headers)
    assert logs_resp.status_code == 200
    logs = logs_resp.json()
    actions = {item["action"] for item in logs}
    assert "share.created" in actions
    assert "calendar.rescheduled" in actions

    # Filtered audit logs
    resched_logs = (
        await v3_client.get(
            "/api/v3/audit/logs",
            headers=headers,
            params={"action": "calendar.rescheduled"},
        )
    ).json()
    assert len(resched_logs) >= 1
    assert "old_scheduled_at" in resched_logs[0]["diff"]
    assert "new_scheduled_at" in resched_logs[0]["diff"]
