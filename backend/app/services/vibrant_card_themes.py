"""OmniMedia Studio v4.0 — Vibrant Studio Card Themes & Playwright 2x Visual Engine.

Renders App Store Editorial–grade 1080x1440 (3:4, 2x DPR) visual assets:
- 3 vibrant themes: coral_sunset, azure_prism, emerald_botanical
- 2 flagship v4 layouts:
  1. radar_scorecard — Full 6-axis SVG Viral Score Radar Chart + giant overall score badge + 6 dimension bars
  2. quote_poster    — App Store Editorial Story–inspired vibrant prism gradient + frosted glass quote poster
"""
from __future__ import annotations

import html
import math
import re
import uuid
from typing import Any

from ..core.storage import get_storage
from .card_renderer import render_pool
from .infographic_renderer import apply_anti_dup_perturbation


VIBRANT_THEMES: dict[str, dict[str, str]] = {
    "coral_sunset": {
        "id": "coral_sunset",
        "name": "晨曦珊瑚 (Coral Sunset)",
        "en_name": "Coral Sunset",
        "tagline": "暖桃白画布 · 活力珊瑚橙 · 琥珀金点缀",
        "bg": "#FFF7F2",
        "surface": "#FFFFFF",
        "surface_tint": "#FFF1E8",
        "ink": "#1F1714",
        "muted": "#6B564C",
        "accent": "#F4512C",
        "accent_soft": "#FFE8DF",
        "secondary": "#F59E0B",
        "secondary_soft": "#FEF3C7",
        "tertiary": "#E11D48",
        "border": "#F2DDD0",
        "wash_a": "rgba(244, 81, 44, 0.16)",
        "wash_b": "rgba(245, 158, 11, 0.18)",
        "poster_grad": "linear-gradient(142deg, #FFE6D8 0%, #FFB899 38%, #F4512C 78%, #D97706 100%)",
        "prism_1": "#FF6B4A",
        "prism_2": "#FBBF24",
        "prism_3": "#FB7185",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', -apple-system, sans-serif",
    },
    "azure_prism": {
        "id": "azure_prism",
        "name": "蔚蓝棱镜 (Azure Prism)",
        "en_name": "Azure Prism",
        "tagline": "晴空象牙白 · 宝石钴蓝 · 冰川青晶透质感",
        "bg": "#F2F8FF",
        "surface": "#FFFFFF",
        "surface_tint": "#EBF4FF",
        "ink": "#0F1B33",
        "muted": "#4B6080",
        "accent": "#2563EB",
        "accent_soft": "#DBEAFE",
        "secondary": "#06B6D4",
        "secondary_soft": "#CFFAFE",
        "tertiary": "#0284C7",
        "border": "#D1E2FA",
        "wash_a": "rgba(37, 99, 235, 0.14)",
        "wash_b": "rgba(6, 182, 212, 0.16)",
        "poster_grad": "linear-gradient(142deg, #DCEEFF 0%, #93C5FD 38%, #2563EB 76%, #06B6D4 100%)",
        "prism_1": "#3B82F6",
        "prism_2": "#06B6D4",
        "prism_3": "#38BDF8",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', -apple-system, sans-serif",
    },
    "emerald_botanical": {
        "id": "emerald_botanical",
        "name": "翡翠植萃 (Emerald Botanical)",
        "en_name": "Emerald Botanical",
        "tagline": "清润薄荷白 · 翡翠绿 · 暖柑橘生命力撞色",
        "bg": "#F2FBF7",
        "surface": "#FFFFFF",
        "surface_tint": "#E9F8F1",
        "ink": "#0F291E",
        "muted": "#47695A",
        "accent": "#059669",
        "accent_soft": "#D1FAE5",
        "secondary": "#EA580C",
        "secondary_soft": "#FFEDD5",
        "tertiary": "#0D9488",
        "border": "#CBE9DC",
        "wash_a": "rgba(5, 150, 105, 0.15)",
        "wash_b": "rgba(234, 88, 12, 0.13)",
        "poster_grad": "linear-gradient(142deg, #D9F7EA 0%, #6EE7B7 38%, #059669 76%, #EA580C 100%)",
        "prism_1": "#10B981",
        "prism_2": "#FB923C",
        "prism_3": "#14B8A6",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', -apple-system, sans-serif",
    },
}

