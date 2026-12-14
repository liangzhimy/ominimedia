"""Magazine-grade Infographic Card Renderer (3 layouts) + Anti-Dup Micro-Perturbation Engine.

Renders crisp 1080x1440 (2x DPR) PNG infographics via PlaywrightRenderPool:
- comparison_chart: SVG horizontal comparison bar chart with data labels, legend & KPI callouts
- timeline_flow: Vertical multi-step workflow/timeline with numbered nodes & SVG connector spine
- hero_overlay: Layered geometric gradient canvas with frosted-glass typography card & watermark
"""
from __future__ import annotations

import hashlib
import html
import io
import re
import random
import uuid
from typing import Any

from PIL import Image

from ..core.storage import get_storage
from .card_renderer import THEMES, render_pool


INFOGRAPHIC_LAYOUTS: list[dict[str, str]] = [
    {
        "id": "comparison_chart",
        "label": "数据对比图 (Comparison Chart)",
        "description": "SVG 横向对比柱状图 + 核心 KPI 卡片 + 图例标注，适合效率/成本/评测类内容",
    },
    {
        "id": "timeline_flow",
        "label": "流程时间轴 (Timeline Flow)",
        "description": "纵向多节点流程图 + 编号徽章 + SVG 连接线，适合拆解工作流与方法论",
    },
    {
        "id": "hero_overlay",
        "label": "毛玻璃大字报 (Hero Glass Overlay)",
        "description": "多层几何渐变画布 + 毛玻璃排版卡片 + 品牌水印，适合金句封面与核心主张",
    },
]

VALID_LAYOUTS: frozenset[str] = frozenset(item["id"] for item in INFOGRAPHIC_LAYOUTS)


def _clean_text(text: str, max_len: int) -> str:
    """Trim whitespace and truncate cleanly without splitting an ASCII/English word."""
    s = re.sub(r"\s+", " ", (text or "").strip())
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    if cut and cut[-1].isascii() and cut[-1].isalnum() and s[max_len].isascii() and s[max_len].isalnum():
        sep = max(cut.rfind(" "), cut.rfind("-"), cut.rfind("："), cut.rfind("，"))
        if sep >= max_len // 2:
            cut = cut[:sep]
    return cut.rstrip(" ,，-：:") + "…"


def _extract_comparison_items(body: str, title: str) -> list[dict[str, Any]]:
    """Auto-extract clean comparison metrics from variant body text, or synthesize structured benchmarks."""
    extracted: list[dict[str, Any]] = []
    # Match clean CJK or whole-word English metric phrases with explicit unit or colon separator
    pattern = re.compile(
        r"(?:^|[\s，。；、])((?:[\u4e00-\u9fff]{2,10}|[A-Za-z][A-Za-z0-9_-]{1,14}(?:\s+[A-Za-z][A-Za-z0-9_-]{1,12})?))\s*(?:[:：]|by\s+)?(\d+(?:\.\d+)?)\s*(%|倍|x|X|h|小时|分钟|min|ms|分|次|万|k|K|USD|\$)"
    )
    seen_labels: set[str] = set()
    for line in (body or "").splitlines():
        clean_line = line.strip().lstrip("-•*0123456789.、 ")
        if not clean_line or clean_line.startswith("#") or "http" in clean_line:
            continue
        for match in pattern.finditer(clean_line):
            lbl = re.sub(r"\b(?:by|of|to|a|an|the|and|with|in|on)\b$", "", match.group(1), flags=re.I).strip(" -·•()（）[]【】,:：")
            val = float(match.group(2))
            unit = (match.group(3) or "").strip()
            if not lbl or len(lbl) < 2 or lbl.lower() in seen_labels or val <= 0:
                continue
            seen_labels.add(lbl.lower())
            extracted.append({"label": _clean_text(lbl, 16), "value": val, "unit": unit})
            if len(extracted) >= 5:
                break
        if len(extracted) >= 5:
            break

    if len(extracted) >= 3:
        return extracted[:5]

    topic_hint = _clean_text(title or "OmniMedia v3", 12)
    defaults = [
        {"label": "传统人工流程", "value": 24, "unit": "分", "tag": "Baseline"},
        {"label": "单点 AI 辅助", "value": 52, "unit": "分", "tag": "Legacy"},
        {"label": "规则脚本批处理", "value": 68, "unit": "分", "tag": "Scripted"},
        {"label": f"OmniMedia v3 ({topic_hint[:6]})", "value": 94, "unit": "分", "tag": "Recommended"},
    ]
    if extracted:
        merged = extracted + [d for d in defaults if d["label"] not in seen_labels]
        return merged[:4]
    return defaults


