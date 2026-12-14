"""End-to-end tests for OmniMedia Studio v3.0: Infographics, Storyboard Timeline & SSE Stream."""
from __future__ import annotations

import hashlib
import io
import json
import wave
from pathlib import Path

import pytest
import pytest_asyncio
from PIL import Image, ImageChops, ImageStat

from backend.app.api import studio_stream
from backend.app.database import get_session_factory
from backend.app.models import ContentVariant, MasterContent
from backend.app.services.infographic_renderer import apply_anti_dup_perturbation
from backend.app.services.timeline_engine import (
    BGM_STYLES,
    MOTION_MODES,
    VOICE_PRESETS,
    _synthesize_styled_bgm_wav,
)
from backend.app.services.video_engine import ffprobe_validate


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    """Parse standard SSE stream text into [(event_name, json_payload), ...]."""
    events: list[tuple[str, dict]] = []
    blocks = [blk.strip() for blk in raw_text.replace("\r\n", "\n").split("\n\n") if blk.strip()]
    for blk in blocks:
        ev_name = "message"
        data_lines: list[str] = []
        for line in blk.splitlines():
            if line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            events.append((ev_name, json.loads("\n".join(data_lines))))
    return events


@pytest.fixture(autouse=True)
def mount_v3_studio_router(test_env):
    """Mount studio_stream.router onto the FastAPI test app without editing backend/app/main.py."""
    app = test_env["app"]
    mounted_paths = {getattr(route, "path", "") for route in app.routes}
    if "/api/v3/studio/voice-presets" not in mounted_paths:
        app.include_router(studio_stream.router)


@pytest_asyncio.fixture
async def seeded_variant(test_env) -> dict[str, str]:
    """Create a dedicated MasterContent + ContentVariant directly in the test DB for fast, isolated tests."""
    ws_id = test_env["boot"]["workspace_id"]
    factory = get_session_factory()
    async with factory() as db:
        master = MasterContent(
            workspace_id=ws_id,
            title="OmniMedia v3.0 多模态内容工厂架构实测",
            thesis="并行 DAG 渲染 + 信息图引擎 + 分镜时间轴让内容出片提速 6 倍",
            body_markdown="传统人工耗时 18h，单点工具效率 45分，OmniMedia v3 综合评分 94分，交付周期缩短 80%。",
            language="zh",
            status="frozen",
            quality_score=91.5,
        )
        db.add(master)
        await db.flush()

        variant = ContentVariant(
            workspace_id=ws_id,
            master_id=master.id,
            platform="douyin",
            target_language="zh",
            modality="short_video",
            title="实测拆解：OmniMedia v3 信息图与时间轴引擎",
            body=(
                "1. 传统人工: 18h\n"
                "2. 单点AI工具: 52分\n"
                "3. OmniMedia v3: 94分\n"
                "4. 第一步：高共振选题聚类，锁定全网热点信号。\n"
                "5. 第二步：冻结多源证据包，确保事实可溯源。\n"
                "6. 第三步：DAG 并发渲染图文卡片、信息图与竖屏短视频。\n"
                "7. 第四步：自动审稿与去重微扰动，一键多端分发。"
            ),
            hashtags_json=["#OmniMedia", "#AIGC", "#短视频工厂"],
            script_scenes_json=[
                {
                    "headline": "开场钩子：效率革命",
                    "subline": "前 3 秒抛出核心结论",
                    "narration": "还在逐帧手动剪辑吗？看看新架构怎么把出片速度提升六倍。",
                    "points": ["DAG 并发引擎", "2x 高清卡片"],
                    "duration": 2.0,
                    "motion": "zoom_in",
                },
                {
                    "headline": "中段拆解：四向运镜",
                    "subline": "支持推拉摇移与自定义配乐",
                    "narration": "每个分镜都可以独立设置推拉左右移镜头和专属节奏配乐。",
                    "points": ["Zoom / Pan 全支持", "自动声道闪避"],
                    "duration": 2.0,
                    "motion": "pan_right",
                },
            ],
            theme="editorial_warm",
            media_assets_json=[],
            quality_score=90.0,
            status="ready",
        )
        db.add(variant)
        await db.commit()
        return {"master_id": master.id, "variant_id": variant.id, "workspace_id": ws_id}


