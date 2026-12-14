"""Milestone 3 Tests: 4-engine fallback chain, Geo-IP isolation, ResourceLock mutex, QR login wizard, ADBKeyboard/VLM, Risk Pause + Live Takeover + Resume."""
from __future__ import annotations

import asyncio
import base64
import time
import pytest

from backend.app.core.locks import ResourceLockManager
from backend.app.drivers.mobile_emu_driver import build_adb_chinese_input_command
from backend.app.services.llm_gateway import llm_gateway


@pytest.mark.asyncio
async def test_resource_mutex_lock_serializes_same_account_and_parallelizes_different():
    mgr = ResourceLockManager()
    timeline: list[tuple[str, float]] = []

    async def worker(name: str, key: str):
        async with mgr.acquire(key, holder=name):
            timeline.append((f"{name}_start", time.perf_counter()))
            await asyncio.sleep(0.08)
            timeline.append((f"{name}_end", time.perf_counter()))

    # Same resource key MUST serialize (w2 starts after w1 ends)
    await asyncio.gather(worker("w1", "account:acc_1"), worker("w2", "account:acc_1"))
    t_dict = dict(timeline)
    assert t_dict["w2_start"] >= t_dict["w1_end"] or t_dict["w1_start"] >= t_dict["w2_end"]

    # Different keys run concurrently
    t0 = time.perf_counter()
    await asyncio.gather(worker("a", "account:a"), worker("b", "account:b"))
    assert (time.perf_counter() - t0) < 0.14


@pytest.mark.asyncio
async def test_four_engine_fallback_chain_and_idempotency(client):
    # Produce a xiaohongshu variant
    r_prod = await client.post(
        "/api/content/produce",
        json={"platforms": ["xiaohongshu"], "modalities": ["image_cards"], "theme": "minimal_ink"},
    )
    assert r_prod.status_code == 200
    variant_id = r_prod.json()["variants"][0]["id"]

    # Find xiaohongshu account (chain: chrome_ext -> chrome_cdp -> mobile_emu)
    accs = (await client.get("/api/accounts")).json()
    xhs_acc = next(a for a in accs if a["platform"] == "xiaohongshu")

    # Dispatch publish: chrome_ext offline -> gracefully falls back to chrome_cdp -> succeeds!
    r_pub = await client.post(
        "/api/publish/dispatch",
        json={"variant_id": variant_id, "account_id": xhs_acc["id"], "execute_now": True},
    )
    assert r_pub.status_code == 200
    job = r_pub.json()["job"]
    assert job["status"] == "published"
    assert job["driver_used"] == "chrome_cdp"
    trace_drivers = [t["driver"] for t in job["fallback_trace"]]
    assert trace_drivers == ["chrome_ext", "chrome_cdp"]

    # Second dispatch with same variant+account MUST be idempotent (created=False, returns same job ID)
    r_dup = await client.post(
        "/api/publish/dispatch",
        json={"variant_id": variant_id, "account_id": xhs_acc["id"], "execute_now": True},
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["created"] is False
    assert r_dup.json()["job"]["id"] == job["id"]


@pytest.mark.asyncio
async def test_risk_pause_lock_interactive_takeover_and_resume(client):
    r_prod = await client.post(
        "/api/content/produce",
        json={"platforms": ["douyin"], "modalities": ["image_cards"], "theme": "editorial_warm"},
    )
    variant_id = r_prod.json()["variants"][0]["id"]
    accs = (await client.get("/api/accounts")).json()
    dy_acc = next(a for a in accs if a["platform"] == "douyin")

    # 1. Trigger slider risk challenge -> job pauses & account auto-locks
    r_risk = await client.post(
        "/api/publish/dispatch",
        json={
            "variant_id": variant_id,
            "account_id": dy_acc["id"],
            "simulate_risk": "slider",
            "execute_now": True,
        },
    )
    assert r_risk.status_code == 200
    job = r_risk.json()["job"]
    assert job["status"] == "risk_paused"
    assert job["risk_type"] == "slider"

    # Confirm account is now risk_locked
    accs_after = (await client.get("/api/accounts")).json()
    dy_after = next(a for a in accs_after if a["id"] == dy_acc["id"])
    assert dy_after["risk_locked"] is True

    # 2. Verify paused takeover list includes live screenshot frame
    paused = (await client.get("/api/executors/takeover/paused")).json()
    assert any(p["job_id"] == job["id"] and p["frame"]["screenshot_b64"] for p in paused)

    # 3. Relay real interactive drag (slider) & type (verification code) to live Playwright challenge page
    r_drag = await client.post(
        f"/api/executors/takeover/{job['id']}/action",
        json={"action": "drag", "x": 430, "y": 405, "end_x": 780, "end_y": 405},
    )
    assert r_drag.status_code == 200
    assert r_drag.json()["ok"] is True
    assert len(r_drag.json()["screenshot_b64"]) > 1000

    r_type = await client.post(
        f"/api/executors/takeover/{job['id']}/action",
        json={"action": "type", "text": "849201"},
    )
    assert r_type.status_code == 200
    assert "849201" in r_type.json().get("status_text", "")

    # 4. One-click resume unlocks account & completes publish!
    r_resume = await client.post(f"/api/executors/takeover/{job['id']}/resume")
    assert r_resume.status_code == 200
    assert r_resume.json()["ok"] is True
    assert r_resume.json()["status"] == "published"


@pytest.mark.asyncio
async def test_qr_login_wizard_oauth_and_android_adb_vlm(client):
    accs = (await client.get("/api/accounts")).json()
    xhs_acc = next(a for a in accs if a["platform"] == "xiaohongshu")
    x_acc = next(a for a in accs if a["platform"] == "x_twitter")

    # QR Login Wizard
    r_qr = await client.post(f"/api/accounts/{xhs_acc['id']}/qr-login/start")
    assert r_qr.status_code == 200
    qr_data = r_qr.json()
    assert len(qr_data["qr_screenshot_b64"]) > 2000

    r_conf = await client.post(f"/api/accounts/{xhs_acc['id']}/qr-login/confirm?session_id={qr_data['session_id']}")
    assert r_conf.status_code == 200
    assert r_conf.json()["account"]["has_storage_state"] is True

    # OAuth2 flow
    r_oauth = await client.get(f"/api/accounts/{x_acc['id']}/oauth/authorize")
    assert r_oauth.status_code == 200
    assert "authorize" in r_oauth.json()["authorize_url"]
    r_cb = await client.post(f"/api/accounts/{x_acc['id']}/oauth/callback?code=demo_test_123")
    assert r_cb.status_code == 200
    assert r_cb.json()["ok"] is True

    # Android ADBKeyboard Base64 Chinese input command
    cmd = build_adb_chinese_input_command("小红书实测：效率提升 6 倍！")
    assert "ADB_INPUT_B64" in cmd
    decoded = base64.b64decode(cmd[-1]).decode("utf-8")
    assert decoded == "小红书实测：效率提升 6 倍！"

    # VLM visual self-healing coordinate locator
    vlm_pos = await llm_gateway.locate_ui_element("", "小红书 发布按钮", 1080, 1920)
    assert 0 < vlm_pos["x"] < 1080 and 0 < vlm_pos["y"] < 1920
    assert vlm_pos["confidence"] >= 0.8