VIBRANT_LAYOUTS: tuple[str, ...] = ("radar_scorecard", "quote_poster")

DEFAULT_RADAR_DIMENSIONS: list[dict[str, Any]] = [
    {"key": "hook", "label": "钩子张力", "en": "Hook", "score": 96},
    {"key": "depth", "label": "信息密度", "en": "Depth", "score": 93},
    {"key": "resonance", "label": "情绪共鸣", "en": "Resonance", "score": 91},
    {"key": "visual", "label": "视觉冲击", "en": "Visual", "score": 95},
    {"key": "share", "label": "传播转发", "en": "Share", "score": 92},
    {"key": "action", "label": "转化落地", "en": "Action", "score": 94},
]

_KEY_LABEL_MAP: dict[str, tuple[str, str]] = {
    "hook": ("钩子张力", "Hook"),
    "hook_strength": ("钩子张力", "Hook"),
    "depth": ("信息密度", "Depth"),
    "info_density": ("信息密度", "Depth"),
    "resonance": ("情绪共鸣", "Resonance"),
    "emotion": ("情绪共鸣", "Resonance"),
    "visual": ("视觉冲击", "Visual"),
    "visual_appeal": ("视觉冲击", "Visual"),
    "share": ("传播转发", "Share"),
    "shareability": ("传播转发", "Share"),
    "action": ("转化落地", "Action"),
    "cta": ("转化落地", "Action"),
    "compliance": ("合规安全", "Safety"),
    "originality": ("原创独特", "Originality"),
}


def list_vibrant_themes() -> list[dict[str, str]]:
    """Return metadata for all v4 vibrant visual themes."""
    return [
        {
            "id": key,
            "name": cfg["name"],
            "en_name": cfg["en_name"],
            "tagline": cfg["tagline"],
            "bg": cfg["bg"],
            "accent": cfg["accent"],
            "secondary": cfg["secondary"],
            "ink": cfg["ink"],
        }
        for key, cfg in VIBRANT_THEMES.items()
    ]


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _grade_for_score(score: int) -> str:
    if score >= 90:
        return "S 级爆款潜力"
    if score >= 80:
        return "A+ 高潜内容"
    if score >= 70:
        return "A 级稳健输出"
    return "B 级待优化打磨"


