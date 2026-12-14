"""Comprehensive tests for OmniMedia Studio v4.0 ASGI Telemetry, 6-Pillar Diagnostics & Self-Healing Repair."""
from __future__ import annotations

import asyncio
import os
import re
import time
from datetime import timedelta
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from backend.app.api.quality_v4 import router as quality_v4_router
from backend.app.core.telemetry import (
    TelemetryMiddleware,
    normalize_route_path,
    telemetry_collector,
)
from backend.app.database import get_session_factory
from backend.app.models import (
    Account,
    AuditLog,
    ComplianceRule,
    ContentVariant,
    MasterContent,
    PublishJob,
    new_id,
    utcnow,
)
from backend.app.services.quality_diagnostics import TEMP_CACHE_DIR


@pytest_asyncio.fixture
async def quality_client(test_env):
    """Build an isolated FastAPI test app mounting TelemetryMiddleware + quality_v4.router."""
    telemetry_collector.reset()

    test_app = FastAPI(title="OmniMedia v4 Quality Telemetry Test App")
    test_app.add_middleware(TelemetryMiddleware, collector=telemetry_collector)
    test_app.include_router(quality_v4_router)

    @test_app.get("/test/ping")
    async def _ping():
        return {"ok": True}

    @test_app.get("/api/v3/studio/variants/{variant_id}/scenes")
    async def _variant_scenes(variant_id: str):
        return {"variant_id": variant_id, "scenes": []}

    @test_app.post("/api/v3/calendar/jobs/{job_id}/reschedule")
    async def _reschedule(job_id: str):
        return {"job_id": job_id, "rescheduled": True}

    @test_app.get("/test/error500")
    async def _error500():
        return JSONResponse(status_code=500, content={"detail": "simulated failure"})

    @test_app.get("/test/sse")
    async def _sse_stream():
        async def _gen():
            for idx in range(3):
                yield f"data: chunk-{idx}\n\n"
                await asyncio.sleep(0.01)

        return StreamingResponse(_gen(), media_type="text/event-stream")

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


def test_normalize_route_path_patterns():
    assert (
        normalize_route_path("/api/v3/studio/variants/var_1a2b3c4d5e6f7890/scenes")
        == "/api/v3/studio/variants/{id}/scenes"
    )
    assert (
        normalize_route_path("/api/v3/calendar/jobs/job_9988776655443322/reschedule")
        == "/api/v3/calendar/jobs/{id}/reschedule"
    )
    assert (
        normalize_route_path("/api/v3/items/42/details")
        == "/api/v3/items/{id}/details"
    )
    assert (
        normalize_route_path("/api/v3/items/550e8400-e29b-41d4-a716-446655440000/status")
        == "/api/v3/items/{id}/status"
    )
    assert (
        normalize_route_path("/api/v4/quality/diagnostics")
        == "/api/v4/quality/diagnostics"
    )


@pytest.mark.asyncio
async def test_telemetry_middleware_headers_and_request_id_echo(quality_client: AsyncClient):
    # 1. Auto-generated X-Request-ID and X-Response-Time-Ms
    resp = await quality_client.get("/test/ping")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    req_id = resp.headers.get("X-Request-ID")
    elapsed_hdr = resp.headers.get("X-Response-Time-Ms")
    assert req_id is not None
    assert re.match(r"^req_[0-9a-f]{12}$", req_id)
    assert elapsed_hdr is not None
    assert float(elapsed_hdr) >= 0.0

    # 2. Incoming X-Request-ID must be preserved and echoed back
    custom_id = "trace-omni-v4-custom-001"
    resp2 = await quality_client.get("/test/ping", headers={"X-Request-ID": custom_id})
    assert resp2.status_code == 200
    assert resp2.headers.get("X-Request-ID") == custom_id
    assert float(resp2.headers["X-Response-Time-Ms"]) >= 0.0


@pytest.mark.asyncio
async def test_pure_asgi_middleware_preserves_streaming_response(quality_client: AsyncClient):
    chunks: list[str] = []
    async with quality_client.stream("GET", "/test/sse") as resp:
        assert resp.status_code == 200
        assert resp.headers.get("content-type", "").startswith("text/event-stream")
        assert re.match(r"^req_[0-9a-f]{12}$", resp.headers.get("X-Request-ID", ""))
        assert float(resp.headers.get("X-Response-Time-Ms", "-1")) >= 0.0

        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                chunks.append(line)

    assert chunks == ["data: chunk-0", "data: chunk-1", "data: chunk-2"]

    snap = telemetry_collector.snapshot()
    sse_routes = [r for r in snap["top_routes"] if r["path"] == "/test/sse"]
    assert len(sse_routes) == 1
    assert sse_routes[0]["count"] == 1
    assert sse_routes[0]["error_count"] == 0