def _extract_timeline_steps(body: str, title: str) -> list[dict[str, str]]:
    """Auto-extract 3-4 workflow stages from variant body text."""
    lines = [
        ln.strip().lstrip("-•*0123456789.、)） ")
        for ln in (body or "").splitlines()
        if ln.strip() and not ln.strip().startswith("#") and "http" not in ln
    ]
    clean_lines = [ln for ln in lines if len(ln) >= 6]
    stage_badges = ["STEP 01 · 洞察捕获", "STEP 02 · 证据核验", "STEP 03 · 并发生产", "STEP 04 · 增长闭环"]

    if len(clean_lines) >= 3:
        steps: list[dict[str, str]] = []
        for idx, ln in enumerate(clean_lines[:4]):
            parts = re.split(r"[：:]", ln, maxsplit=1)
            if len(parts) == 2 and 2 <= len(parts[0].strip()) <= 18:
                step_title = _clean_text(parts[0], 20)
                step_desc = _clean_text(parts[1], 72)
            else:
                step_title = _clean_text(ln, 18)
                step_desc = _clean_text(ln, 72)
            steps.append(
                {
                    "stage": stage_badges[idx % len(stage_badges)],
                    "title": step_title,
                    "summary": step_desc,
                }
            )
        return steps

    return [
        {
            "stage": "STEP 01 · 高共振选题",
            "title": "跨源热点聚类与信号过滤",
            "summary": _clean_text(title or "自动聚合多源高热信号并计算共振分，锁定第一波流量红利。", 68),
        },
        {
            "stage": "STEP 02 · 冻结母本",
            "title": "构建可溯源证据包与核心论点",
            "summary": "多信源交叉核验关键事实，冻结主稿母本，杜绝编造与信息漂移。",
        },
        {
            "stage": "STEP 03 · DAG 并发出片",
            "title": "图文卡片 + 信息图 + 竖屏视频同步渲染",
            "summary": "同一母本并行派生多平台原生变体，2x 高清渲染兼顾效率与审美。",
        },
        {
            "stage": "STEP 04 · 审稿质检与复盘",
            "title": "合规风控 + 24h 数据回收迭代",
            "summary": "自动完成多维度质检与去重扰动，胜出钩子实时反哺内容策略。",
        },
    ]


def _normalize_comparison_items(items: list[dict[str, Any]] | None, body: str, title: str) -> list[dict[str, Any]]:
    if not items:
        return _extract_comparison_items(body, title)
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(items[:6], start=1):
        label = str(raw.get("label") or raw.get("name") or raw.get("title") or f"指标 {idx}").strip()
        try:
            value = float(raw.get("value", 0))
        except (TypeError, ValueError):
            value = float(idx * 20)
        unit = str(raw.get("unit") or "").strip()
        tag = str(raw.get("tag") or raw.get("category") or "").strip()
        normalized.append(
            {
                "label": _clean_text(label, 18),
                "value": max(0.0, value),
                "unit": unit[:8],
                "tag": tag[:16],
            }
        )
    return normalized or _extract_comparison_items(body, title)


def _normalize_timeline_items(items: list[dict[str, Any]] | None, body: str, title: str) -> list[dict[str, str]]:
    if not items:
        return _extract_timeline_steps(body, title)
    normalized: list[dict[str, str]] = []
    for idx, raw in enumerate(items[:5], start=1):
        stage = str(raw.get("stage") or raw.get("badge") or f"STEP {idx:02d}").strip()
        step_title = str(raw.get("title") or raw.get("label") or f"阶段 {idx}").strip()
        summary = str(raw.get("summary") or raw.get("detail") or raw.get("description") or "").strip()
        normalized.append(
            {
                "stage": _clean_text(stage, 22),
                "title": _clean_text(step_title, 26),
                "summary": _clean_text(summary or step_title, 84),
            }
        )
    return normalized or _extract_timeline_steps(body, title)