def _normalize_radar_dimensions(
    scores: dict[str, float | int] | list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Normalize caller-supplied score dict or list into exactly 6 clean radar dimensions."""
    if not scores:
        return [dict(d) for d in DEFAULT_RADAR_DIMENSIONS]

    result: list[dict[str, Any]] = []
    if isinstance(scores, dict):
        for raw_key, raw_val in list(scores.items())[:6]:
            key_str = str(raw_key).strip()
            mapped = _KEY_LABEL_MAP.get(key_str.lower())
            label = mapped[0] if mapped else key_str
            en = mapped[1] if mapped else ""
            try:
                val = max(0, min(100, int(round(float(raw_val)))))
            except (TypeError, ValueError):
                val = 85
            result.append({"key": key_str, "label": label, "en": en, "score": val})
    elif isinstance(scores, list):
        for idx, item in enumerate(scores[:6]):
            if not isinstance(item, dict):
                continue
            key_str = str(item.get("key") or item.get("id") or f"dim_{idx + 1}")
            mapped = _KEY_LABEL_MAP.get(key_str.lower())
            label = str(item.get("label") or item.get("name") or (mapped[0] if mapped else f"维度 {idx + 1}")).strip()
            en = str(item.get("en") or (mapped[1] if mapped else "")).strip()
            try:
                val = max(0, min(100, int(round(float(item.get("score", item.get("value", 85)))))))
            except (TypeError, ValueError):
                val = 85
            result.append({"key": key_str, "label": label, "en": en, "score": val})

    # Pad to exactly 6 axes using defaults without duplicating keys
    existing_keys = {d["key"] for d in result}
    for default_dim in DEFAULT_RADAR_DIMENSIONS:
        if len(result) >= 6:
            break
        if default_dim["key"] not in existing_keys:
            result.append(dict(default_dim))
            existing_keys.add(default_dim["key"])

    return result[:6]


def _build_radar_svg(dimensions: list[dict[str, Any]], theme: dict[str, str]) -> str:
    """Build a crisp 6-axis hexagonal SVG radar chart with zero text clipping."""
    cx, cy = 230.0, 114.0
    max_r = 72.0
    n = 6

    def _pt(index: int, ratio: float) -> tuple[float, float]:
        angle = math.radians(-90 + index * (360 / n))
        return (
            cx + max_r * ratio * math.cos(angle),
            cy + max_r * ratio * math.sin(angle),
        )

    parts: list[str] = [
        "<defs>",
        f'<linearGradient id="radarFillGrad" x1="0%" y1="0%" x2="100%" y2="100%">',
        f'  <stop offset="0%" stop-color="{theme["accent"]}" stop-opacity="0.34" />',
        f'  <stop offset="100%" stop-color="{theme["secondary"]}" stop-opacity="0.22" />',
        "</linearGradient>",
        f'<linearGradient id="radarStrokeGrad" x1="0%" y1="0%" x2="100%" y2="100%">',
        f'  <stop offset="0%" stop-color="{theme["accent"]}" />',
        f'  <stop offset="100%" stop-color="{theme["secondary"]}" />',
        "</linearGradient>",
        "</defs>",
    ]

    # Concentric hexagonal grid rings
    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{_pt(i, ring)[0]:.1f},{_pt(i, ring)[1]:.1f}" for i in range(n))
        fill = theme["surface_tint"] if ring == 1.0 else "none"
        fill_op = "0.52" if ring == 1.0 else "0"
        stroke_w = "1.4" if ring == 1.0 else "1"
        dash = "" if ring == 1.0 else ' stroke-dasharray="3,3"'
        parts.append(
            f'<polygon points="{pts}" fill="{fill}" fill-opacity="{fill_op}" '
            f'stroke="{theme["border"]}" stroke-width="{stroke_w}"{dash} />'
        )

    # Spoke axes
    for i in range(n):
        x2, y2 = _pt(i, 1.0)
        parts.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{theme["border"]}" stroke-width="1" />'
        )

    # Data polygon
    data_coords = [_pt(i, max(0.12, dimensions[i]["score"] / 100.0)) for i in range(n)]
    data_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in data_coords)
    parts.append(
        f'<polygon points="{data_pts}" fill="url(#radarFillGrad)" '
        f'stroke="url(#radarStrokeGrad)" stroke-width="2.6" stroke-linejoin="round" />'
    )

    # Vertex dots + crisp labels positioned with generous margins
    label_positions = [
        (cx, 17.0, "middle"),       # 0: top
        (316.0, 68.0, "start"),     # 1: top-right
        (316.0, 160.0, "start"),    # 2: bottom-right
        (cx, 212.0, "middle"),      # 3: bottom
        (144.0, 160.0, "end"),      # 4: bottom-left
        (144.0, 68.0, "end"),       # 5: top-left
    ]

    for i, dim in enumerate(dimensions):
        vx, vy = data_coords[i]
        dot_color = theme["accent"] if i % 2 == 0 else theme["secondary"]
        parts.append(
            f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="5.2" fill="{dot_color}" '
            f'stroke="#FFFFFF" stroke-width="2" />'
        )
        lx, ly, anchor = label_positions[i]
        safe_lbl = html.escape(dim["label"])
        score_val = dim["score"]
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
            f'font-size="12" font-weight="800" fill="{theme["ink"]}">'
            f'{safe_lbl} <tspan fill="{dot_color}" font-weight="800">{score_val}</tspan></text>'
        )

    return (
        '<svg viewBox="0 0 460 226" width="100%" height="226" '
        'xmlns="http://www.w3.org/2000/svg">'
        + "".join(parts)
        + "</svg>"
    )


def build_radar_scorecard_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    dimensions: list[dict[str, Any]],
    overall_score: int,
    grade_label: str,
    badge: str,
    watermark_text: str,
) -> str:
    """Build complete HTML for the 3:4 (1080x1440 @ 2x) Viral Radar Scorecard."""
    t = VIBRANT_THEMES.get(theme_key, VIBRANT_THEMES["coral_sunset"])
    safe_title = html.escape(_normalize_whitespace(title) or "爆款内容六维质量诊断")
    safe_sub = html.escape(
        _normalize_whitespace(subtitle) or "全链路 AI 爆款潜力评估 · 钩子、密度、共鸣、视觉与转化量化拆解"
    )
    safe_badge = html.escape(_normalize_whitespace(badge) or "PRISM ATELIER · VIRAL SCORECARD")
    safe_grade = html.escape(_normalize_whitespace(grade_label) or _grade_for_score(overall_score))
    safe_wm = html.escape(_normalize_whitespace(watermark_text) or "OmniMedia Studio v4.0 · Prism Atelier")

    radar_svg = _build_radar_svg(dimensions, t)

    # Radial progress ring math (r=27 -> C=169.65)
    ring_c = 2 * math.pi * 27.0
    ring_offset = ring_c * (1.0 - max(0, min(100, overall_score)) / 100.0)

    # Top dimension callout
    top_dim = max(dimensions, key=lambda d: d["score"])
    avg_dim = round(sum(d["score"] for d in dimensions) / max(1, len(dimensions)), 1)

    bar_cards: list[str] = []
    bar_colors = [t["accent"], t["secondary"], t["tertiary"], t["accent"], t["secondary"], t["tertiary"]]
    for idx, dim in enumerate(dimensions):
        color = bar_colors[idx % len(bar_colors)]
        safe_lbl = html.escape(dim["label"])
        bar_cards.append(
            f'<div class="dim-tile">'
            f'  <div class="dim-top">'
            f'    <span class="dim-name"><i class="dim-dot" style="background:{color};"></i>{safe_lbl}</span>'
            f'    <span class="dim-score" style="color:{color};">{dim["score"]}</span>'
            f"  </div>"
            f'  <div class="dim-track"><div class="dim-fill" style="width:{dim["score"]}%;background:{color};"></div></div>'
            f"</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background-color: {t["bg"]};
    background-image:
      radial-gradient(360px 280px at 8% 4%, {t["wash_a"]}, transparent 70%),
      radial-gradient(380px 300px at 94% 92%, {t["wash_b"]}, transparent 72%);
    color: {t["ink"]};
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: break-word;
  }}
  .canvas {{
    width: 100%; height: 100%;
    padding: 22px 24px 18px;
    display: flex; flex-direction: column; justify-content: space-between; gap: 11px;
  }}
  .top-bar {{
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 8px;
    border-bottom: 1.5px solid {t["border"]};
  }}
  .badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: {t["accent_soft"]}; color: {t["accent"]};
    font-size: 10px; font-weight: 800; letter-spacing: 0.08em;
    padding: 4px 10px; border-radius: 999px;
  }}
  .edition {{
    font-size: 10.5px; font-weight: 700; color: {t["muted"]}; letter-spacing: 0.08em;
  }}
  .header {{
    display: flex; flex-direction: column; gap: 4px;
  }}
  .title {{
    font-family: {t["font_display"]};
    font-size: 21px; line-height: 1.26; font-weight: 800; color: {t["ink"]};
    letter-spacing: -0.015em;
  }}
  .subtitle {{
    font-size: 11.5px; line-height: 1.45; color: {t["muted"]}; font-weight: 500;
  }}
  .score-hero {{
    position: relative; overflow: hidden;
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 15px;
    padding: 12px 16px;
    display: flex; align-items: center; gap: 16px;
    box-shadow: 0 8px 22px rgba(15, 23, 42, 0.055);
  }}
  .score-hero::before {{
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 3.5px;
    background: linear-gradient(90deg, {t["accent"]} 0%, {t["secondary"]} 100%);
  }}
  .ring-box {{
    position: relative; width: 66px; height: 66px; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
  }}
  .ring-num {{
    position: absolute;
    font-size: 21px; font-weight: 900; color: {t["accent"]};
    font-variant-numeric: tabular-nums;
  }}
  .score-copy {{
    flex: 1; min-width: 0;
    display: flex; flex-direction: column; gap: 4px;
  }}
  .score-line {{
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  }}
  .score-big {{
    font-size: 22px; font-weight: 900; color: {t["ink"]};
    font-variant-numeric: tabular-nums; letter-spacing: -0.02em;
  }}
  .score-denom {{
    font-size: 13px; font-weight: 700; color: {t["muted"]};
  }}
  .grade-pill {{
    display: inline-flex; align-items: center;
    background: {t["accent"]}; color: #FFFFFF;
    font-size: 10.5px; font-weight: 800; padding: 3px 10px; border-radius: 999px;
  }}
  .score-note {{
    font-size: 11px; line-height: 1.4; color: {t["muted"]};
  }}
  .score-note strong {{ color: {t["ink"]}; }}
  .radar-panel {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 16px;
    padding: 8px 12px 6px;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05);
  }}
  .dim-grid {{
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px;
  }}
  .dim-tile {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 11px;
    padding: 8px 11px;
    display: flex; flex-direction: column; gap: 6px;
    box-shadow: 0 3px 10px rgba(15, 23, 42, 0.035);
  }}
  .dim-top {{
    display: flex; justify-content: space-between; align-items: center; gap: 6px;
  }}
  .dim-name {{
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 11.5px; font-weight: 700; color: {t["ink"]};
  }}
  .dim-dot {{
    width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0;
  }}
  .dim-score {{
    font-size: 13px; font-weight: 900; font-variant-numeric: tabular-nums;
  }}
  .dim-track {{
    width: 100%; height: 6px; border-radius: 999px;
    background: {t["surface_tint"]}; overflow: hidden;
  }}
  .dim-fill {{
    height: 100%; border-radius: 999px;
  }}
  .footer {{
    border-top: 1px solid {t["border"]};
    padding-top: 8px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 10px; color: {t["muted"]};
  }}
  .brand {{
    font-weight: 800; color: {t["ink"]}; letter-spacing: 0.05em;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="top-bar">
      <div class="badge">● {safe_badge}</div>
      <div class="edition">3:4 HD · 2X DPR</div>
    </div>

    <div class="header">
      <h1 class="title">{safe_title}</h1>
      <p class="subtitle">{safe_sub}</p>
    </div>

    <div class="score-hero">
      <div class="ring-box">
        <svg viewBox="0 0 66 66" width="66" height="66" xmlns="http://www.w3.org/2000/svg">
          <circle cx="33" cy="33" r="27" fill="none" stroke="{t["accent_soft"]}" stroke-width="6" />
          <circle cx="33" cy="33" r="27" fill="none" stroke="{t["accent"]}" stroke-width="6"
            stroke-linecap="round"
            stroke-dasharray="{ring_c:.2f}"
            stroke-dashoffset="{ring_offset:.2f}"
            transform="rotate(-90 33 33)" />
        </svg>
        <span class="ring-num">{overall_score}</span>
      </div>
      <div class="score-copy">
        <div class="score-line">
          <span class="score-big">{overall_score} <span class="score-denom">/ 100</span></span>
          <span class="grade-pill">{safe_grade}</span>
        </div>
        <div class="score-note">
          核心优势：<strong>{html.escape(top_dim["label"])} ({top_dim["score"]})</strong> · 六维均值 <strong>{avg_dim}</strong> · 建议直接进入发布矩阵
        </div>
      </div>
    </div>

    <div class="radar-panel">
      {radar_svg}
    </div>

    <div class="dim-grid">
      {"".join(bar_cards)}
    </div>

    <div class="footer">
      <span class="brand">OMNIMEDIA STUDIO v4.0</span>
      <span>{safe_wm}</span>
    </div>
  </div>
</body>
</html>"""


def build_quote_poster_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    quote: str,
    takeaways: list[str],
    badge: str,
    watermark_text: str,
) -> str:
    """Build complete HTML for the 3:4 (1080x1440 @ 2x) Editorial Story Quote Poster."""
    t = VIBRANT_THEMES.get(theme_key, VIBRANT_THEMES["coral_sunset"])
    safe_title = html.escape(_normalize_whitespace(title) or "编辑部精选洞察")
    safe_sub = html.escape(_normalize_whitespace(subtitle) or "OmniMedia Studio v4.0 · Prism Atelier Editorial")
    safe_quote = html.escape(_normalize_whitespace(quote) or _normalize_whitespace(title) or "让每一次内容表达都兼具锋芒与美感。")
    safe_badge = html.escape(_normalize_whitespace(badge) or "EDITORIAL STORY · FEATURED")
    safe_wm = html.escape(_normalize_whitespace(watermark_text) or "OmniMedia Studio v4.0 · Prism Atelier")

    clean_takeaways = [_normalize_whitespace(item) for item in (takeaways or []) if _normalize_whitespace(item)][:3]
    if not clean_takeaways:
        clean_takeaways = [
            "多源实时信号聚合与事实核验，拒绝空洞水文",
            "六维爆款雷达前置质检，发布前锁定高传播潜质",
            "一键同步图文卡片与竖屏视频，全矩阵高效复利",
        ]

    # Scale quote font size cleanly based on length so long quotes never truncate or overflow
    q_len = len(safe_quote)
    quote_size = "25px" if q_len <= 42 else ("21px" if q_len <= 84 else "18px")

    takeaway_rows = []
    badge_palette = [t["accent"], t["secondary"], t["tertiary"]]
    for idx, item in enumerate(clean_takeaways, start=1):
        col = badge_palette[(idx - 1) % len(badge_palette)]
        takeaway_rows.append(
            f'<div class="takeaway-row">'
            f'  <span class="takeaway-num" style="background:{col};">{idx:02d}</span>'
            f'  <span class="takeaway-text">{html.escape(item)}</span>'
            f"</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background: {t["poster_grad"]};
    color: {t["ink"]};
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: break-word;
  }}
  .stage {{
    position: relative;
    width: 100%; height: 100%;
    padding: 26px 26px 22px;
    display: flex; flex-direction: column; justify-content: space-between; gap: 16px;
  }}
  .prism-art {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    z-index: 0; pointer-events: none;
  }}
  .top-row, .glass-card, .footer-pill {{
    position: relative; z-index: 2;
  }}
  .top-row {{
    display: flex; justify-content: space-between; align-items: center;
  }}
  .story-badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: rgba(255, 255, 255, 0.86);
    border: 1px solid rgba(255, 255, 255, 0.95);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 5px 13px; border-radius: 999px;
    font-size: 10px; font-weight: 800; letter-spacing: 0.09em;
    color: {t["accent"]};
    box-shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
  }}
  .issue-tag {{
    background: rgba(15, 23, 42, 0.24);
    border: 1px solid rgba(255, 255, 255, 0.38);
    backdrop-filter: blur(10px);
    color: #FFFFFF;
    font-size: 10px; font-weight: 800; letter-spacing: 0.12em;
    padding: 5px 11px; border-radius: 999px;
  }}
  .glass-card {{
    flex: 1;
    background: rgba(255, 255, 255, 0.88);
    border: 1.5px solid rgba(255, 255, 255, 0.94);
    border-radius: 24px;
    padding: 26px 24px 22px;
    backdrop-filter: blur(22px) saturate(160%);
    -webkit-backdrop-filter: blur(22px) saturate(160%);
    box-shadow:
      0 22px 48px rgba(15, 23, 42, 0.16),
      inset 0 1px 0 rgba(255, 255, 255, 0.96);
    display: flex; flex-direction: column; justify-content: space-between; gap: 16px;
  }}
  .card-kicker-row {{
    display: flex; align-items: center; gap: 10px;
  }}
  .accent-bar {{
    width: 38px; height: 4.5px; border-radius: 999px;
    background: linear-gradient(90deg, {t["accent"]} 0%, {t["secondary"]} 100%);
    flex-shrink: 0;
  }}
  .kicker {{
    font-size: 12px; font-weight: 800; color: {t["accent"]};
    letter-spacing: 0.04em;
  }}
  .quote-block {{
    display: flex; flex-direction: column; gap: 8px;
  }}
  .quote-mark {{
    font-family: {t["font_display"]};
    font-size: 52px; line-height: 0.72; font-weight: 900;
    color: {t["accent"]}; opacity: 0.34;
    margin-bottom: -4px;
  }}
  .quote-text {{
    font-family: {t["font_display"]};
    font-size: {quote_size}; line-height: 1.42; font-weight: 800;
    color: {t["ink"]};
    letter-spacing: -0.01em;
  }}
  .quote-sub {{
    font-size: 12px; line-height: 1.5; color: {t["muted"]}; font-weight: 600;
    margin-top: 2px;
  }}
  .takeaways {{
    border-top: 1px solid {t["border"]};
    padding-top: 14px;
    display: flex; flex-direction: column; gap: 9px;
  }}
  .takeaways-label {{
    font-size: 10px; font-weight: 800; letter-spacing: 0.1em;
    color: {t["muted"]}; text-transform: uppercase;
  }}
  .takeaway-row {{
    display: flex; align-items: flex-start; gap: 10px;
    background: {t["surface_tint"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
    padding: 9px 12px;
  }}
  .takeaway-num {{
    width: 22px; height: 22px; border-radius: 7px;
    color: #FFFFFF; font-size: 10.5px; font-weight: 800;
    display: inline-flex; align-items: center; justify-content: center;
    flex-shrink: 0; margin-top: 1px;
  }}
  .takeaway-text {{
    font-size: 12px; line-height: 1.48; font-weight: 600; color: {t["ink"]};
  }}
  .footer-pill {{
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(14px);
    border-radius: 14px;
    padding: 10px 15px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 10.5px; color: {t["muted"]};
    box-shadow: 0 8px 22px rgba(15, 23, 42, 0.1);
  }}
  .footer-brand {{
    font-weight: 900; color: {t["ink"]}; letter-spacing: 0.06em;
  }}
</style>
</head>
<body>
  <div class="stage">
    <svg class="prism-art" viewBox="0 0 540 720" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="orbA" cx="22%" cy="18%" r="55%">
          <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.72" />
          <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="orbB" cx="84%" cy="80%" r="58%">
          <stop offset="0%" stop-color="{t["prism_2"]}" stop-opacity="0.65" />
          <stop offset="100%" stop-color="{t["prism_1"]}" stop-opacity="0" />
        </radialGradient>
        <linearGradient id="ribbonG" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.55" />
          <stop offset="100%" stop-color="{t["prism_3"]}" stop-opacity="0.22" />
        </linearGradient>
      </defs>
      <circle cx="96" cy="112" r="220" fill="url(#orbA)" />
      <circle cx="468" cy="596" r="245" fill="url(#orbB)" />
      <circle cx="445" cy="126" r="76" fill="none" stroke="rgba(255,255,255,0.48)" stroke-width="14" />
      <circle cx="445" cy="126" r="118" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="2" />
      <polygon points="36,568 128,494 166,628" fill="url(#ribbonG)" stroke="rgba(255,255,255,0.45)" stroke-width="1.5" />
      <path d="M-20,210 C120,140 240,280 560,150" fill="none" stroke="rgba(255,255,255,0.34)" stroke-width="18" stroke-linecap="round" />
      <path d="M-10,610 C180,530 340,670 560,540" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="14" stroke-linecap="round" />
    </svg>

    <div class="top-row">
      <div class="story-badge">✦ {safe_badge}</div>
      <div class="issue-tag">PRISM v4.0</div>
    </div>

    <div class="glass-card">
      <div class="card-kicker-row">
        <span class="accent-bar"></span>
        <span class="kicker">{safe_title}</span>
      </div>

      <div class="quote-block">
        <div class="quote-mark">“</div>
        <h1 class="quote-text">{safe_quote}</h1>
        <p class="quote-sub">{safe_sub}</p>
      </div>

      <div class="takeaways">
        <div class="takeaways-label">KEY TAKEAWAYS · 核心要点</div>
        {"".join(takeaway_rows)}
      </div>
    </div>

    <div class="footer-pill">
      <span class="footer-brand">OMNIMEDIA STUDIO v4.0</span>
      <span>{safe_wm}</span>
    </div>
  </div>
</body>
</html>"""


async def render_v4_vibrant_visual(
    *,
    workspace_id: str,
    variant_id: str,
    layout: str = "radar_scorecard",
    theme: str = "coral_sunset",
    title: str = "爆款内容质量雷达诊断报告",
    subtitle: str = "",
    quote: str = "",
    takeaways: list[str] | None = None,
    scores: dict[str, float | int] | list[dict[str, Any]] | None = None,
    overall_score: int | float | None = None,
    grade_label: str = "",
    badge: str = "",
    watermark_text: str = "OmniMedia Studio v4.0 · Prism Atelier",
    anti_dup: bool = True,
    seed: str = "",
    width: int = 1080,
    height: int = 1440,
) -> dict[str, Any]:
    """Render a 1080x1440 (2x DPR) vibrant v4 studio card via Playwright + anti-dup perturbation."""
    if layout not in VIBRANT_LAYOUTS:
        raise ValueError(
            f"Unsupported vibrant layout '{layout}'. Valid layouts: {list(VIBRANT_LAYOUTS)}"
        )

    theme_key = theme if theme in VIBRANT_THEMES else "coral_sunset"
    theme_cfg = VIBRANT_THEMES[theme_key]

    computed_overall: int | None = None
    if layout == "radar_scorecard":
        dimensions = _normalize_radar_dimensions(scores)
        if overall_score is None:
            computed_overall = int(round(sum(d["score"] for d in dimensions) / len(dimensions)))
        else:
            computed_overall = max(0, min(100, int(round(float(overall_score)))))
        html_doc = build_radar_scorecard_html(
            theme_key=theme_key,
            title=title,
            subtitle=subtitle,
            dimensions=dimensions,
            overall_score=computed_overall,
            grade_label=grade_label,
            badge=badge,
            watermark_text=watermark_text,
        )
    else:  # quote_poster
        html_doc = build_quote_poster_html(
            theme_key=theme_key,
            title=title,
            subtitle=subtitle,
            quote=quote or title,
            takeaways=takeaways or [],
            badge=badge,
            watermark_text=watermark_text,
        )

    png_bytes = await render_pool.screenshot_html(html_doc, width=width, height=height, dpr=2)
    if anti_dup:
        effective_seed = seed or f"{variant_id}:{layout}:{theme_key}:{uuid.uuid4().hex}"
        png_bytes = apply_anti_dup_perturbation(png_bytes, seed=effective_seed)

    storage = get_storage()
    fname = f"v4_{layout}_{theme_key}_{uuid.uuid4().hex[:6]}.png"
    key = f"{workspace_id}/variants/{variant_id}/v4_visuals/{fname}"
    stored = storage.put_bytes(key, png_bytes, content_type="image/png")

    result: dict[str, Any] = {
        "storage_key": stored.storage_key,
        "local_path": stored.local_path,
        "signed_url": stored.signed_url,
        "sha256": stored.sha256,
        "kind": f"v4_{layout}",
        "layout": layout,
        "width": width,
        "height": height,
        "theme": theme_key,
        "theme_name": theme_cfg["name"],
        "filename": fname,
        "anti_dup": anti_dup,
        "size_bytes": stored.size_bytes,
    }
    if computed_overall is not None:
        result["overall_score"] = computed_overall
    return result
