"""Milestone 6 Real Browser E2E Test & Visual Audit Script.

Runs against live FastAPI daemon + live connected executor-agent on http://127.0.0.1:8000:
- Verifies live executor-agent WebSocket connection & cross-network signed media pull to /tmp/omni_cache
- Navigates all 8 modular views in real headless Chromium Playwright
- Asserts ZERO console errors, ZERO uncaught page errors, ZERO HTTP 4xx/5xx responses
- Exercises interactive workflows (DAG produce, theme rerender, QR login modal, risk takeover canvas, settings diagnostic)
- Captures screenshots for visual audit of Chinese typography, layout, 3:4 cards, and FFmpeg video frames
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

BASE_URL = os.environ.get("OMNI_E2E_URL", "http://127.0.0.1:8000").rstrip("/")
AUDIT_DIR = Path(os.environ.get("OMNI_AUDIT_DIR", "/home/antigravity/omni-media-studio/data/visual_audit"))
AUDIT_DIR.mkdir(parents=True, exist_ok=True)


async def run_e2e() -> dict:
    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []
    screenshots: list[str] = []

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60.0) as api:
        # Verify server health & online paired executor-agent
        h = (await api.get("/api/health")).json()
        assert h["status"] == "ok", f"Health failed: {h}"

        execs = (await api.get("/api/executors")).json()
        online_nodes = [n for n in execs["nodes"] if n["live_connected"]]
        assert len(online_nodes) >= 1, f"Expected live executor-agent online, got: {execs['nodes']}"

        # Verify remote executor-agent signed media pull + SHA-256 verification via real publish!
        prod = (
            await api.post(
                "/api/content/produce",
                json={
                    "platforms": ["xiaohongshu", "douyin"],
                    "modalities": ["image_cards", "short_video"],
                    "target_language": "zh",
                    "theme": "editorial_warm",
                    "ab_testing": True,
                    "ab_variants_count": 2,
                },
            )
        ).json()
        xhs_v = next(v for v in prod["variants"] if v["platform"] == "xiaohongshu")
        dy_v = next(v for v in prod["variants"] if v["platform"] == "douyin")

        # Copy one 3:4 card and extract one frame from the rendered 1080x1920 MP4 for visual audit!
        card_src = Path(xhs_v["media_assets"][0]["local_path"])
        card_audit = AUDIT_DIR / "audit_card_editorial_warm.png"
        card_audit.write_bytes(card_src.read_bytes())
        screenshots.append(str(card_audit))

        vid_src = Path(dy_v["media_assets"][0]["local_path"])
        vid_frame_audit = AUDIT_DIR / "audit_video_frame.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "1.2", "-i", str(vid_src), "-vframes", "1", str(vid_frame_audit)],
            check=True,
            capture_output=True,
        )
        screenshots.append(str(vid_frame_audit))

        # Dispatch Xiaohongshu publish -> routes to live China executor-agent over WS -> downloads signed PNG to /tmp/omni_cache!
        accs = (await api.get("/api/accounts")).json()
        xhs_acc = next(a for a in accs if a["platform"] == "xiaohongshu")
        pub_res = (
            await api.post(
                "/api/publish/dispatch",
                json={"variant_id": xhs_v["id"], "account_id": xhs_acc["id"], "execute_now": True},
            )
        ).json()
        assert pub_res["job"]["status"] == "published", f"Expected published via remote agent: {pub_res}"
        assert pub_res["job"]["executor_node_id"] == online_nodes[0]["id"]
        trace_ok = next(t for t in pub_res["job"]["fallback_trace"] if t["result"] == "success")
        cached_media = trace_ok["metadata"].get("cached_media", [])
        assert len(cached_media) >= 1 and Path(cached_media[0]["local_cache_path"]).is_file(), (
            f"Remote agent failed to cache signed media: {trace_ok}"
        )

        # Trigger a risk_paused job on Douyin so the Takeover Canvas is live in View 6
        dy_acc = next(a for a in accs if a["platform"] == "douyin")
        risk_res = (
            await api.post(
                "/api/publish/dispatch",
                json={"variant_id": dy_v["id"], "account_id": dy_acc["id"], "simulate_risk": "slider", "execute_now": True},
            )
        ).json()
        assert risk_res["job"]["status"] == "risk_paused"

    # Now launch real Chromium Playwright and audit all 8 console views
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(viewport={"width": 1440, "height": 960}, device_scale_factor=1)
        page = await context.new_page()

        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda resp: http_errors.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and "/favicon.ico" not in resp.url
            else None,
        )

        await page.goto(BASE_URL, wait_until="networkidle")
        await page.wait_for_selector(".kpi-card", timeout=10000)

        # 1. Overview
        s1 = AUDIT_DIR / "view_1_overview.png"
        await page.screenshot(path=str(s1), full_page=False)
        screenshots.append(str(s1))

        # 2. Sources
        await page.click("button.nav-item[data-view='sources']")
        await page.wait_for_selector("#btnUniversalFeed", timeout=10000)
        await page.wait_for_timeout(300)
        s2 = AUDIT_DIR / "view_2_sources.png"
        await page.screenshot(path=str(s2), full_page=False)
        screenshots.append(str(s2))

        # 3. Factory (verify card gallery images loaded & video element present, switch theme live!)
        await page.click("button.nav-item[data-view='factory']")
        await page.wait_for_selector(".variant-box", timeout=10000)
        await page.wait_for_timeout(400)
        img_loaded = await page.evaluate(
            "() => Array.from(document.querySelectorAll('.card-thumb img')).every(i => i.complete && i.naturalWidth > 0)"
        )
        assert img_loaded, "Some rendered 3:4 card images failed to load in Factory view"
        video_count = await page.locator("video.video-player").count()
        assert video_count >= 1, "Expected rendered MP4 video player in Factory view"
        s3 = AUDIT_DIR / "view_3_factory.png"
        await page.screenshot(path=str(s3), full_page=False)
        screenshots.append(str(s3))

        # Live theme switch test in Factory UI
        await page.select_option(".variant-box .theme-switch-select >> nth=0", "tech_blueprint")
        await page.click(".variant-box .rerender-theme-btn >> nth=0")
        await page.wait_for_timeout(1800)

        # 4. Pipelines & Growth OS
        await page.click("button.nav-item[data-view='pipelines']")
        await page.wait_for_selector("#btnRunOptimizer", timeout=10000)
        await page.click("#btnRunEngage")
        await page.wait_for_timeout(500)
        s4 = AUDIT_DIR / "view_4_pipelines.png"
        await page.screenshot(path=str(s4), full_page=False)
        screenshots.append(str(s4))

        # 5. Accounts & QR Login Wizard Modal
        await page.click("button.nav-item[data-view='accounts']")
        await page.wait_for_selector(".qr-login-btn", timeout=10000)
        await page.click(".qr-login-btn >> nth=0")
        await page.wait_for_selector("#confirmQrBtn", timeout=10000)
        s5 = AUDIT_DIR / "view_5_accounts_qr_modal.png"
        await page.screenshot(path=str(s5), full_page=False)
        screenshots.append(str(s5))
        await page.click("#confirmQrBtn")
        await page.wait_for_timeout(400)

        # 6. Executors & Live Interactive Takeover Canvas
        await page.click("button.nav-item[data-view='executors']")
        await page.wait_for_selector("#takeoverStage", timeout=10000)
        await page.click("#btnSimSlide")
        await page.wait_for_timeout(600)
        s6 = AUDIT_DIR / "view_6_executors_takeover.png"
        await page.screenshot(path=str(s6), full_page=False)
        screenshots.append(str(s6))
        await page.click("#btnResumeTakeover")
        await page.wait_for_timeout(800)

        # 7. Publish State Machine & Analytics
        await page.click("button.nav-item[data-view='publish']")
        await page.wait_for_selector("#btnCollect24h", timeout=10000)
        await page.click("#btnCollect24h")
        await page.wait_for_timeout(600)
        s7 = AUDIT_DIR / "view_7_publish.png"
        await page.screenshot(path=str(s7), full_page=False)
        screenshots.append(str(s7))

        # 8. System Settings Center
        await page.click("button.nav-item[data-view='settings']")
        await page.wait_for_selector("#btnTestLlm", timeout=10000)
        await page.click("#btnTestLlm")
        await page.click("#btnTestAlert")
        await page.wait_for_timeout(500)
        s8 = AUDIT_DIR / "view_8_settings.png"
        await page.screenshot(path=str(s8), full_page=False)
        screenshots.append(str(s8))

        await browser.close()

    result = {
        "ok": not console_errors and not page_errors and not http_errors,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "screenshots": screenshots,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["ok"]:
        sys.exit(1)
    return result


if __name__ == "__main__":
    asyncio.run(run_e2e())