def _build_comparison_chart_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    items: list[dict[str, Any]],
    watermark_text: str,
) -> str:
    t = THEMES.get(theme_key, THEMES["editorial_warm"])
    safe_title = html.escape(_clean_text(title, 44))
    safe_sub = html.escape(_clean_text(subtitle or "多维关键指标横向对比 · 结构化数据简报", 64))
    safe_wm = html.escape(_clean_text(watermark_text or "OmniMedia Studio v3.0 · Data Visual", 40))

    max_val = max((it["value"] for it in items), default=100.0) or 100.0
    best_idx = max(range(len(items)), key=lambda i: items[i]["value"])
    best_item = items[best_idx]
    avg_val = sum(it["value"] for it in items) / max(1, len(items))
    min_val = min((it["value"] for it in items), default=0.0)
    lift_ratio = (best_item["value"] / min_val) if min_val > 0 else 1.0

    # Build clean SVG horizontal bar chart (viewBox 460 x chart_h)
    row_h = 56
    chart_top = 18
    chart_h = chart_top + len(items) * row_h + 20
    bar_x = 12
    bar_max_w = 340

    svg_rows: list[str] = []
    # Vertical reference gridlines
    for frac in (0.25, 0.5, 0.75, 1.0):
        gx = bar_x + int(bar_max_w * frac)
        svg_rows.append(
            f'<line x1="{gx}" y1="6" x2="{gx}" y2="{chart_h - 10}" '
            f'stroke="{t["border"]}" stroke-dasharray="3,4" stroke-width="1" />'
        )

    for idx, it in enumerate(items):
        y = chart_top + idx * row_h
        ratio = max(0.06, min(1.0, it["value"] / max_val))
        bw = max(18, int(bar_max_w * ratio))
        is_best = idx == best_idx
        fill = t["accent"] if is_best else t["muted"]
        fill_opacity = "1.0" if is_best else "0.42"
        val_str = f"{it['value']:g}{it['unit']}"
        lbl_safe = html.escape(it["label"])
        val_safe = html.escape(val_str)

        svg_rows.append(
            f'<text x="{bar_x}" y="{y + 13}" font-size="12" font-weight="700" '
            f'fill="{t["ink"]}">{lbl_safe}</text>'
        )
        if is_best:
            svg_rows.append(
                f'<rect x="{bar_x + bar_max_w + 14}" y="{y + 1}" width="78" height="18" rx="9" '
                f'fill="{t["accent_soft"]}" />'
                f'<text x="{bar_x + bar_max_w + 53}" y="{y + 13}" text-anchor="middle" '
                f'font-size="9.5" font-weight="700" fill="{t["accent"]}">TOP LEAD</text>'
            )
        # Track background
        svg_rows.append(
            f'<rect x="{bar_x}" y="{y + 21}" width="{bar_max_w}" height="20" rx="6" '
            f'fill="{t["accent_soft"]}" fill-opacity="0.55" />'
        )
        # Active bar
        svg_rows.append(
            f'<rect x="{bar_x}" y="{y + 21}" width="{bw}" height="20" rx="6" '
            f'fill="{fill}" fill-opacity="{fill_opacity}" />'
        )
        # Value label right of track
        svg_rows.append(
            f'<text x="{bar_x + bar_max_w + 14}" y="{y + 36}" font-size="14" font-weight="800" '
            f'fill="{t["accent"] if is_best else t["ink"]}">{val_safe}</text>'
        )

    svg_block = (
        f'<svg viewBox="0 0 460 {chart_h}" width="100%" height="{chart_h}" '
        f'xmlns="http://www.w3.org/2000/svg">{"".join(svg_rows)}</svg>'
    )

    best_val_fmt = f"{best_item['value']:g}{best_item['unit']}"
    avg_val_fmt = f"{avg_val:.1f}{best_item['unit']}"
    lift_fmt = f"{lift_ratio:.1f}x" if lift_ratio >= 1.1 else f"{len(items)} 项"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background-color: {t["bg"]};
    background-image: {t["grid"]};
    background-size: 20px 20px;
    color: {t["ink"]};
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: anywhere;
  }}
  .canvas {{
    width: 100%; height: 100%;
    padding: 28px 30px 24px;
    display: flex; flex-direction: column; justify-content: space-between; gap: 14px;
  }}
  .top-bar {{
    display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1.5px solid {t["border"]};
    padding-bottom: 10px;
  }}
  .badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: {t["accent_soft"]}; color: {t["accent"]};
    font-size: 10.5px; font-weight: 700; letter-spacing: 0.08em;
    padding: 4px 11px; border-radius: 999px;
  }}
  .tag {{
    font-size: 11px; font-weight: 700; color: {t["muted"]}; letter-spacing: 0.08em;
  }}
  .header {{ display: flex; flex-direction: column; gap: 6px; }}
  .title {{
    font-family: {t["font_display"]};
    font-size: 25px; line-height: 1.25; font-weight: 800; color: {t["ink"]};
  }}
  .subtitle {{
    font-size: 12.5px; line-height: 1.5; color: {t["muted"]}; font-weight: 500;
  }}
  .kpi-row {{
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px;
  }}
  .kpi-card {{
    background: {t["surface"]}; border: 1px solid {t["border"]};
    border-radius: 11px; padding: 10px 12px;
    box-shadow: 0 3px 10px rgba(0,0,0,0.03);
  }}
  .kpi-val {{
    font-size: 20px; font-weight: 800; color: {t["accent"]}; line-height: 1.2;
  }}
  .kpi-lbl {{
    font-size: 10.5px; color: {t["muted"]}; margin-top: 3px;
  }}
  .chart-card {{
    flex: 1;
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 14px;
    padding: 16px 16px 12px;
    display: flex; flex-direction: column; justify-content: space-between;
    box-shadow: 0 6px 20px rgba(0,0,0,0.04);
  }}
  .chart-head {{
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 6px;
  }}
  .chart-title {{ font-size: 12.5px; font-weight: 700; color: {t["ink"]}; }}
  .legend {{ display: flex; gap: 12px; align-items: center; font-size: 10.5px; color: {t["muted"]}; }}
  .dot {{
    display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px;
  }}
  .insight-bar {{
    border-top: 1px dashed {t["border"]};
    padding-top: 9px; margin-top: 6px;
    font-size: 11.5px; line-height: 1.45; color: {t["muted"]};
  }}
  .insight-bar strong {{ color: {t["ink"]}; }}
  .footer {{
    border-top: 1px solid {t["border"]};
    padding-top: 9px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 10.5px; color: {t["muted"]};
  }}
  .brand {{ font-weight: 800; color: {t["ink"]}; letter-spacing: 0.04em; }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="top-bar">
      <div class="badge">● DATA INFOGRAPHIC · COMPARISON</div>
      <div class="tag">3:4 HD · 2X DPR</div>
    </div>
    <div class="header">
      <h1 class="title">{safe_title}</h1>
      <p class="subtitle">{safe_sub}</p>
    </div>
    <div class="kpi-row">
      <div class="kpi-card">
        <div class="kpi-val">{html.escape(best_val_fmt)}</div>
        <div class="kpi-lbl">峰值领先 · {html.escape(best_item["label"][:10])}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">{html.escape(avg_val_fmt)}</div>
        <div class="kpi-lbl">样本均值参考</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">{html.escape(lift_fmt)}</div>
        <div class="kpi-lbl">峰谷对比倍差</div>
      </div>
    </div>
    <div class="chart-card">
      <div class="chart-head">
        <span class="chart-title">核心维度量化对比</span>
        <div class="legend">
          <span><i class="dot" style="background:{t["accent"]};"></i>领先项</span>
          <span><i class="dot" style="background:{t["muted"]};opacity:0.45;"></i>对照组</span>
        </div>
      </div>
      <div>{svg_block}</div>
      <div class="insight-bar">
        <strong>关键洞察：</strong>{html.escape(best_item["label"])} 表现最优（{html.escape(best_val_fmt)}），较基线方案形成显著优势。
      </div>
    </div>
    <div class="footer">
      <span class="brand">OMNIMEDIA STUDIO v3.0</span>
      <span>{safe_wm}</span>
    </div>
  </div>
</body>
</html>"""


def _build_timeline_flow_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    steps: list[dict[str, str]],
    watermark_text: str,
) -> str:
    t = THEMES.get(theme_key, THEMES["editorial_warm"])
    safe_title = html.escape(_clean_text(title, 42))
    safe_sub = html.escape(_clean_text(subtitle or "端到端实战拆解 · 从信号捕获到高质量出片", 62))
    safe_wm = html.escape(_clean_text(watermark_text or "OmniMedia Studio v3.0 · Workflow", 40))

    nodes_html: list[str] = []
    for idx, step in enumerate(steps[:4], start=1):
        is_last = idx == len(steps[:4])
        connector = (
            ""
            if is_last
            else (
                f'<svg class="conn-svg" viewBox="0 0 24 28" width="24" height="28">'
                f'<line x1="12" y1="0" x2="12" y2="21" stroke="{t["accent"]}" stroke-width="2" stroke-dasharray="3,3" />'
                f'<polygon points="7,19 17,19 12,27" fill="{t["accent"]}" />'
                f"</svg>"
            )
        )
        nodes_html.append(
            f'<div class="step-row">'
            f'  <div class="rail">'
            f'    <div class="node-num">{idx:02d}</div>'
            f"    {connector}"
            f"  </div>"
            f'  <div class="step-card">'
            f'    <div class="step-badge">{html.escape(step["stage"])}</div>'
            f'    <div class="step-title">{html.escape(step["title"])}</div>'
            f'    <div class="step-summary">{html.escape(step["summary"])}</div>'
            f"  </div>"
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
    background-image: {t["grid"]};
    background-size: 20px 20px;
    color: {t["ink"]};
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: anywhere;
  }}
  .canvas {{
    width: 100%; height: 100%;
    padding: 28px 30px 24px;
    display: flex; flex-direction: column; justify-content: space-between; gap: 12px;
  }}
  .top-bar {{
    display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1.5px solid {t["border"]};
    padding-bottom: 10px;
  }}
  .badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: {t["accent_soft"]}; color: {t["accent"]};
    font-size: 10.5px; font-weight: 700; letter-spacing: 0.08em;
    padding: 4px 11px; border-radius: 999px;
  }}
  .tag {{ font-size: 11px; font-weight: 700; color: {t["muted"]}; letter-spacing: 0.08em; }}
  .header {{ display: flex; flex-direction: column; gap: 5px; }}
  .title {{
    font-family: {t["font_display"]};
    font-size: 24px; line-height: 1.25; font-weight: 800; color: {t["ink"]};
  }}
  .subtitle {{ font-size: 12.5px; line-height: 1.45; color: {t["muted"]}; }}
  .timeline {{
    flex: 1;
    display: flex; flex-direction: column; justify-content: center; gap: 4px;
  }}
  .step-row {{
    display: flex; align-items: stretch; gap: 14px;
  }}
  .rail {{
    width: 38px;
    display: flex; flex-direction: column; align-items: center; flex-shrink: 0;
  }}
  .node-num {{
    width: 34px; height: 34px; border-radius: 50%;
    background: {t["accent"]}; color: #FFFFFF;
    font-family: {t["font_display"]};
    font-size: 13px; font-weight: 800;
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 4px 10px rgba(0,0,0,0.12);
    flex-shrink: 0;
  }}
  .conn-svg {{ margin: 2px 0; flex-shrink: 0; }}
  .step-card {{
    flex: 1;
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-left: 3.5px solid {t["accent"]};
    border-radius: 11px;
    padding: 10px 14px;
    margin-bottom: 6px;
    box-shadow: 0 3px 12px rgba(0,0,0,0.035);
  }}
  .step-badge {{
    display: inline-block;
    font-size: 9.5px; font-weight: 700; letter-spacing: 0.06em;
    color: {t["accent"]}; background: {t["accent_soft"]};
    padding: 2px 8px; border-radius: 999px; margin-bottom: 5px;
  }}
  .step-title {{
    font-size: 13.5px; font-weight: 800; color: {t["ink"]}; line-height: 1.35;
  }}
  .step-summary {{
    font-size: 11.5px; line-height: 1.5; color: {t["muted"]}; margin-top: 3px;
  }}
  .footer {{
    border-top: 1px solid {t["border"]};
    padding-top: 9px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 10.5px; color: {t["muted"]};
  }}
  .brand {{ font-weight: 800; color: {t["ink"]}; letter-spacing: 0.04em; }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="top-bar">
      <div class="badge">● WORKFLOW TIMELINE · {len(steps[:4])} STAGES</div>
      <div class="tag">EXECUTION MAP</div>
    </div>
    <div class="header">
      <h1 class="title">{safe_title}</h1>
      <p class="subtitle">{safe_sub}</p>
    </div>
    <div class="timeline">
      {"".join(nodes_html)}
    </div>
    <div class="footer">
      <span class="brand">OMNIMEDIA STUDIO v3.0</span>
      <span>{safe_wm}</span>
    </div>
  </div>
</body>
</html>"""


def _build_hero_overlay_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    quote: str,
    highlights: list[str],
    watermark_text: str,
) -> str:
    t = THEMES.get(theme_key, THEMES["editorial_warm"])
    safe_title = html.escape(_clean_text(title, 46))
    safe_sub = html.escape(_clean_text(subtitle or "深度洞察 · 核心主张一图读懂", 64))
    safe_quote = html.escape(_clean_text(quote or title, 120))
    safe_wm = html.escape(_clean_text(watermark_text or "OMNIMEDIA STUDIO · BRAND EDITION", 44))

    # Rich theme-tuned deep backdrop palettes for high-contrast frosted glass card
    hero_palettes: dict[str, tuple[str, str, str]] = {
        "editorial_warm": ("#2B1810", "#7C321A", "#E59866"),
        "tech_blueprint": ("#0B162C", "#1D4ED8", "#38BDF8"),
        "minimal_ink": ("#0D0D0F", "#2B2B32", "#A1A1AA"),
        "data_brief": ("#0A2217", "#15803D", "#4ADE80"),
    }
    bg_dark, bg_mid, orb_glow = hero_palettes.get(theme_key, hero_palettes["editorial_warm"])

    pills_html = "".join(
        f'<span class="pill">{html.escape(_clean_text(h, 24))}</span>' for h in highlights[:3] if h
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background: linear-gradient(145deg, {bg_dark} 0%, {bg_mid} 55%, {bg_dark} 100%);
    color: #FFFFFF;
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: anywhere;
  }}
  .stage {{
    position: relative;
    width: 100%; height: 100%;
    padding: 32px 30px 26px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .geo-bg {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    z-index: 0; pointer-events: none;
  }}
  .top-row, .glass-card, .watermark-bar {{
    position: relative; z-index: 2;
  }}
  .top-row {{
    display: flex; justify-content: space-between; align-items: center;
  }}
  .hero-badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: rgba(255,255,255,0.16);
    border: 1px solid rgba(255,255,255,0.28);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    padding: 5px 13px; border-radius: 999px;
    font-size: 10.5px; font-weight: 700; letter-spacing: 0.1em;
    color: #FFFFFF;
  }}
  .edition {{
    font-size: 11px; font-weight: 700; letter-spacing: 0.14em;
    color: rgba(255,255,255,0.78);
  }}
  .glass-card {{
    background: rgba(255, 255, 255, 0.13);
    border: 1.5px solid rgba(255, 255, 255, 0.28);
    border-radius: 22px;
    padding: 30px 26px;
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    box-shadow: 0 18px 42px rgba(0, 0, 0, 0.32);
    display: flex; flex-direction: column; gap: 18px;
  }}
  .accent-line {{
    width: 54px; height: 4px; border-radius: 999px;
    background: {orb_glow};
  }}
  .headline {{
    font-family: {t["font_display"]};
    font-size: 31px; line-height: 1.24; font-weight: 800;
    color: #FFFFFF; letter-spacing: -0.01em;
    text-shadow: 0 2px 10px rgba(0,0,0,0.22);
  }}
  .subline {{
    font-size: 13.5px; line-height: 1.55; color: rgba(255,255,255,0.85);
  }}
  .quote-box {{
    background: rgba(15, 23, 42, 0.34);
    border-left: 3.5px solid {orb_glow};
    border-radius: 10px;
    padding: 14px 16px;
    font-size: 13.5px; line-height: 1.6;
    color: rgba(255,255,255,0.95);
  }}
  .pills {{
    display: flex; flex-wrap: wrap; gap: 8px;
  }}
  .pill {{
    background: rgba(255,255,255,0.14);
    border: 1px solid rgba(255,255,255,0.24);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 11px; font-weight: 600; color: #FFFFFF;
  }}
  .watermark-bar {{
    display: flex; justify-content: space-between; align-items: center;
    padding-top: 12px;
    border-top: 1px solid rgba(255,255,255,0.2);
    font-size: 11px; color: rgba(255,255,255,0.82);
  }}
  .wm-brand {{
    font-weight: 800; letter-spacing: 0.08em; color: #FFFFFF;
  }}