@pytest.mark.asyncio
async def test_voice_presets_endpoint(client, api_key):
    resp = await client.get("/api/v3/studio/voice-presets", headers={"X-API-Key": api_key})
    assert resp.status_code == 200
    data = resp.json()

    assert len(data["voices"]) == len(VOICE_PRESETS)
    assert all({"id", "label", "edge_voice", "language", "pitch_hz"} <= set(v.keys()) for v in data["voices"])

    bgm_ids = {b["id"] for b in data["bgm_styles"]}
    assert bgm_ids == set(BGM_STYLES.keys()) == {"warm_pad", "tech_pulse", "cinematic", "none"}

    motion_ids = {m["id"] for m in data["motions"]}
    assert motion_ids == set(MOTION_MODES.keys()) == {"zoom_in", "zoom_out", "pan_left", "pan_right"}

    layout_ids = {l["id"] for l in data["infographic_layouts"]}
    assert layout_ids == {"comparison_chart", "timeline_flow", "hero_overlay"}


@pytest.mark.asyncio
async def test_infographic_all_layouts_and_anti_dup(client, api_key, seeded_variant):
    variant_id = seeded_variant["variant_id"]
    headers = {"X-API-Key": api_key}

    # 1. comparison_chart (auto-extract from body when items is empty)
    r_comp = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={
            "layout": "comparison_chart",
            "theme": "data_brief",
            "subtitle": "三大生产范式量化评测对比",
            "items": [],
            "watermark_text": "OmniMedia Lab",
            "anti_dup": True,
        },
    )
    assert r_comp.status_code == 200, r_comp.text
    d_comp = r_comp.json()
    assert d_comp["ok"] is True
    assert d_comp["variant_id"] == variant_id
    assert d_comp["layout"] == "comparison_chart"
    asset_comp = d_comp["asset"]
    assert asset_comp["kind"] == "infographic"
    assert asset_comp["width"] == 1080
    assert asset_comp["height"] == 1440
    assert asset_comp["anti_dup"] is True

    # Verify real PNG dimensions and non-blank visual content via Pillow
    comp_bytes = Path(asset_comp["local_path"]).read_bytes()
    with Image.open(io.BytesIO(comp_bytes)) as img:
        assert img.format == "PNG"
        assert img.size == (1080, 1440)
        stat = ImageStat.Stat(img.convert("RGB"))
        assert sum(stat.stddev) > 20.0

    # Verify signed URL actually serves the PNG
    dl = await client.get(asset_comp["signed_url"])
    assert dl.status_code == 200
    assert hashlib.sha256(dl.content).hexdigest() == asset_comp["sha256"]

    # 2. timeline_flow (explicit multi-step items)
    r_tl = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={
            "layout": "timeline_flow",
            "theme": "tech_blueprint",
            "title": "内容工业化生产 4 步工作流",
            "items": [
                {"stage": "STAGE 01", "title": "多源信号聚合", "summary": "实时监测全球与中文核心信源并计算共振分。"},
                {"stage": "STAGE 02", "title": "证据包冻结", "summary": "生成严格溯源母本，避免事实编造。"},
                {"stage": "STAGE 03", "title": "DAG 并发出片", "summary": "并行渲染卡片、信息图与 1080x1920 短视频。"},
                {"stage": "STAGE 04", "title": "去重与复盘", "summary": "微扰动防重并通过 24h 数据持续优化人设。"},
            ],
            "anti_dup": True,
        },
    )
    assert r_tl.status_code == 200, r_tl.text
    asset_tl = r_tl.json()["asset"]
    with Image.open(asset_tl["local_path"]) as img:
        assert img.format == "PNG"
        assert img.size == (1080, 1440)

    # 3. hero_overlay (frosted glass typography card + watermark)
    r_hero = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={
            "layout": "hero_overlay",
            "theme": "editorial_warm",
            "title": "AI 时代的超级个体编辑部",
            "subtitle": "一人即团队 · 全模态工业化出片",
            "watermark_text": "OMNIMEDIA BRAND KIT",
            "anti_dup": True,
        },
    )
    assert r_hero.status_code == 200, r_hero.text
    asset_hero = r_hero.json()["asset"]
    with Image.open(asset_hero["local_path"]) as img:
        assert img.format == "PNG"
        assert img.size == (1080, 1440)

    # 4. Anti-dup uniqueness test: two identical renders yield distinct SHA-256 hashes & exact dimensions
    r_hero_2 = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={
            "layout": "hero_overlay",
            "theme": "editorial_warm",
            "title": "AI 时代的超级个体编辑部",
            "subtitle": "一人即团队 · 全模态工业化出片",
            "watermark_text": "OMNIMEDIA BRAND KIT",
            "anti_dup": True,
        },
    )
    assert r_hero_2.status_code == 200
    asset_hero_2 = r_hero_2.json()["asset"]
    assert asset_hero_2["sha256"] != asset_hero["sha256"]

    # Direct Pillow micro-perturbation verification: identical dimensions, unique hash, imperceptible delta
    raw_no_dup = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={
            "layout": "comparison_chart",
            "theme": "minimal_ink",
            "items": [
                {"label": "传统人工", "value": 18, "unit": "h"},
                {"label": "OmniMedia v3", "value": 92, "unit": "分"},
            ],
            "anti_dup": False,
        },
    )
    assert raw_no_dup.status_code == 200
    base_png = Path(raw_no_dup.json()["asset"]["local_path"]).read_bytes()
    pert_a = apply_anti_dup_perturbation(base_png, seed="render-seed-alpha")
    pert_b = apply_anti_dup_perturbation(base_png, seed="render-seed-beta")

    h_base = hashlib.sha256(base_png).hexdigest()
    h_a = hashlib.sha256(pert_a).hexdigest()
    h_b = hashlib.sha256(pert_b).hexdigest()
    assert len({h_base, h_a, h_b}) == 3

    with Image.open(io.BytesIO(base_png)) as im_base, Image.open(io.BytesIO(pert_a)) as im_a:
        assert im_a.format == "PNG"
        assert im_a.size == im_base.size == (1080, 1440)
        diff = ImageChops.difference(im_base.convert("RGB"), im_a.convert("RGB"))
        mean_diff = sum(ImageStat.Stat(diff).mean) / 3.0
        assert mean_diff < 3.5  # Visually imperceptible micro-perturbation

    # Verify infographic assets were appended & persisted to variant.media_assets_json
    factory = get_session_factory()
    async with factory() as db:
        refreshed = await db.get(ContentVariant, variant_id)
        assert refreshed is not None
        info_assets = [a for a in (refreshed.media_assets_json or []) if a.get("kind") == "infographic"]
        assert len(info_assets) == 5
        assert {a["layout"] for a in info_assets} == {"comparison_chart", "timeline_flow", "hero_overlay"}


