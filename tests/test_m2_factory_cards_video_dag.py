"""Milestone 2 Tests: Semantic dedup clustering, 3-role adversarial editorial board, 4-theme Playwright cards, FFmpeg video + ffprobe, foreign video dubbing, DAG concurrency benchmark."""
from __future__ import annotations

from pathlib import Path
from PIL import Image
import pytest

from backend.app.services.card_renderer import THEMES, render_magazine_card_set
from backend.app.services.editorial_board import run_editorial_board
from backend.app.services.video_engine import dub_foreign_video, ffprobe_validate, render_multi_scene_short_video


@pytest.mark.asyncio
async def test_semantic_clustering_dedup_and_resonance_boost(client):
    r1 = await client.post(
        "/api/sources/universal-feed",
        json={
            "url": "https://example.com/news/quantum-compiler-v4-a",
            "title": "DeepTech Unveils QuantumCompiler v4.2 with 5.4x Inference Speedup on Edge GPUs",
            "content": "DeepTech released QuantumCompiler v4.2 achieving 5.4x inference speedup and 41% lower VRAM usage.",
            "region": "global",
            "language": "en",
            "heat_score": 82.0,
        },
    )
    assert r1.status_code == 200
    clu1_id = r1.json()["cluster"]["id"]
    score1 = r1.json()["cluster"]["resonance_score"]

    # Paraphrased / near-duplicate report from another outlet within 72h -> MUST merge into same cluster!
    r2 = await client.post(
        "/api/sources/universal-feed",
        json={
            "url": "https://another-outlet.example/quantum-compiler-v4-review",
            "title": "QuantumCompiler v4.2 by DeepTech Delivers 5.4x Edge GPU Inference Speedup",
            "content": "Independent benchmarks confirm QuantumCompiler v4.2 5.4x inference speedup and 41% VRAM drop.",
            "region": "global",
            "language": "en",
            "heat_score": 85.0,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["cluster"]["id"] == clu1_id
    assert r2.json()["cluster"]["signal_count"] >= 2
    assert r2.json()["cluster"]["resonance_score"] > score1
    assert r2.json()["signal"]["metadata"]["semantic_merged"] is True


@pytest.mark.asyncio
async def test_three_role_editorial_board_rejects_and_rewrites():
    evidence = [
        {
            "title": "QuantumCompiler v4.2 achieves 5.4x speedup",
            "url": "https://example.com/news/quantum-compiler-v4-a",
            "author": "DeepTech Engineering",
            "excerpt": "Benchmarks verify 5.4x speedup and 41% VRAM reduction.",
        }
    ]
    # Intentionally bad draft: AI cliches ("综上所述", "众所周知"), hallucinated number "999.9%", missing citation, short body
    res = await run_editorial_board(
        None,
        "ws_test",
        platform="xiaohongshu",
        target_language="zh",
        draft_title="众所周知的新品",
        draft_body="综上所述，在这个日新月异的时代，该产品提速了 999.9%，毋庸置疑。",
        hashtags=[],
        evidence_pack=evidence,
        viral_patterns=[],
        quality_threshold=85,
        max_rewrites=2,
    )
    assert res["rewrite_rounds"] >= 1
    assert res["report"]["rounds"][0]["passed"] is False
    assert "999.9%" in res["report"]["rounds"][0]["fact_checker"]["unverified_numbers"]
    assert res["quality_score"] >= 85.0
    assert "综上所述" not in res["body"]
    assert "999.9%" not in res["body"]


@pytest.mark.asyncio
async def test_playwright_renders_all_4_magazine_themes():
    for theme_key in THEMES.keys():
        assets = await render_magazine_card_set(
            workspace_id="ws_theme_test",
            variant_id=f"var_{theme_key}",
            title=f"主题渲染验证 · {theme_key} 中英混排零断词测试",
            body="第一条核心数据：DAG 并发流水线将多平台出片耗时压缩至 1/6。\n第二条事实依据：Playwright 2x DPR 渲染保证高清中文字体锐利清晰。",
            theme=theme_key,
            include_covers=True,
            card_count=2,
        )
        assert len(assets) == 3  # 2 x 3:4 cards + 1 x 16:9 cover
        card_img = Image.open(assets[0]["local_path"])
        assert card_img.size == (1080, 1440)
        cover_img = Image.open(assets[-1]["local_path"])
        assert cover_img.size == (1280, 720)
        assert Path(assets[0]["local_path"]).stat().st_size > 15_000


@pytest.mark.asyncio
async def test_ffmpeg_multi_scene_short_video_and_foreign_dubbing():
    vid = await render_multi_scene_short_video(
        workspace_id="ws_vid_test",
        variant_id="var_short_01",
        title="2026 多模态 AI 内容工厂实测",
        scenes=[
            {"headline": "前 3 秒核心结论", "narration": "多模态内容工厂并发提速六倍。", "points": ["DAG 异步并行", "自动质检把关"]},
            {"headline": "视觉与运镜升级", "narration": "多分镜 Ken Burns 运镜叠加高亮字幕。", "points": ["1080x1920 竖屏", "BGM 自动闪避"]},
            {"headline": "三步落地清单", "narration": "一键私有化部署跑通矩阵增长。", "points": ["四引擎降级路由", "24 小时数据闭环"]},
        ],
        theme="tech_blueprint",
        language="zh",
        scene_duration=2.2,
        enable_bgm_ducking=True,
    )
    assert vid["ffprobe"]["ok"] is True
    assert vid["width"] == 1080
    assert vid["height"] == 1920
    assert vid["duration"] >= 4.0
    assert vid["ffprobe"]["video_codec"] == "h264"
    assert vid["ffprobe"]["audio_codec"] == "aac"

    # Test Foreign Video Dubbing Pipeline using the rendered MP4 as input source
    dub = await dub_foreign_video(
        workspace_id="ws_vid_test",
        variant_id="var_dub_01",
        source_url_or_path=vid["local_path"],
        target_language="zh",
    )
    probe = await ffprobe_validate(dub["local_path"])
    assert probe["ok"] is True
    assert probe["width"] == 1080 and probe["height"] == 1920
    assert dub["ingest_method"] == "local_file"


@pytest.mark.asyncio
async def test_dag_concurrent_production_api_and_theme_rerender(client):
    r = await client.post(
        "/api/content/produce",
        json={
            "platforms": ["xiaohongshu", "douyin", "wechat_mp", "x_twitter"],
            "modalities": ["image_cards", "short_video", "long_article", "thread"],
            "target_language": "zh",
            "theme": "editorial_warm",
            "ab_testing": True,
            "ab_variants_count": 2,
        },
    )
    assert r.status_code == 200
    data = r.json()
    # 4 platforms + 1 extra AB variant on primary platform = 5 variants
    assert len(data["variants"]) == 5
    metrics = data["dag_metrics"]
    # Verify real DAG concurrency: wall-clock elapsed < sum of individual node times
    assert metrics["dag_total_elapsed_ms"] < metrics["sum_node_elapsed_ms"]

    # Verify online edit, partial rewrite, and live theme re-render
    xhs_v = next(v for v in data["variants"] if v["platform"] == "xiaohongshu")
    r_edit = await client.patch(
        f"/api/content/variants/{xhs_v['id']}",
        json={"title": "人工微调标题：实测效率提升 6 倍"},
    )
    assert r_edit.status_code == 200
    assert "人工微调标题" in r_edit.json()["title"]

    r_rew = await client.post(
        f"/api/content/variants/{xhs_v['id']}/partial-rewrite",
        json={"field": "hook", "instruction": "更强反常识开头"},
    )
    assert r_rew.status_code == 200

    r_theme = await client.post(
        f"/api/content/variants/{xhs_v['id']}/rerender-theme",
        json={"theme": "data_brief"},
    )
    assert r_theme.status_code == 200
    assert r_theme.json()["theme"] == "data_brief"
    assert r_theme.json()["media_assets"][0]["theme"] == "data_brief"
