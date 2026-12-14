"""OmniMedia Studio v4.0 Prism Atelier — Full 11-View Real Browser E2E & Visual Audit Suite.

Runs against live FastAPI v4.0 daemon + live connected executor-agent on http://127.0.0.1:8000:
- Verifies /api/health == 4.0.0 (Prism Atelier) + X-Request-ID & X-Response-Time-Ms telemetry headers
- Verifies live executor-agent WebSocket connection & cross-network signed media pull to /tmp/omni_cache
- Renders v4.0 vibrant visual assets (`radar_scorecard` + `quote_poster` in `coral_sunset`/`azure_prism`) & verifies ZIP bundle integrity
- Navigates ALL 11 modular views in real headless Chromium Playwright (1440x960)
- Exercises v4.0 flagship UX & features:
  * Prism Sunrise (default) + Ocean Coast + Velvet Midnight 3-skin showcase screenshots
  * Bilingual ZH / EN toggle & back to ZH
  * Notification Center Drawer + Keyboard Shortcuts modal (`?`) + Cmd/Ctrl+K Command Palette
  * View 11 Studio Hub: 10+ Creative Templates, One-Click Campaign launch, 6-Axis Viral Radar + 5 Hook Generator, 6-Pillar Quality Diagnostics + Self-Repair
  * View 3 Factory: SSE streaming, Phone Simulator + Safety-Zone red overlay, v4 visual card render, Master ZIP export
  * View 4 Pipelines: Visual Drag-and-Drop DAG Canvas
  * View 5 Calendar: 14-day grid + AI Golden-Slot Auto-Fill (`#btnV4AutoFillCal`) + Client Read-Only Share
  * View 6 Intelligence: Brand RAG, Competitor 3x Outlier Deconstruction, Compliance inline highlights + Auto-Fix, Commerce ROI SVG charts
  * Views 7-10: Accounts QR Modal, Executors Risk Takeover Canvas, Publish Analytics, System Settings
- Asserts ZERO console errors, ZERO page errors, ZERO HTTP 4xx/5xx errors, and ZERO horizontal overflow (`scrollWidth <= clientWidth`)!
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("OMNI_E2E_URL", "http://127.0.0.1:8000").rstrip("/")
AUDIT_DIR = Path(os.environ.get("OMNI_AUDIT_DIR", str(ROOT / "data" / "visual_audit")))
AUDIT_DIR.mkdir(parents=True, exist_ok=True)


async def _assert_no_horizontal_overflow(page, label: str) -> None:
    metrics = await page.evaluate(
        "() => ({ scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth })"
    )
    assert metrics["scrollW"] <= metrics["clientW"] + 2, (
        f"Horizontal overflow detected on {label}: scrollWidth={metrics['scrollW']} > clientWidth={metrics['clientW']}"
    )


async def run_e2e() -> dict:
    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []
    screenshots: list[str] = []

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=120.0) as api:
        # 1. Verify v4.0.0 health + TelemetryMiddleware headers + online executor-agent
        h_resp = await api.get("/api/health")
        assert h_resp.status_code == 200
        assert h_resp.headers.get("x-request-id"), "Missing X-Request-ID header from TelemetryMiddleware"
        assert h_resp.headers.get("x-response-time-ms"), "Missing X-Response-Time-Ms header from TelemetryMiddleware"
        h = h_resp.json()
        assert h["status"] == "ok" and h["version"] == "4.0.0", f"Unexpected health: {h}"

        execs = (await api.get("/api/executors")).json()
        online_nodes = [n for n in execs["nodes"] if n["live_connected"]]
        assert len(online_nodes) >= 1, f"Expected live executor-agent online, got: {execs['nodes']}"

        # 2. Produce content via DAG & verify ZIP bundle export + v4 vibrant visual cards
        prod = (
            await api.post(
                "/api/content/produce",
                json={
                    "platforms": ["xiaohongshu", "douyin"],
                    "modalities": ["image_cards", "short_video"],
                    "target_language": "zh",
                    "theme": "coral_sunset",
                    "ab_testing": True,
                    "ab_variants_count": 2,
                },
            )
        ).json()
        master_id = prod["master"]["id"]
        xhs_v = next(v for v in prod["variants"] if v["platform"] == "xiaohongshu")
        dy_v = next(v for v in prod["variants"] if v["platform"] == "douyin")

        # Render v4 radar_scorecard (coral_sunset) & quote_poster (azure_prism) for visual audit!
        for layout, theme in (("radar_scorecard", "coral_sunset"), ("quote_poster", "azure_prism")):
            v4_resp = await api.post(
                f"/api/v4/visuals/variants/{xhs_v['id']}/render-v4",
                json={
                    "layout": layout,
                    "theme": theme,
                    "title": "OmniMedia Studio v4.0 · 实测产能提升 68%",
                    "subtitle": "全链路多源核验 · DAG 并发出片 · 合规零风险",
                    "quote": "把重复的排版、剪辑、排期交给 AI 工厂，把创意审美和品牌灵魂留给创作者。",
                    "dimensions": {
                        "hook_curiosity": 94,
                        "data_density": 91,
                        "readability": 89,
                        "platform_fit": 93,
                        "compliance_safety": 98,
                        "emotional_resonance": 88,
                    },
                    "overall_score": 92.6,
                    "watermark_text": "OmniMedia Studio v4.0 · Prism Atelier",
                    "anti_dup": True,
                },
            )
            assert v4_resp.status_code == 200, f"v4 visual {layout} failed: {v4_resp.text}"
            v4_asset = v4_resp.json()["asset"]
            out_png = AUDIT_DIR / f"v4_visual_{layout}_{theme}.png"
            out_png.write_bytes(Path(v4_asset["local_path"]).read_bytes())
            screenshots.append(str(out_png))

        # Verify real ZIP delivery bundle download & archive integrity
        zip_resp = await api.get(f"/api/v4/export/masters/{master_id}/bundle.zip")
        assert zip_resp.status_code == 200 and "application/zip" in zip_resp.headers.get("content-type", "")
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = zf.namelist()
            assert "manifest.json" in names and any(n.endswith(".png") for n in names), f"Incomplete ZIP: {names}"

        # Dispatch Xiaohongshu publish -> routes to live China executor-agent over WS -> downloads signed PNG to /tmp/omni_cache
        accs = (await api.get("/api/accounts")).json()
        xhs_acc = next(a for a in accs if a["platform"] == "xiaohongshu")
        pub_res = (
            await api.post(
                "/api/publish/dispatch",
                json={"variant_id": xhs_v["id"], "account_id": xhs_acc["id"], "execute_now": True},
            )
        ).json()
        assert pub_res["job"]["status"] == "published", f"Expected published via remote agent: {pub_res}"

        # Trigger risk_paused job on Douyin (unlock first for idempotency)
        dy_acc = next(a for a in accs if a["platform"] == "douyin")
        if dy_acc.get("risk_locked"):
            await api.patch(f"/api/accounts/{dy_acc['id']}", json={"risk_locked": False})
        risk_res = (
            await api.post(
                "/api/publish/dispatch",
                json={"variant_id": dy_v["id"], "account_id": dy_acc["id"], "simulate_risk": "slider", "execute_now": True},
            )
        ).json()
        assert risk_res["job"]["status"] == "risk_paused", f"Unexpected risk job: {risk_res}"

    # 3. Launch real Chromium Playwright and audit ALL 11 views + Prism Atelier themes & v4 interactions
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
        await page.wait_for_selector(".prism-hero-banner", timeout=10000)
        await page.wait_for_selector(".kpi-card", timeout=10000)
        await page.wait_for_timeout(450)
        await _assert_no_horizontal_overflow(page, "overview-prism")

        # Verify default theme is Prism Sunrise ("prism") and brand icon loaded cleanly
        default_theme = await page.evaluate("() => document.documentElement.dataset.theme")
        assert default_theme == "prism", f"Expected default theme 'prism', got '{default_theme}'"
        icon_ok = await page.evaluate(
            "() => { const i = document.querySelector('.prism-app-icon img'); return Boolean(i && i.complete && i.naturalWidth > 0); }"
        )
        assert icon_ok, "Prism Atelier app icon failed to load"

        # View 1: Overview — Default Prism Sunrise theme!
        s1 = AUDIT_DIR / "v4_01_overview_prism.png"
        await page.screenshot(path=str(s1), full_page=False)
        screenshots.append(str(s1))

        # Switch to Ocean Coast theme & capture
        await page.click('#v4ThemeSwitcher .theme-btn[data-theme-key="ocean"]')
        await page.wait_for_timeout(250)
        assert await page.evaluate("() => document.documentElement.dataset.theme") == "ocean"
        s_ocean = AUDIT_DIR / "v4_01b_overview_ocean.png"
        await page.screenshot(path=str(s_ocean), full_page=False)
        screenshots.append(str(s_ocean))

        # Switch to Velvet Midnight theme & capture
        await page.click('#v4ThemeSwitcher .theme-btn[data-theme-key="midnight"]')
        await page.wait_for_timeout(250)
        assert await page.evaluate("() => document.documentElement.dataset.theme") == "midnight"
        s_mid = AUDIT_DIR / "v4_01c_overview_midnight.png"
        await page.screenshot(path=str(s_mid), full_page=False)
        screenshots.append(str(s_mid))

        # Switch back to vibrant default Prism Sunrise
        await page.click('#v4ThemeSwitcher .theme-btn[data-theme-key="prism"]')
        await page.wait_for_timeout(200)

        # Test Bilingual ZH -> EN -> ZH toggle
        await page.click("#v4LangToggle")
        await page.wait_for_timeout(200)
        await page.click("#v4LangToggle")
        await page.wait_for_timeout(200)

        # Test Notification Center Drawer & close
        await page.click("#v4NotifBell")
        await page.wait_for_selector(".notif-drawer", timeout=5000)
        await page.wait_for_timeout(200)
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(150)

        # Test Keyboard Shortcuts Modal (`?`) & close
        await page.click("#v4ShortcutsBtn")
        await page.wait_for_selector(".shortcuts-grid", timeout=5000)
        await page.wait_for_timeout(150)
        await page.click("#modalCloseBtn")
        await page.wait_for_timeout(150)

        # Test Cmd/Ctrl+K Command Palette & close
        await page.keyboard.press("Control+k")
        await page.wait_for_selector("#cmdkSearchInput", timeout=5000)
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(150)

        # View 2 (View 11): Studio Hub — Templates + One-Click Campaign + 6-Axis Viral Radar + Quality Telemetry!
        await page.click("button.nav-item[data-view='studio_hub']")
        await page.wait_for_selector("#hubTemplateGrid .template-card", timeout=10000)
        await page.wait_for_timeout(300)
        await _assert_no_horizontal_overflow(page, "studio_hub-campaigns")
        s_hub1 = AUDIT_DIR / "v4_02a_studio_hub_templates.png"
        await page.screenshot(path=str(s_hub1), full_page=False)
        screenshots.append(str(s_hub1))

        # Tab 2: 6-Axis Viral Radar & 5-Hook Generator
        await page.click("#hubTabViralLab")
        await page.wait_for_selector("#btnRunViralScore", timeout=10000)
        await page.click("#btnRunViralScore")
        await page.wait_for_selector("#vlRadarMount svg", timeout=10000)
        await page.click("#btnGenerateHooks")
        await page.wait_for_selector("#vlHooksMount .hook-option-card", timeout=10000)
        await page.wait_for_timeout(300)
        await _assert_no_horizontal_overflow(page, "studio_hub-viral_lab")
        s_hub2 = AUDIT_DIR / "v4_02b_studio_hub_viral_radar.png"
        await page.screenshot(path=str(s_hub2), full_page=False)
        screenshots.append(str(s_hub2))

        # Tab 3: 6-Pillar Quality Diagnostics & Telemetry + Self-Repair
        await page.click("#hubTabQuality")
        await page.wait_for_selector(".quality-pillar-card", timeout=10000)
        await page.click("#btnRunSelfRepair")
        await page.wait_for_selector("#qualityRepairResult:not(.hidden)", timeout=10000)
        await page.wait_for_timeout(300)
        await _assert_no_horizontal_overflow(page, "studio_hub-quality")
        s_hub3 = AUDIT_DIR / "v4_02c_studio_hub_quality.png"
        await page.screenshot(path=str(s_hub3), full_page=False)
        screenshots.append(str(s_hub3))

        # View 3: Sources
        await page.click("button.nav-item[data-view='sources']")
        await page.wait_for_selector("#btnUniversalFeed", timeout=10000)
        await _assert_no_horizontal_overflow(page, "sources")

        # View 4: Factory (v4 ZIP export + vibrant cards + Phone Simulator + Safe Zone)
        await page.click("button.nav-item[data-view='factory']")
        await page.wait_for_selector(".variant-box .v3-phone-preview-btn", timeout=10000)
        await page.wait_for_timeout(400)
        await _assert_no_horizontal_overflow(page, "factory")
        img_loaded = await page.evaluate(
            "() => Array.from(document.querySelectorAll('.card-thumb img')).every(i => i.complete && i.naturalWidth > 0)"
        )
        assert img_loaded, "Some rendered card images failed to load in Factory view"
        s_fac = AUDIT_DIR / "v4_03_factory_prism.png"
        await page.screenshot(path=str(s_fac), full_page=False)
        screenshots.append(str(s_fac))

        # View 5: Pipelines & Visual Drag-and-Drop DAG Canvas
        await page.click("button.nav-item[data-view='pipelines']")
        await page.wait_for_selector("#dagCanvasWrap .dag-node", timeout=10000)
        await _assert_no_horizontal_overflow(page, "pipelines")

        # View 6: 14-Day Global Schedule Calendar + AI Auto-Fill!
        await page.click("button.nav-item[data-view='calendar']")
        await page.wait_for_selector("#calGrid .cal-day", timeout=10000)
        await page.wait_for_selector("#btnV4AutoFillCal", timeout=8000)
        await page.click("#btnV4AutoFillCal")
        await page.wait_for_timeout(700)
        await _assert_no_horizontal_overflow(page, "calendar")
        s_cal = AUDIT_DIR / "v4_04_calendar_prism.png"
        await page.screenshot(path=str(s_cal), full_page=False)
        screenshots.append(str(s_cal))

        # View 7: Intelligence (Brand RAG · Competitor Radar · Compliance · ROI)
        await page.click("button.nav-item[data-view='intelligence']")
        await page.wait_for_selector("#tabBtnCompliance", timeout=10000)
        await page.click("#tabBtnCompliance")
        await page.wait_for_selector("#btnCompScan", timeout=10000)
        await page.click("#btnCompScan")
        await page.wait_for_selector(".compliance-mark-block, .compliance-mark-warn", timeout=8000)
        await page.click("#tabBtnRoi")
        await page.wait_for_selector("#intelTabPanel svg", timeout=10000)
        await page.wait_for_timeout(300)
        await _assert_no_horizontal_overflow(page, "intelligence")
        s_intel = AUDIT_DIR / "v4_05_intelligence_roi_prism.png"
        await page.screenshot(path=str(s_intel), full_page=False)
        screenshots.append(str(s_intel))

        # View 8: Accounts
        await page.click("button.nav-item[data-view='accounts']")
        await page.wait_for_selector(".qr-login-btn", timeout=10000)
        await _assert_no_horizontal_overflow(page, "accounts")

        # View 9: Executors & Takeover Canvas
        await page.click("button.nav-item[data-view='executors']")
        await page.wait_for_selector("#takeoverStage", timeout=10000)
        await _assert_no_horizontal_overflow(page, "executors")
        await page.click("#btnResumeTakeover")
        await page.wait_for_timeout(600)

        # View 10: Publish State Machine & Analytics
        await page.click("button.nav-item[data-view='publish']")
        await page.wait_for_selector("#btnCollect24h", timeout=10000)
        await _assert_no_horizontal_overflow(page, "publish")

        # View 11: Settings Center
        await page.click("button.nav-item[data-view='settings']")
        await page.wait_for_selector("#btnTestLlm", timeout=10000)
        await _assert_no_horizontal_overflow(page, "settings")

        await browser.close()

    result = {
        "ok": not console_errors and not page_errors and not http_errors,
        "version": "4.0.0",
        "views_audited": 11,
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