@pytest.mark.asyncio
async def test_telemetry_endpoint_metrics_percentiles_and_normalized_routes(
    quality_client: AsyncClient, api_key: str
):
    headers = {"X-API-Key": api_key}

    # Hit normalized dynamic routes and an error route
    r1 = await quality_client.get("/api/v3/studio/variants/var_1111222233334444/scenes")
    r2 = await quality_client.get("/api/v3/studio/variants/var_aaaabbbbccccdddd/scenes")
    r3 = await quality_client.post("/api/v3/calendar/jobs/job_1234567890abcdef/reschedule")
    r4 = await quality_client.get("/test/error500")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 200
    assert r4.status_code == 500

    res = await quality_client.get("/api/v4/quality/telemetry", headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["uptime_seconds"] >= 0.0
    assert data["total_requests"] >= 4
    assert data["window_size"] >= 4
    assert data["error_count"] == 1
    assert data["error_rate_pct"] > 0.0

    lat = data["latency_ms"]
    for key in ("avg", "p50", "p95", "p99", "max"):
        assert key in lat
        assert lat[key] >= 0.0
    assert lat["p50"] <= lat["p95"] <= lat["p99"] <= lat["max"]

    # Verify normalized aggregation of /api/v3/studio/variants/{id}/scenes
    by_route = {item["route"]: item for item in data["top_routes"]}
    expected_route = "GET /api/v3/studio/variants/{id}/scenes"
    assert expected_route in by_route
    assert by_route[expected_route]["count"] == 2
    assert by_route[expected_route]["error_count"] == 0
    assert by_route[expected_route]["avg_ms"] >= 0.0
    assert by_route[expected_route]["p95_ms"] >= 0.0

    assert "POST /api/v3/calendar/jobs/{id}/reschedule" in by_route
    assert by_route["GET /test/error500"]["error_count"] == 1


@pytest.mark.asyncio
async def test_diagnostics_endpoint_returns_all_six_pillars_and_grade(
    quality_client: AsyncClient, api_key: str
):
    headers = {"X-API-Key": api_key}
    await quality_client.get("/test/ping")

    res = await quality_client.get("/api/v4/quality/diagnostics", headers=headers)
    assert res.status_code == 200
    report = res.json()

    assert 0.0 <= report["overall_score"] <= 100.0
    assert report["grade"] in {"A+", "A", "B+", "B", "C"}
    assert report["status"] in {"excellent", "good", "warn", "critical"}
    assert isinstance(report["recommendations"], list)
    assert report["checked_at"]

    pillars = report["pillars"]
    assert len(pillars) == 6
    expected_keys = {
        "api_sla",
        "db_integrity",
        "media_pipeline",
        "security_hygiene",
        "content_quality",
        "automation_health",
    }
    assert {p["key"] for p in pillars} == expected_keys

    for pillar in pillars:
        assert 0.0 <= pillar["score"] <= 100.0
        assert pillar["status"] in {"excellent", "good", "warn", "critical"}
        assert isinstance(pillar["summary"], str) and len(pillar["summary"]) > 0
        assert isinstance(pillar["metrics"], dict)

    by_key = report["pillars_by_key"]
    assert by_key["db_integrity"]["metrics"]["connected"] is True
    assert by_key["db_integrity"]["metrics"]["wal_enabled"] is True
    assert by_key["media_pipeline"]["metrics"]["storage_writable"] is True
    assert by_key["security_hygiene"]["metrics"]["aes_key_initialized"] is True
    assert by_key["security_hygiene"]["metrics"]["aes_roundtrip_ok"] is True


@pytest.mark.asyncio
async def test_self_repair_unlocks_stuck_job_cleans_cache_and_logs_audit(
    quality_client: AsyncClient, test_env, api_key: str
):
    ws_id = test_env["boot"]["workspace_id"]
    factory = get_session_factory()
    now = utcnow()

    stuck_job_id = new_id("job")
    fresh_job_id = new_id("job")

    async with factory() as db:
        master = MasterContent(
            workspace_id=ws_id,
            title="Self-Repair Test Master",
            thesis="Verifying stuck job recovery",
            body_markdown="Clean editorial body for diagnostics test.",
            quality_score=91.0,
        )
        db.add(master)
        await db.flush()

        variant = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform="xiaohongshu",
            title="高质量科技解析笔记",
            body="内容真实、结构清晰，无夸大极限词。",
            quality_score=90.0,
            status="ready",
        )
        db.add(variant)

        account = Account(
            workspace_id=ws_id,
            platform="xiaohongshu",
            region="china",
            handle=f"@repair_tester_{new_id()[:6]}",
            display_name="Repair Tester",
        )
        db.add(account)
        await db.flush()

        stuck_job = PublishJob(
            id=stuck_job_id,
            workspace_id=ws_id,
            idempotency_key=f"idem_stuck_{new_id()[:8]}",
            variant_id=variant.id,
            account_id=account.id,
            platform="xiaohongshu",
            status="running",
            created_at=now - timedelta(hours=3),
            updated_at=now - timedelta(hours=2),
        )
        fresh_job = PublishJob(
            id=fresh_job_id,
            workspace_id=ws_id,
            idempotency_key=f"idem_fresh_{new_id()[:8]}",
            variant_id=variant.id,
            account_id=account.id,
            platform="xiaohongshu",
            status="running",
            created_at=now - timedelta(minutes=10),
            updated_at=now - timedelta(minutes=5),
        )
        db.add_all([stuck_job, fresh_job])

        # Clear compliance rules so ensure_compliance_rules actively re-seeds them
        await db.execute(delete(ComplianceRule).where(ComplianceRule.workspace_id == ws_id))
        await db.commit()

    # Stage test cache files in /tmp/omni_cache (stale, empty, and fresh)
    TEMP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tag = new_id("t")
    stale_file = TEMP_CACHE_DIR / f"stale_{tag}.tmp"
    empty_file = TEMP_CACHE_DIR / f"empty_{tag}.tmp"
    fresh_file = TEMP_CACHE_DIR / f"fresh_{tag}.tmp"

    stale_file.write_bytes(b"old-cache-payload" * 16)
    old_mtime = time.time() - (30 * 3600)
    os.utime(stale_file, (old_mtime, old_mtime))
    empty_file.write_bytes(b"")
    fresh_file.write_bytes(b"keep-active-cache")

    try:
        headers = {"X-API-Key": api_key}

        # Confirm diagnostics detects the stuck job before repair
        diag_before = await quality_client.get("/api/v4/quality/diagnostics", headers=headers)
        assert diag_before.status_code == 200
        auto_before = diag_before.json()["pillars_by_key"]["automation_health"]
        assert stuck_job_id in auto_before["metrics"]["stuck_job_ids"]

        # Trigger self-repair
        repair_res = await quality_client.post(
            "/api/v4/quality/repair",
            headers=headers,
            json={
                "actions": [
                    "unlock_stuck_jobs",
                    "clean_temp_cache",
                    "ensure_compliance_rules",
                    "ensure_builtin_templates",
                ]
            },
        )
        assert repair_res.status_code == 200
        report = repair_res.json()

        by_action = report["results_by_action"]
        assert by_action["unlock_stuck_jobs"]["status"] == "completed"
        assert by_action["unlock_stuck_jobs"]["fixed_count"] >= 1
        assert stuck_job_id in by_action["unlock_stuck_jobs"]["recovered_job_ids"]
        assert fresh_job_id not in by_action["unlock_stuck_jobs"]["recovered_job_ids"]

        assert by_action["clean_temp_cache"]["status"] == "completed"
        assert by_action["clean_temp_cache"]["removed_files"] >= 2
        assert not stale_file.exists()
        assert not empty_file.exists()
        assert fresh_file.exists()

        assert by_action["ensure_compliance_rules"]["status"] == "completed"
        assert by_action["ensure_compliance_rules"]["created_count"] > 0
        assert by_action["ensure_compliance_rules"]["total_rules"] > 0

        assert by_action["ensure_builtin_templates"]["status"] in {
            "completed",
            "skipped_not_installed",
        }

        audit_id = report["audit_id"]
        assert audit_id

        # Verify DB state for jobs & AuditLog
        async with factory() as db:
            refreshed_stuck = await db.get(PublishJob, stuck_job_id)
            refreshed_fresh = await db.get(PublishJob, fresh_job_id)
            assert refreshed_stuck is not None
            assert refreshed_stuck.status == "queued"
            assert "self-repair" in (refreshed_stuck.error_message or "")

            assert refreshed_fresh is not None
            assert refreshed_fresh.status == "running"

            audit_res = await db.execute(
                select(AuditLog).where(
                    AuditLog.id == audit_id,
                    AuditLog.workspace_id == ws_id,
                    AuditLog.action == "quality.self_repair",
                )
            )
            audit_entry = audit_res.scalar_one_or_none()
            assert audit_entry is not None
            assert audit_entry.diff_json["total_fixed"] == report["total_fixed"]
    finally:
        for p in (stale_file, empty_file, fresh_file):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass
