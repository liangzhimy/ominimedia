"""Comprehensive test suite for OmniMedia Studio v4.0 Export Studio (ZIP/SRT/Snapshot) & Smart Calendar Auto-Pilot."""
from __future__ import annotations

import hashlib
import io
import json
import struct
import zipfile
import zlib
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from backend.app.api import export_autopilot
from backend.app.core.security import encrypt_json_secret, encrypt_secret
from backend.app.core.storage import get_storage
from backend.app.database import get_session_factory
from backend.app.models import (
    Account,
    AppSetting,
    AuditLog,
    ContentVariant,
    CreativeTemplate,
    MasterContent,
    PublishJob,
    Source,
    utcnow,
)
from backend.app.services.collab_audit import get_calendar_events
from backend.app.services.export_studio import generate_srt_from_scenes
from backend.app.services.smart_scheduler import generate_candidate_golden_slots


def _make_minimal_png(width: int = 8, height: int = 8, rgb: tuple[int, int, int] = (232, 93, 74)) -> bytes:
    """Create a valid minimal RGB PNG binary in pure Python stdlib (no Pillow dependency)."""
    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )


@pytest_asyncio.fixture(scope="module")
async def v4_app(test_env):
    """Mount v4 export_autopilot router on the FastAPI app in-memory without touching main.py."""
    app = test_env["app"]
    existing_paths = {getattr(route, "path", "") for route in app.routes}
    if "/api/v4/calendar/auto-fill" not in existing_paths:
        app.include_router(export_autopilot.router)
    return app


@pytest_asyncio.fixture
async def v4_client(v4_app):
    transport = ASGITransport(app=v4_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture(scope="module")
async def export_fixtures(test_env):
    """Seed a MasterContent with rich variants (HTML, scenes, real PNG media) + extra ready variants for auto-fill."""
    ws_id = test_env["boot"]["workspace_id"]
    storage = get_storage()
    png_bytes = _make_minimal_png(16, 16, (232, 93, 74))
    png_sha256 = hashlib.sha256(png_bytes).hexdigest()
    stored_card = storage.put_bytes(
        f"{ws_id}/exports/test_card_01.png",
        png_bytes,
        content_type="image/png",
    )

    local_png_path = test_env["tmp_dir"] / "local_cover_card.png"
    local_png_bytes = _make_minimal_png(12, 12, (27, 107, 70))
    local_png_sha256 = hashlib.sha256(local_png_bytes).hexdigest()
    local_png_path.write_bytes(local_png_bytes)

    factory = get_session_factory()
    async with factory() as db:
        master = MasterContent(
            workspace_id=ws_id,
            title="AI Agent 自动化内容工厂实战指南",
            thesis="通过多源信号聚合与黄金时间窗自动排期，内容产出效率提升 5 倍。",
            body_markdown="## 核心洞察\n\n多平台矩阵运营最核心的瓶颈在于资产交付与排期防撞。",
            evidence_pack_json=[
                {"title": "OmniMedia Studio Benchmark 2026", "url": "https://example.com/bench"}
            ],
            language="zh",
            status="frozen",
            quality_score=93.5,
        )
        db.add(master)
        await db.flush()

        scenes = [
            {
                "headline": "为什么 90% 的矩阵号都在无效内卷？",
                "subline": "人工复制粘贴正在吞噬你的创作时间",
                "narration": "为什么百分之九十的矩阵号都在无效内卷？因为人工复制粘贴太耗时。",
                "points": ["多平台格式割裂", "排期撞车触发风控"],
                "duration": 3.0,
                "motion": "zoom_in",
            },
            {
                "headline": "一键打包 ZIP + SRT 字幕",
                "subline": "图卡、成片、发布清单一次交付",
                "narration": "现在只需一键打包，图文、字幕和素材清单直接就绪。",
                "points": ["SHA-256 校验", "标准 SRT 时间轴"],
                "duration": 2.5,
                "motion": "pan_left",
            },
        ]

        variant_primary = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform="xiaohongshu",
            target_language="zh",
            modality="image_cards",
            ab_group="A",
            ab_hook_style="data",
            title="别再手动排版了！5倍提效的AI内容交付包",
            body="今天分享一套全自动内容交付工作流：\n1. 一键生成图卡与SRT字幕\n2. 黄金时段防撞排期",
            html_body="<article><h1>AI内容交付包</h1><p>全自动交付工作流</p></article>",
            hashtags_json=["AI效率工具", "#自媒体运营", "内容工厂"],
            script_scenes_json=scenes,
            theme="coral_sunset",
            media_assets_json=[
                {
                    "storage_key": stored_card.storage_key,
                    "filename": "card_01.png",
                    "sha256": png_sha256,
                    "kind": "image",
                    "width": 16,
                    "height": 16,
                },
                {
                    "local_path": str(local_png_path),
                    "filename": "cover_local.png",
                    "sha256": local_png_sha256,
                    "kind": "cover",
                    "width": 12,
                    "height": 12,
                },
            ],
            quality_score=91.2,
            compliance_report_json={"status": "passed", "passed": True, "issues": []},
            cost_usd=0.0325,
            status="ready",
        )

        variant_empty_scenes = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform="wechat_mp",
            target_language="zh",
            modality="long_article",
            ab_group="B",
            ab_hook_style="contrarian",
            title="公众号长文：无分镜字幕回退测试",
            body="这是一篇不包含分镜脚本的长文变体，用于验证空分镜时的 SRT 优雅回退。",
            html_body="",
            hashtags_json=["深度长文"],
            script_scenes_json=[],
            theme="editorial_warm",
            media_assets_json=[],
            quality_score=88.0,
            compliance_report_json={"status": "passed", "passed": True, "issues": []},
            cost_usd=0.015,
            status="published",  # Already published so auto-fill skips it
        )

        db.add_all([variant_primary, variant_empty_scenes])
        await db.commit()

        return {
            "workspace_id": ws_id,
            "master_id": master.id,
            "variant_primary_id": variant_primary.id,
            "variant_empty_scenes_id": variant_empty_scenes.id,
            "png_bytes": png_bytes,
            "png_sha256": png_sha256,
            "local_png_bytes": local_png_bytes,
            "local_png_sha256": local_png_sha256,
        }