</style>
</head>
<body>
  <div class="stage">
    <svg class="geo-bg" viewBox="0 0 540 720" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="g1" cx="20%" cy="18%" r="55%">
          <stop offset="0%" stop-color="{orb_glow}" stop-opacity="0.58" />
          <stop offset="100%" stop-color="{orb_glow}" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="g2" cx="85%" cy="82%" r="60%">
          <stop offset="0%" stop-color="{orb_glow}" stop-opacity="0.45" />
          <stop offset="100%" stop-color="{bg_dark}" stop-opacity="0" />
        </radialGradient>
      </defs>
      <circle cx="110" cy="120" r="240" fill="url(#g1)" />
      <circle cx="460" cy="600" r="270" fill="url(#g2)" />
      <circle cx="440" cy="140" r="95" fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="1.5" />
      <circle cx="440" cy="140" r="145" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="1" stroke-dasharray="6,6" />
      <polygon points="36,610 155,545 190,680" fill="rgba(255,255,255,0.06)" />
      <line x1="0" y1="520" x2="540" y2="390" stroke="rgba(255,255,255,0.09)" stroke-width="1" />
    </svg>

    <div class="top-row">
      <div class="hero-badge">✦ FEATURED BRIEF</div>
      <div class="edition">ISSUE · V3.0</div>
    </div>

    <div class="glass-card">
      <div class="accent-line"></div>
      <h1 class="headline">{safe_title}</h1>
      <p class="subline">{safe_sub}</p>
      <div class="quote-box">“{safe_quote}”</div>
      {"<div class='pills'>" + pills_html + "</div>" if pills_html else ""}
    </div>

    <div class="watermark-bar">
      <span class="wm-brand">{safe_wm}</span>
      <span>VERIFIED VISUAL ASSET</span>
    </div>
  </div>
