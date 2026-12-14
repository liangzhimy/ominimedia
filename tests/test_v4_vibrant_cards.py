"""Tests for OmniMedia Studio v4.0 Prism Atelier design system & vibrant studio cards."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from backend.app.services.vibrant_card_themes import (
    VIBRANT_LAYOUTS,
    VIBRANT_THEMES,
    build_quote_poster_html,
    build_radar_scorecard_html,
    list_vibrant_themes,
    render_v4_vibrant_visual,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_vibrant_themes_and_layouts_catalog():
    assert set(VIBRANT_THEMES.keys()) == {"coral_sunset", "azure_prism", "emerald_botanical"}
    assert set(VIBRANT_LAYOUTS) == {"radar_scorecard", "quote_poster"}

    catalog = list_vibrant_themes()
    assert len(catalog) == 3
    for item in catalog:
        assert item["bg"].startswith("#")
        assert item["accent"].startswith("#")
        assert item["secondary"].startswith("#")
        assert item["ink"].startswith("#")


def test_html_builders_preserve_full_text_and_svg_radar():
    dims = [
        {"key": "hook", "label": "钩子张力", "score": 96},
        {"key": "depth", "label": "信息密度", "score": 92},
        {"key": "resonance", "label": "情绪共鸣", "score": 90},
        {"key": "visual", "label": "视觉冲击", "score": 95},
        {"key": "share", "label": "传播转发", "score": 93},
        {"key": "action", "label": "转化落地", "score": 94},
    ]
    radar_html = build_radar_scorecard_html(
        theme_key="coral_sunset",
        title="2026 多平台 AI 内容工厂效率跃迁实测",
        subtitle="六维爆款质量评估与实操拆解",
        dimensions=dims,
        overall_score=94,
        grade_label="S 级爆款潜力",
        badge="PRISM SCORECARD",
        watermark_text="OmniMedia Studio v4.0",
    )
    assert "<svg" in radar_html
    assert "94" in radar_html
    assert "S 级爆款潜力" in radar_html
    for d in dims:
        assert d["label"] in radar_html

    long_quote = "真正优秀的创作者工具，应该把复杂的跨平台分发隐于无形，把鲜活的色彩与表达留给灵感本身。"
    poster_html = build_quote_poster_html(
        theme_key="azure_prism",
        title="Prism Atelier Editorial",
        subtitle="App Store 精选设计语言",
        quote=long_quote,
        takeaways=[
            "高饱和宝石色点缀搭配通透留白",
            "六维雷达前置质检，发布即爆款",
            "一键打包跨平台图文与视频套件",
        ],
        badge="EDITORIAL STORY",
        watermark_text="OmniMedia Studio v4.0",
    )
    assert long_quote in poster_html
    assert "高饱和宝石色点缀搭配通透留白" in poster_html
    assert "OmniMedia Studio v4.0" in poster_html


@pytest.mark.asyncio
@pytest.mark.parametrize("theme_key", ["coral_sunset", "azure_prism", "emerald_botanical"])
@pytest.mark.parametrize("layout", ["radar_scorecard", "quote_poster"])
async def test_render_v4_vibrant_visual_all_themes_and_layouts(test_env, theme_key, layout):
    res = await render_v4_vibrant_visual(
        workspace_id="ws_v4_test",
        variant_id=f"var_{theme_key}_{layout}",
        layout=layout,
        theme=theme_key,
        title="OmniMedia Studio v4.0 爆款创作洞察",
        subtitle="App Store Editorial 级高质感视觉资产",
        quote="色彩不是装饰，而是让每一条核心洞察在信息流中脱颖而出的结构语言。",
        takeaways=[
            "3 秒强情绪钩子开场，完播率提升 2.4x",
            "证据溯源母稿保障专业度与长期信任",
            "六维质量雷达自动诊断发布前短板",
        ],
        scores={
            "hook": 95,
            "depth": 93,
            "resonance": 91,
            "visual": 97,
            "share": 92,
            "action": 94,
        },
        overall_score=94,
        grade_label="S 级爆款潜力",
        watermark_text="OmniMedia Studio v4.0 · Verified",
        anti_dup=True,
    )

    assert res["theme"] == theme_key
    assert res["layout"] == layout
    assert res["width"] == 1080
    assert res["height"] == 1440
    assert res["size_bytes"] > 5_000

    out_path = Path(res["local_path"])
    assert out_path.exists()
    raw_bytes = out_path.read_bytes()
    assert hashlib.sha256(raw_bytes).hexdigest() == res["sha256"]

    with Image.open(out_path) as img:
        assert img.format == "PNG"
        assert img.size == (1080, 1440)


@pytest.mark.asyncio
async def test_render_v4_vibrant_visual_anti_dup_uniqueness(test_env):
    first = await render_v4_vibrant_visual(
        workspace_id="ws_v4_antidup",
        variant_id="var_same",
        layout="radar_scorecard",
        theme="coral_sunset",
        title="同源素材去重扰动验证",
        seed="seed-alpha-001",
        anti_dup=True,
    )
    second = await render_v4_vibrant_visual(
        workspace_id="ws_v4_antidup",
        variant_id="var_same",
        layout="radar_scorecard",
        theme="coral_sunset",
        title="同源素材去重扰动验证",
        seed="seed-beta-002",
        anti_dup=True,
    )

    assert first["sha256"] != second["sha256"]
    for item in (first, second):
        p = Path(item["local_path"])
        assert p.exists()
        with Image.open(p) as img:
            assert img.size == (1080, 1440)


@pytest.mark.asyncio
async def test_render_v4_vibrant_visual_rejects_invalid_layout(test_env):
    with pytest.raises(ValueError, match="Unsupported vibrant layout"):
        await render_v4_vibrant_visual(
            workspace_id="ws_v4_err",
            variant_id="var_err",
            layout="unknown_layout",
            theme="coral_sunset",
        )


def test_prism_atelier_css_themes_and_flagship_selectors():
    css_path = REPO_ROOT / "frontend" / "css" / "prism_atelier.css"
    assert css_path.exists()
    css = css_path.read_text(encoding="utf-8")
    assert len(css) > 4_000

    # All 4 required theme blocks
    for marker in (
        ':root[data-theme="prism"]',
        ':root[data-theme="ocean"]',
        ':root[data-theme="midnight"]',
        ':root[data-theme="darkroom"]',
        ':root[data-theme="editorial"]',
    ):
        assert marker in css, f"Missing theme block: {marker}"

    # Accessibility, overflow discipline & v4 flagship components
    for selector in (
        "overflow-x: clip",
        ":focus-visible",
        "@media (prefers-reduced-motion: reduce)",
        ".prism-hero-banner",
        ".prism-app-icon",
        ".quickstart-strip",
        ".platform-badge",
        '[data-platform="xiaohongshu"]',
        '[data-platform="douyin"]',
        '[data-platform="wechat_mp"]',
        '[data-platform="bilibili"]',
        '[data-platform="x_twitter"]',
        '[data-platform="youtube"]',
        ".template-grid",
        ".template-card",
        ".hook-option-card",
        ".radar-card",
        ".quality-pillar-grid",
        ".quality-pillar-card",
        ".notif-drawer",
        ".shortcuts-grid",
        ".nav-icon",
        ".nav-badge",
        ".lang-toggle-btn",
        ".v4-stage-enter",
    ):
        assert selector in css, f"Missing required CSS selector/rule: {selector}"


def test_frontend_v4_js_modules_syntax_and_exports():
    icons_path = REPO_ROOT / "frontend" / "js" / "components" / "icons.js"
    i18n_path = REPO_ROOT / "frontend" / "js" / "components" / "i18n.js"
    assert icons_path.exists()
    assert i18n_path.exists()

    for js_file in (icons_path, i18n_path):
        proc = subprocess.run(
            ["node", "--check", str(js_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"node --check failed for {js_file.name}: {proc.stderr}"

    # Verify ESM runtime exports and behavior via Node
    smoke_script = f"""
    import {{ ICONS, renderIcon, PLATFORM_META, renderPlatformBadge }} from {icons_path.as_uri()!r};
    import {{ DICTIONARY, getLang, setLang, t, applyDomTranslations }} from {i18n_path.as_uri()!r};

    const requiredIcons = [
      "studio_hub", "overview", "sources", "factory", "pipelines", "calendar",
      "intelligence", "accounts", "executors", "publish", "settings",
      "sparkles", "radar", "shield", "rocket", "download", "bell", "globe",
      "keyboard", "sun", "ocean", "moon", "book", "check", "bolt", "wand",
      "chart", "wrench", "play", "zip", "calendar_ai", "trophy", "alert",
      "refresh", "search"
    ];
    for (const key of requiredIcons) {{
      if (!ICONS[key]) throw new Error("Missing icon: " + key);
      const svg = renderIcon(key, {{ size: 20, className: "test-ico" }});
      if (!svg.startsWith("<svg") || !svg.includes('width="20"')) {{
        throw new Error("Invalid SVG for icon: " + key);
      }}
    }}

    const requiredPlatforms = ["xiaohongshu", "douyin", "wechat_mp", "bilibili", "x_twitter", "youtube"];
    for (const p of requiredPlatforms) {{
      if (!PLATFORM_META[p]) throw new Error("Missing platform meta: " + p);
      const badge = renderPlatformBadge(p);
      if (!badge.includes(`data-platform="${{p}}"`)) throw new Error("Bad badge: " + p);
    }}

    if (getLang() !== "zh") throw new Error("Expected default lang zh");
    if (!DICTIONARY.zh["nav.studio_hub"] || !DICTIONARY.en["nav.studio_hub"]) {{
      throw new Error("Missing studio_hub translation");
    }}
    setLang("en");
    if (getLang() !== "en") throw new Error("Expected lang en after setLang");
    if (t("nav.studio_hub") !== DICTIONARY.en["nav.studio_hub"]) {{
      throw new Error("Mismatch on en translation");
    }}
    setLang("zh");
    if (typeof applyDomTranslations !== "function") throw new Error("Missing applyDomTranslations");
    console.log("ESM_OK");
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", smoke_script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"ESM runtime check failed: {proc.stderr}"
    assert "ESM_OK" in proc.stdout