def test_styled_bgm_synthesis_distinct_waveforms(tmp_path):
    """Verify warm_pad, tech_pulse, and cinematic synthesize valid, distinct WAV audio files."""
    digests: dict[str, str] = {}
    for style in ("warm_pad", "tech_pulse", "cinematic"):
        out_wav = tmp_path / f"bgm_{style}.wav"
        _synthesize_styled_bgm_wav(out_wav, duration_sec=2.5, bgm_style=style)
        assert out_wav.is_file() and out_wav.stat().st_size > 10_000
        with wave.open(str(out_wav), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 24000
            assert wf.getnframes() >= 24000 * 2
        digests[style] = hashlib.sha256(out_wav.read_bytes()).hexdigest()

    assert len(set(digests.values())) == 3


@pytest.mark.asyncio
async def test_storyboard_timeline_rerender_all_motions(client, api_key, seeded_variant):
    variant_id = seeded_variant["variant_id"]
    headers = {"X-API-Key": api_key}

    # Attach an infographic first to verify timeline re-render preserves non-video assets
    pre_info = await client.post(
        f"/api/v3/studio/variants/{variant_id}/infographic",
        headers=headers,
        json={"layout": "hero_overlay", "theme": "tech_blueprint", "anti_dup": True},
    )
    assert pre_info.status_code == 200

    # Reorder & expand scenes to cover all 4 camera motions + tech_pulse BGM + custom voice preset
    updated_scenes = [
        {
            "headline": "01 · 镜头推进：核心结论先行",
            "subline": "Zoom In 运镜",
            "narration": "先把结论摆在前面，多模态时间轴引擎让短视频二创彻底自动化。",
            "points": ["自定义时长与镜头", "毫秒级字幕对齐"],
            "duration": 1.8,
            "motion": "zoom_in",
        },
        {
            "headline": "02 · 镜头拉出：全景架构拆解",
            "subline": "Zoom Out 运镜",
            "narration": "拉远看清全貌，从卡片渲染到音频混音全部由声明式管线驱动。",
            "points": ["2x DPR 视觉素材", "FFmpeg 实时合成"],
            "duration": 1.6,
            "motion": "zoom_out",
        },
        {
            "headline": "03 · 横向左移：节奏配乐闪避",
            "subline": "Pan Left 运镜",
            "narration": "内置科技脉冲与电影感配乐，人声开口时背景音乐自动闪避。",
            "points": ["Tech Pulse 律动配乐", "Sidechain 自动压限"],
            "duration": 1.6,
            "motion": "pan_left",
        },
        {
            "headline": "04 · 横向右移：一键出片交付",
            "subline": "Pan Right 运镜",
            "narration": "校验通过即可直发全平台，立即体验第三代创作工作台。",
            "points": ["ffprobe 完整性校验", "全平台高画质直发"],
            "duration": 1.8,
            "motion": "pan_right",
        },
    ]

    resp = await client.put(
        f"/api/v3/studio/variants/{variant_id}/scenes",
        headers=headers,
        json={
            "scenes": updated_scenes,
            "voice_config": {
                "voice_preset": "zh-CN-YunxiNeural",
                "bgm_style": "tech_pulse",
                "speed": 1.08,
                "enable_bgm_ducking": True,
            },
            "theme": "tech_blueprint",
            "rerender_video": True,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["ok"] is True
    assert data["variant_id"] == variant_id
    assert len(data["scenes"]) == 4
    assert [s["motion"] for s in data["scenes"]] == ["zoom_in", "zoom_out", "pan_left", "pan_right"]
    assert data["voice_config"]["bgm_style"] == "tech_pulse"
    assert data["voice_config"]["voice_preset"] == "zh-CN-YunxiNeural"

    video_asset = data["video_asset"]
    assert video_asset is not None
    assert video_asset["kind"] == "video"
    assert video_asset["bgm_style"] == "tech_pulse"
    assert video_asset["motions"] == ["zoom_in", "zoom_out", "pan_left", "pan_right"]

    # Real ffprobe validation on the generated MP4
    probe = await ffprobe_validate(video_asset["local_path"])
    assert probe["ok"] is True
    assert probe["width"] == 1080
    assert probe["height"] == 1920
    assert probe["duration"] > 2.0
    assert probe["video_codec"] == "h264"
    assert probe["audio_codec"] == "aac"

    # Verify DB persistence of scenes, voice_config, and preserved infographic assets
    factory = get_session_factory()
    async with factory() as db:
        refreshed = await db.get(ContentVariant, variant_id)
        assert refreshed is not None
        assert refreshed.theme == "tech_blueprint"
        assert len(refreshed.script_scenes_json) == 4
        assert refreshed.voice_config_json["bgm_style"] == "tech_pulse"
        assert refreshed.media_assets_json[0]["kind"] == "video"
        assert any(a.get("kind") == "infographic" for a in refreshed.media_assets_json)


@pytest.mark.asyncio
async def test_sse_produce_stream_stages_and_complete(client, api_key):
    headers = {"X-API-Key": api_key}
    resp = await client.get(
        "/api/v3/studio/produce-stream",
        headers=headers,
        params={
            "platforms": "xiaohongshu,douyin",
            "modalities": "image_cards,short_video",
            "theme": "editorial_warm",
            "target_language": "zh",
            "ab_testing": "false",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse_events(resp.text)
    stage_events = [payload for ev, payload in events if ev == "stage"]
    complete_events = [payload for ev, payload in events if ev == "complete"]
    error_events = [payload for ev, payload in events if ev == "error"]

    assert not error_events, f"Unexpected SSE error: {error_events}"
    assert [s["stage"] for s in stage_events] == ["init", "freeze_master", "dag_render", "editorial_gate"]
    assert [s["progress"] for s in stage_events] == [10, 25, 55, 80]

    assert len(complete_events) == 1
    completed = complete_events[0]
    assert completed["master"]["id"].startswith("mst_")
    assert len(completed["variants"]) == 2
    assert completed["dag_metrics"]["variants_count"] == 2

    # Verify every variant has fresh signed URLs pointing to testserver
    for v in completed["variants"]:
        assert len(v["media_assets"]) >= 1
        assert v["media_assets"][0]["signed_url"].startswith("http://testserver/api/media/signed/")

    # Confirm DB commit occurred before complete event by querying /api/content/masters
    masters_resp = await client.get("/api/content/masters", headers=headers)
    assert masters_resp.status_code == 200
    master_ids = {m["id"] for m in masters_resp.json()}
    assert completed["master"]["id"] in master_ids