def test_generate_srt_from_scenes_unit():
    """Unit-test standards-compliant SRT timestamps and empty-scenes fallback."""
    srt = generate_srt_from_scenes(
        [
            {"narration": "第一句旁白内容", "duration": 3.0},
            {"headline": "第二幕标题", "subline": "补充要点", "duration": 2.5},
        ]
    )
    assert "1\n00:00:00,150 --> 00:00:03,150\n第一句旁白内容" in srt
    assert "2\n00:00:03,300 --> 00:00:05,800\n第二幕标题\n补充要点" in srt

    fallback = generate_srt_from_scenes([], default_duration=3.0, fallback_title="默认兜底标题")
    assert "1\n00:00:00,150 --> 00:00:03,150\n默认兜底标题" in fallback


@pytest.mark.asyncio
async def test_master_and_variant_zip_bundles(v4_client: AsyncClient, api_key: str, export_fixtures: dict):
    """Verify Master ZIP bundle and Variant ZIP bundle contain manifest, copy, SRT, and real PNG bytes."""
    headers = {"X-API-Key": api_key}
    master_id = export_fixtures["master_id"]
    variant_id = export_fixtures["variant_primary_id"]

    # 1. Master ZIP bundle
    resp = await v4_client.get(f"/api/v4/export/masters/{master_id}/bundle.zip", headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/zip")
    assert "attachment;" in resp.headers.get("content-disposition", "")
    assert ".zip" in resp.headers.get("content-disposition", "")

    with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "README_PUBLISH_GUIDE.md" in names
        assert "master/master.md" in names

        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["bundle_type"] == "master"
        assert manifest["master"]["id"] == master_id
        assert manifest["summary"]["variant_count"] == 2
        assert manifest["summary"]["media_files_included"] == 2

        # Locate primary variant folder
        primary_folder = next(v["folder"] for v in manifest["variants"] if v["id"] == variant_id)
        assert f"{primary_folder}copy.md" in names
        assert f"{primary_folder}copy.html" in names
        assert f"{primary_folder}subtitles.srt" in names
        assert f"{primary_folder}media/card_01.png" in names
        assert f"{primary_folder}media/cover_local.png" in names

        copy_md = zf.read(f"{primary_folder}copy.md").decode("utf-8")
        assert "# 别再手动排版了！5倍提效的AI内容交付包" in copy_md
        assert "#AI效率工具" in copy_md
        assert "## 分镜脚本 / Storyboard" in copy_md

        srt_data = zf.read(f"{primary_folder}subtitles.srt").decode("utf-8")
        assert "00:00:00,150 --> 00:00:03,150" in srt_data

        # Verify real PNG bytes & SHA-256 integrity
        bundled_png = zf.read(f"{primary_folder}media/card_01.png")
        assert bundled_png.startswith(b"\x89PNG\r\n\x1a\n")
        assert bundled_png == export_fixtures["png_bytes"]
        inv_map = {item["path"]: item for item in manifest["files"]}
        assert inv_map[f"{primary_folder}media/card_01.png"]["sha256"] == export_fixtures["png_sha256"]
        assert inv_map[f"{primary_folder}media/cover_local.png"]["sha256"] == export_fixtures["local_png_sha256"]

    # 2. Single-Variant ZIP bundle
    v_resp = await v4_client.get(f"/api/v4/export/variants/{variant_id}/bundle.zip", headers=headers)
    assert v_resp.status_code == 200
    assert v_resp.headers["content-type"].startswith("application/zip")

    with zipfile.ZipFile(io.BytesIO(v_resp.content), "r") as zf:
        v_names = set(zf.namelist())
        assert {"manifest.json", "README_PUBLISH_GUIDE.md", "copy.md", "copy.html", "subtitles.srt"} <= v_names
        assert "media/card_01.png" in v_names
        assert "media/cover_local.png" in v_names

        v_manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert v_manifest["bundle_type"] == "variant"
        assert v_manifest["variant"]["id"] == variant_id
        assert v_manifest["summary"]["media_files_included"] == 2
        assert zf.read("media/card_01.png") == export_fixtures["png_bytes"]

    # 3. 404 checks
    missing_m = await v4_client.get("/api/v4/export/masters/mst_nonexistent/bundle.zip", headers=headers)
    assert missing_m.status_code == 404
    missing_v = await v4_client.get("/api/v4/export/variants/var_nonexistent/bundle.zip", headers=headers)
    assert missing_v.status_code == 404


@pytest.mark.asyncio
async def test_variant_subtitles_srt_endpoint(v4_client: AsyncClient, api_key: str, export_fixtures: dict):
    """Verify SRT subtitle download endpoint returns valid SRT cues and handles empty scenes gracefully."""
    headers = {"X-API-Key": api_key}

    resp = await v4_client.get(
        f"/api/v4/export/variants/{export_fixtures['variant_primary_id']}/subtitles.srt",
        headers=headers,
    )
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]
    assert ".srt" in resp.headers.get("content-disposition", "")
    assert "1\n00:00:00,150 --> 00:00:03,150" in resp.text
    assert "2\n00:00:03,300 --> 00:00:05,800" in resp.text

    # Empty scenes graceful fallback
    fallback_resp = await v4_client.get(
        f"/api/v4/export/variants/{export_fixtures['variant_empty_scenes_id']}/subtitles.srt",
        headers=headers,
    )
    assert fallback_resp.status_code == 200
    assert "1\n00:00:00,150 --> 00:00:03,150" in fallback_resp.text
    assert "公众号长文：无分镜字幕回退测试" in fallback_resp.text