</body>
</html>"""


def apply_anti_dup_perturbation(png_bytes: bytes, seed: str = "") -> bytes:
    """Apply imperceptible pixel-level micro-perturbation + 1px border micro-crop/resize.

    Guarantees a distinct SHA-256 digest per render while preserving exact original
    dimensions and visual fidelity (no visible degradation).
    """
    with Image.open(io.BytesIO(png_bytes)) as src:
        orig_w, orig_h = src.size
        orig_mode = src.mode
        work = src.convert("RGBA" if orig_mode == "RGBA" else "RGB")

    effective_seed = seed if seed else uuid.uuid4().hex
    digest = hashlib.sha256(effective_seed.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))

    # 1. Subtle 1px border micro-crop & high-quality Lanczos resize back to exact original size
    if orig_w > 16 and orig_h > 16:
        crop_left = rng.choice((0, 1))
        crop_top = rng.choice((0, 1))
        crop_right = 1 - crop_left
        crop_bottom = 1 - crop_top
        cropped = work.crop((crop_left, crop_top, orig_w - crop_right, orig_h - crop_bottom))
        work = cropped.resize((orig_w, orig_h), Image.Resampling.LANCZOS)

    # 2. Deterministic sparse pixel-grid micro-jitter (+/-1..2 RGB delta)
    pixels = work.load()
    stride_x = 19
    stride_y = 19
    offset_x = rng.randint(0, stride_x - 1)
    offset_y = rng.randint(0, stride_y - 1)
    has_alpha = work.mode == "RGBA"

    for y in range(offset_y, orig_h, stride_y):
        for x in range(offset_x, orig_w, stride_x):
            dr = rng.choice((-2, -1, 1, 2))
            dg = rng.choice((-2, -1, 1, 2))
            db = rng.choice((-2, -1, 1, 2))
            px = pixels[x, y]
            r = max(0, min(255, px[0] + dr))
            g = max(0, min(255, px[1] + dg))
            b = max(0, min(255, px[2] + db))
            if has_alpha:
                pixels[x, y] = (r, g, b, px[3])
            else:
                pixels[x, y] = (r, g, b)

    out_buf = io.BytesIO()
    work.save(out_buf, format="PNG", optimize=False)
    out_bytes = out_buf.getvalue()

    # Self-verify valid PNG with identical dimensions
    with Image.open(io.BytesIO(out_bytes)) as verified:
        if verified.size != (orig_w, orig_h):
            raise RuntimeError(f"Anti-dup output dimension mismatch: {verified.size} != {(orig_w, orig_h)}")

    return out_bytes


async def render_infographic_card(
    *,
    workspace_id: str,
    variant_id: str,
    layout: str = "comparison_chart",
    title: str,
    body: str = "",
    subtitle: str = "",
    items: list[dict[str, Any]] | None = None,
    theme: str = "editorial_warm",
    watermark_text: str = "",
    anti_dup: bool = True,
    seed: str = "",
    width: int = 1080,
    height: int = 1440,
) -> dict[str, Any]:
    """Render a magazine-grade 1080x1440 infographic PNG with optional anti-dup perturbation."""
    if layout not in VALID_LAYOUTS:
        raise ValueError(f"Unsupported infographic layout '{layout}'. Valid layouts: {sorted(VALID_LAYOUTS)}")

    theme_key = theme if theme in THEMES else "editorial_warm"

    if layout == "comparison_chart":
        chart_items = _normalize_comparison_items(items, body, title)
        html_doc = _build_comparison_chart_html(
            theme_key=theme_key,
            title=title,
            subtitle=subtitle,
            items=chart_items,
            watermark_text=watermark_text,
        )
    elif layout == "timeline_flow":
        steps = _normalize_timeline_items(items, body, title)
        html_doc = _build_timeline_flow_html(
            theme_key=theme_key,
            title=title,
            subtitle=subtitle,
            steps=steps,
            watermark_text=watermark_text,
        )
    else:  # hero_overlay
        lines = [
            ln.strip().lstrip("-•*0123456789.、 ")
            for ln in (body or "").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        quote = ""
        highlights: list[str] = []
        if items:
            first_q = items[0].get("quote") or items[0].get("summary") or items[0].get("label") or ""
            quote = str(first_q).strip()
            highlights = [
                str(it.get("label") or it.get("title") or it.get("tag") or "").strip()
                for it in items[:3]
                if it.get("label") or it.get("title") or it.get("tag")
            ]
        if not quote:
            quote = lines[0] if lines else f"{title} — 真实数据驱动，拒绝泛泛而谈。"
        if not highlights:
            highlights = [
                f"主题 · {theme_key.replace('_', ' ').upper()}",
                "2x HD 渲染",
                "多源事实核验",
            ]
        html_doc = _build_hero_overlay_html(
            theme_key=theme_key,
            title=title,
            subtitle=subtitle,
            quote=quote,
            highlights=highlights,
            watermark_text=watermark_text,
        )

    png_bytes = await render_pool.screenshot_html(html_doc, width=width, height=height, dpr=2)
    if anti_dup:
        effective_seed = seed or f"{variant_id}:{layout}:{uuid.uuid4().hex}"
        png_bytes = apply_anti_dup_perturbation(png_bytes, seed=effective_seed)

    storage = get_storage()
    fname = f"infographic_{layout}_{uuid.uuid4().hex[:6]}.png"
    key = f"{workspace_id}/variants/{variant_id}/infographics/{theme_key}_{fname}"
    stored = storage.put_bytes(key, png_bytes, content_type="image/png")

    return {
        "storage_key": stored.storage_key,
        "local_path": stored.local_path,
        "signed_url": stored.signed_url,
        "sha256": stored.sha256,
        "kind": "infographic",
        "layout": layout,
        "width": width,
        "height": height,
        "theme": theme_key,
        "filename": fname,
        "anti_dup": anti_dup,
        "size_bytes": stored.size_bytes,
    }