@pytest.mark.asyncio
async def test_calendar_auto_fill_dry_run_and_anti_collision(
    v4_client: AsyncClient,
    api_key: str,
    export_fixtures: dict,
):
    """Verify auto-fill dry_run writes nothing, live run schedules >=4 variants on same platform with >=35m spacing."""
    headers = {"X-API-Key": api_key}
    ws_id = export_fixtures["workspace_id"]
    master_id = export_fixtures["master_id"]
    factory = get_session_factory()

    # Seed a dedicated single-account platform ("bilibili") with 5 ready/needs_review variants
    # and 1 pre-existing PublishJob placed right on the first golden slot to prove anti-collision avoidance!
    target_platform = "bilibili"
    async with factory() as db:
        # Ensure at least one healthy bilibili account (or reuse existing non-locked bilibili accounts)
        existing_bili = list(
            (
                await db.execute(
                    select(Account).where(
                        Account.workspace_id == ws_id,
                        Account.platform == target_platform,
                        Account.risk_locked.is_(False),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not existing_bili:
            bili_acc = Account(
                workspace_id=ws_id,
                platform=target_platform,
                region="china",
                handle="@omni_bili_autopilot",
                display_name="Omni B站旗舰号",
                publish_mode="auto",
            )
            db.add(bili_acc)
            await db.flush()
            primary_bili_acc = bili_acc
        else:
            primary_bili_acc = existing_bili[0]

        # Pre-occupy the very first upcoming golden slot on primary_bili_acc (+10 min offset inside 35m guard)
        upcoming_slots = generate_candidate_golden_slots(target_platform, days=7)
        assert len(upcoming_slots) >= 6
        blocker_variant = ContentVariant(
            workspace_id=ws_id,
            master_id=master_id,
            platform=target_platform,
            title="已排期占位视频",
            body="用于测试与既有排期的 >= 35 分钟防撞间隔",
            status="published",
        )
        db.add(blocker_variant)
        await db.flush()

        blocker_time = upcoming_slots[0][0] + timedelta(minutes=10)
        blocker_job = PublishJob(
            workspace_id=ws_id,
            idempotency_key=f"blocker:{blocker_variant.id}:{primary_bili_acc.id}",
            variant_id=blocker_variant.id,
            account_id=primary_bili_acc.id,
            platform=target_platform,
            status="pending",
            scheduled_at=blocker_time,
        )
        db.add(blocker_job)

        # Create 5 ready/needs_review variants on bilibili
        created_variant_ids: list[str] = []
        for idx in range(5):
            v = ContentVariant(
                workspace_id=ws_id,
                master_id=master_id,
                platform=target_platform,
                modality="short_video",
                ab_group="A" if idx % 2 == 0 else "B",
                title=f"B站黄金档自动排期测试视频 #{idx + 1}",
                body=f"第 {idx + 1} 条待排期内容正文",
                status="ready" if idx < 4 else "needs_review",
            )
            db.add(v)
            await db.flush()
            created_variant_ids.append(v.id)

        await db.commit()

        before_job_count = (
            await db.execute(select(func.count(PublishJob.id)).where(PublishJob.workspace_id == ws_id))
        ).scalar_one()
        before_audit_count = (
            await db.execute(
                select(func.count(AuditLog.id)).where(
                    AuditLog.workspace_id == ws_id,
                    AuditLog.action == "calendar.auto_filled",
                )
            )
        ).scalar_one()

    # 1. Dry-run call: returns plan, performs ZERO DB writes
    dry_resp = await v4_client.post(
        "/api/v4/calendar/auto-fill",
        headers=headers,
        json={"days": 7, "max_jobs": 8, "dry_run": True, "platform": target_platform},
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True
    assert dry_data["days"] == 7
    assert dry_data["scheduled_count"] >= 5
    assert dry_data["skipped_count"] == 0
    assert all(j["job_id"] is None for j in dry_data["jobs"])

    async with factory() as db:
        after_dry_job_count = (
            await db.execute(select(func.count(PublishJob.id)).where(PublishJob.workspace_id == ws_id))
        ).scalar_one()
        after_dry_audit_count = (
            await db.execute(
                select(func.count(AuditLog.id)).where(
                    AuditLog.workspace_id == ws_id,
                    AuditLog.action == "calendar.auto_filled",
                )
            )
        ).scalar_one()
    assert after_dry_job_count == before_job_count
    assert after_dry_audit_count == before_audit_count

    # 2. Live run: persists PublishJobs and AuditLog
    live_resp = await v4_client.post(
        "/api/v4/calendar/auto-fill",
        headers=headers,
        json={"days": 7, "max_jobs": 8, "dry_run": False, "platform": target_platform},
    )
    assert live_resp.status_code == 200
    live_data = live_resp.json()
    assert live_data["dry_run"] is False
    assert live_data["scheduled_count"] >= 5
    assert all(bool(j["job_id"]) for j in live_data["jobs"])
    scheduled_vids = {j["variant_id"] for j in live_data["jobs"]}
    assert set(created_variant_ids).issubset(scheduled_vids)

    # 3. Verify EVERY pair of non-cancelled jobs on each bilibili account has >= 35 minutes gap
    async with factory() as db:
        all_bili_jobs = list(
            (
                await db.execute(
                    select(PublishJob).where(
                        PublishJob.workspace_id == ws_id,
                        PublishJob.platform == target_platform,
                        PublishJob.status != "cancelled",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(all_bili_jobs) >= 6  # 1 blocker + 5 newly auto-filled

        by_account: dict[str, list[datetime]] = {}
        for job in all_bili_jobs:
            dt = job.scheduled_at
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            by_account.setdefault(job.account_id, []).append(dt.astimezone(timezone.utc))

        for acc_id, times in by_account.items():
            times.sort()
            for i in range(len(times) - 1):
                gap = times[i + 1] - times[i]
                assert gap >= timedelta(minutes=35), (
                    f"Account {acc_id} has jobs only {gap} apart ({times[i]} vs {times[i+1]})"
                )

        # Verify audit log recorded
        after_live_audit_count = (
            await db.execute(
                select(func.count(AuditLog.id)).where(
                    AuditLog.workspace_id == ws_id,
                    AuditLog.action == "calendar.auto_filled",
                )
            )
        ).scalar_one()
        assert after_live_audit_count == before_audit_count + 1

        # Verify calendar conflict detector sees zero conflicts on bilibili jobs
        cal = await get_calendar_events(db, ws_id, days=14)
        bili_events = [e for e in cal["events"] if e["platform"] == target_platform]
        assert len(bili_events) >= 6
        assert all(not e["has_conflict"] for e in bili_events)

    # 4. Second run should not duplicate already-scheduled variants
    second_resp = await v4_client.post(
        "/api/v4/calendar/auto-fill",
        headers=headers,
        json={"days": 7, "max_jobs": 8, "dry_run": False, "platform": target_platform},
    )
    assert second_resp.status_code == 200
    assert second_resp.json()["scheduled_count"] == 0


@pytest.mark.asyncio
async def test_workspace_snapshot_zero_secrets_leaked(
    v4_client: AsyncClient,
    api_key: str,
    export_fixtures: dict,
):
    """Verify workspace snapshot exports structured config and leaks ZERO secrets or forbidden keys."""
    headers = {"X-API-Key": api_key}
    ws_id = export_fixtures["workspace_id"]
    factory = get_session_factory()

    secret_cookie = "SUPER_SECRET_SESSION_COOKIE_VALUE_999"
    secret_setting = "SUPER_SECRET_OPENAI_API_KEY_888"
    nested_source_secret = "NESTED_SOURCE_TOKEN_777"

    async with factory() as db:
        acc = Account(
            workspace_id=ws_id,
            platform="x_twitter",
            region="global",
            handle="@secret_audit_check",
            display_name="Secret Audit Account",
            credentials_encrypted=encrypt_json_secret({"cookie": secret_cookie}),
            proxy_url="http://proxyuser:proxypass@10.0.0.5:8080",
        )
        setting = AppSetting(
            workspace_id=ws_id,
            key="test_snapshot_secret_key",
            category="llm",
            value_encrypted=encrypt_secret(secret_setting),
            is_secret=True,
        )
        src = Source(
            workspace_id=ws_id,
            name="Snapshot Secret Filter Source",
            region="global",
            source_type="rss",
            url="https://user:pass@example.com/feed.xml",
            config_json={"api_token": nested_source_secret, "max_items": 25},
        )
        tpl = CreativeTemplate(
            workspace_id=ws_id,
            name="Snapshot Test Template",
            category="xiaohongshu_growth",
            platform="xiaohongshu",
            modality="image_cards",
            theme="coral_sunset",
            hook_formula="3 个反常识数据揭秘",
        )
        db.add_all([acc, setting, src, tpl])
        await db.commit()

    resp = await v4_client.get("/api/v4/export/workspace-snapshot", headers=headers)
    assert resp.status_code == 200
    raw_text = resp.text
    data = resp.json()

    # Structure checks
    assert data["schema_version"] == "4.0"
    assert data["sanitized"] is True
    assert data["workspace"]["id"] == ws_id
    for section in (
        "sources",
        "brand_knowledge_docs",
        "compliance_rules",
        "creative_templates",
        "competitor_accounts",
        "pipelines",
        "accounts",
    ):
        assert isinstance(data[section], list)
    assert len(data["creative_templates"]) >= 1
    assert any(a["handle"] == "@secret_audit_check" for a in data["accounts"])

    # Verify proxy/URL credentials redacted
    audit_acc = next(a for a in data["accounts"] if a["handle"] == "@secret_audit_check")
    assert "proxypass" not in audit_acc["proxy_url"]
    assert "10.0.0.5:8080" in audit_acc["proxy_url"]

    # Verify nested safe field preserved while sensitive key stripped
    audit_src = next(s for s in data["sources"] if s["name"] == "Snapshot Secret Filter Source")
    assert audit_src["config"].get("max_items") == 25
    assert "api_token" not in audit_src["config"]
    assert "user:pass" not in audit_src["url"]

    # STRICT ZERO-SECRET CHECKS across entire raw JSON response
    for forbidden in (
        "credentials_encrypted",
        "password_hash",
        "key_hash",
        "value_encrypted",
        "pairing_token_hash",
        "enc:v1:",
        secret_cookie,
        secret_setting,
        nested_source_secret,
        "proxypass",
        api_key,
    ):
        assert forbidden not in raw_text, f"Forbidden secret/key leaked in workspace snapshot: {forbidden}"
