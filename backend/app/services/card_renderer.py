"""HTML/CSS + Playwright 2x DPR Magazine Card & Visual Scene Renderer (4 themes)."""
from __future__ import annotations

import asyncio
import html
import uuid
from dataclasses import dataclass
from typing import Any

from playwright.async_api import Browser, async_playwright

from ..core.storage import get_storage


THEMES: dict[str, dict[str, str]] = {
    "editorial_warm": {
        "name": "暖白杂志风 (Editorial Warm)",
        "bg": "#FAF6F0",
        "surface": "#FFFFFF",
        "ink": "#1F1A17",
        "muted": "#6E6259",
        "accent": "#C85A32",
        "accent_soft": "#F6E5DC",
        "border": "#E8DFD3",
        "grid": "none",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', sans-serif",
    },
    "tech_blueprint": {
        "name": "科技蓝图风 (Tech Blueprint)",
        "bg": "#F2F6FC",
        "surface": "#FFFFFF",
        "ink": "#0F1E36",
        "muted": "#4B6280",
        "accent": "#1D4ED8",
        "accent_soft": "#DBEAFE",
        "border": "#C7D8F2",
        "grid": "radial-gradient(#C7D8F2 1.2px, transparent 1.2px)",
        "font_display": "'Noto Sans CJK SC', 'Inter', sans-serif",
        "font_body": "'Noto Sans CJK SC', 'Inter', sans-serif",
    },
    "minimal_ink": {
        "name": "极简黑白风 (Minimal Ink)",
        "bg": "#FFFFFF",
        "surface": "#F7F7F5",
        "ink": "#111111",
        "muted": "#5C5C5C",
        "accent": "#111111",
        "accent_soft": "#ECECE8",
        "border": "#D8D8D2",
        "grid": "none",
        "font_display": "'Noto Serif CJK SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', sans-serif",
    },
    "data_brief": {
        "name": "数据简报风 (Data Brief)",
        "bg": "#F5F8F4",
        "surface": "#FFFFFF",
        "ink": "#132A1E",
        "muted": "#4C6356",
        "accent": "#15803D",
        "accent_soft": "#DCFCE7",
        "border": "#CFE2D5",
        "grid": "linear-gradient(to right, rgba(21,128,61,0.05) 1px, transparent 1px), linear-gradient(to bottom, rgba(21,128,61,0.05) 1px, transparent 1px)",
        "font_display": "'Noto Sans CJK SC', sans-serif",
        "font_body": "'Noto Sans CJK SC', sans-serif",
    },
    "coral_sunset": {
        "name": "晨曦珊瑚 (Coral Sunset)",
        "bg": "#FFF7F2",
        "surface": "#FFFFFF",
        "ink": "#1F1714",
        "muted": "#6B564C",
        "accent": "#F4512C",
        "accent_soft": "#FFE8DF",
        "border": "#F2DDD0",
        "grid": "none",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', sans-serif",
    },
    "azure_prism": {
        "name": "蔚蓝棱镜 (Azure Prism)",
        "bg": "#F2F8FF",
        "surface": "#FFFFFF",
        "ink": "#0F1B33",
        "muted": "#4B6080",
        "accent": "#2563EB",
        "accent_soft": "#DBEAFE",
        "border": "#D1E2FA",
        "grid": "none",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', sans-serif",
    },
    "emerald_botanical": {
        "name": "翡翠植萃 (Emerald Botanical)",
        "bg": "#F2FBF7",
        "surface": "#FFFFFF",
        "ink": "#0F291E",
        "muted": "#46685A",
        "accent": "#059669",
        "accent_soft": "#D1FAE5",
        "border": "#C5E9D9",
        "grid": "none",
        "font_display": "'Noto Serif CJK SC', 'Songti SC', Georgia, serif",
        "font_body": "'Noto Sans CJK SC', 'PingFang SC', sans-serif",
    },
}


@dataclass
class RenderedVisual:
    storage_key: str
    local_path: str
    signed_url: str
    sha256: str
    kind: str
    width: int
    height: int
    theme: str
    filename: str


class PlaywrightRenderPool:
    """Reuses a single headless Chromium browser across concurrent card renders (loop-safe)."""

    def __init__(self) -> None:
        self._pw = None
        self._browser: Browser | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock: asyncio.Lock | None = None
        self._render_sem: asyncio.Semaphore | None = None

    def _ensure_loop_primitives(self) -> tuple[asyncio.Lock, asyncio.Semaphore]:
        cur = asyncio.get_running_loop()
        if self._loop is not cur:
            self._loop = cur
            self._pw = None
            self._browser = None
            self._lock = asyncio.Lock()
            self._render_sem = asyncio.Semaphore(4)
        assert self._lock is not None and self._render_sem is not None
        return self._lock, self._render_sem

    async def get_browser(self) -> Browser:
        lock, _ = self._ensure_loop_primitives()
        async with lock:
            if self._browser is None or not self._browser.is_connected():
                self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--font-render-hinting=none"],
                )
            return self._browser

    async def screenshot_html(
        self,
        html_doc: str,
        *,
        width: int,
        height: int,
        dpr: int = 2,
    ) -> bytes:
        _, sem = self._ensure_loop_primitives()
        async with sem:
            browser = await self.get_browser()
            vp_w = max(320, width // dpr)
            vp_h = max(320, height // dpr)
            context = await browser.new_context(
                viewport={"width": vp_w, "height": vp_h},
                device_scale_factor=dpr,
            )
            page = await context.new_page()
            try:
                await page.set_content(html_doc, wait_until="load")
                return await page.screenshot(type="png", full_page=False)
            finally:
                await context.close()

    async def close(self) -> None:
        if self._browser and self._loop is asyncio.get_running_loop():
            try:
                await self._browser.close()
            except Exception:
                pass
        if self._pw and self._loop is asyncio.get_running_loop():
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._browser = None
        self._pw = None


render_pool = PlaywrightRenderPool()


def _build_card_html(
    *,
    theme_key: str,
    title: str,
    subtitle: str,
    bullets: list[str],
    quote: str,
    badge: str,
    page_num: int,
    total_pages: int,
    source_watermark: str,
    kpi_metrics: list[tuple[str, str]] | None = None,
    aspect: str = "3:4",  # 3:4 | 16:9 | 9:16
) -> str:
    t = THEMES.get(theme_key, THEMES["editorial_warm"])
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    safe_quote = html.escape(quote)
    safe_badge = html.escape(badge)
    safe_wm = html.escape(source_watermark)

    bullet_html = ""
    for idx, item in enumerate(bullets[:4], start=1):
        bullet_html += (
            f'<div class="bullet-item">'
            f'<div class="bullet-num">0{idx}</div>'
            f'<div class="bullet-text">{html.escape(item)}</div>'
            f"</div>"
        )

    kpi_html = ""
    if kpi_metrics:
        cards = "".join(
            f'<div class="kpi-box"><div class="kpi-val">{html.escape(v)}</div>'
            f'<div class="kpi-lbl">{html.escape(k)}</div></div>'
            for k, v in kpi_metrics[:3]
        )
        kpi_html = f'<div class="kpi-row">{cards}</div>'

    is_wide = aspect == "16:9"
    is_tall = aspect == "9:16"
    pad = "32px 38px" if is_wide else ("48px 34px" if is_tall else "34px 32px")
    title_size = "30px" if is_wide else ("32px" if is_tall else "28px")
    grid_size = "24px 24px" if theme_key == "data_brief" else "18px 18px"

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
    background-size: {grid_size};
    color: {t["ink"]};
    font-family: {t["font_body"]};
    -webkit-font-smoothing: antialiased;
    word-break: normal;
    overflow-wrap: anywhere;
  }}
  .canvas {{
    width: 100%; height: 100%;
    padding: {pad};
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .top-bar {{
    display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1.5px solid {t["border"]};
    padding-bottom: 12px;
    margin-bottom: 16px;
  }}
  .badge {{
    display: inline-flex; align-items: center; gap: 6px;
    background: {t["accent_soft"]}; color: {t["accent"]};
    font-size: 11px; font-weight: 700; letter-spacing: 0.08em;
    padding: 5px 11px; border-radius: 999px; text-transform: uppercase;
  }}
  .page-tag {{
    font-size: 12px; font-weight: 700; color: {t["muted"]};
    letter-spacing: 0.12em;
  }}
  .hero {{
    flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 16px;
  }}
  .title {{
    font-family: {t["font_display"]};
    font-size: {title_size}; line-height: 1.28; font-weight: 800;
    color: {t["ink"]}; letter-spacing: -0.01em;
  }}
  .subtitle {{
    font-size: 14px; line-height: 1.55; color: {t["muted"]}; font-weight: 500;
  }}
  .quote-card {{
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-left: 4px solid {t["accent"]};
    border-radius: 10px;
    padding: 14px 16px;
    font-size: 13.5px; line-height: 1.6; color: {t["ink"]};
    box-shadow: 0 4px 14px rgba(0,0,0,0.035);
  }}
  .bullets {{
    display: flex; flex-direction: column; gap: 10px;
  }}
  .bullet-item {{
    display: flex; align-items: flex-start; gap: 12px;
    background: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 11px 14px;
  }}
  .bullet-num {{
    font-family: {t["font_display"]};
    font-size: 14px; font-weight: 800; color: {t["accent"]};
    min-width: 24px; padding-top: 1px;
  }}
  .bullet-text {{
    font-size: 13px; line-height: 1.55; color: {t["ink"]};
  }}
  .kpi-row {{
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px;
  }}
  .kpi-box {{
    background: {t["surface"]}; border: 1px solid {t["border"]};
    border-radius: 10px; padding: 10px 12px; text-align: left;
  }}
  .kpi-val {{
    font-size: 18px; font-weight: 800; color: {t["accent"]};
  }}
  .kpi-lbl {{
    font-size: 11px; color: {t["muted"]}; margin-top: 2px;
  }}
  .footer {{
    border-top: 1px solid {t["border"]};
    padding-top: 10px; margin-top: 14px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 11px; color: {t["muted"]};
  }}
  .brand {{ font-weight: 700; color: {t["ink"]}; }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="top-bar">
      <div class="badge">● {safe_badge}</div>
      <div class="page-tag">{page_num:02d} / {total_pages:02d}</div>
    </div>
    <div class="hero">
      <h1 class="title">{safe_title}</h1>
      {"<p class='subtitle'>" + safe_sub + "</p>" if safe_sub else ""}
      {kpi_html}
      {"<div class='quote-card'>" + safe_quote + "</div>" if safe_quote else ""}
      {"<div class='bullets'>" + bullet_html + "</div>" if bullet_html else ""}
    </div>
    <div class="footer">
      <span class="brand">OMNIMEDIA STUDIO · EDITORIAL</span>
      <span>{safe_wm}</span>
    </div>
  </div>
</body>
</html>"""


def _split_paragraphs(body: str) -> list[str]:
    raw_lines = [ln.strip().lstrip("-•*0123456789.、 ") for ln in body.splitlines() if ln.strip()]
    clean = [ln for ln in raw_lines if len(ln) >= 8 and not ln.startswith("#")]
    if not clean:
        clean = [body[:160] or "核心前沿洞察与实测数据拆解"]
    return clean


async def render_magazine_card_set(
    *,
    workspace_id: str,
    variant_id: str,
    title: str,
    body: str,
    theme: str = "editorial_warm",
    badge: str = "AI 深度简报",
    source_watermark: str = "Verified Evidence Pack",
    include_covers: bool = True,
    card_count: int = 3,
) -> list[dict[str, Any]]:
    """Render 3:4 carousel cards (1080x1440) + optional 16:9 (1280x720) & 9:16 (1080x1920) covers."""
    theme_key = theme if theme in THEMES else "editorial_warm"
    storage = get_storage()
    lines = _split_paragraphs(body)
    total_pages = max(2, min(4, card_count))

    slides_spec: list[dict[str, Any]] = [
        {
            "title": title,
            "subtitle": lines[0][:120] if lines else "",
            "quote": lines[1][:160] if len(lines) > 1 else "多源交叉验证 · 一线实战拆解 · 拒绝水文",
            "bullets": lines[2:4] if len(lines) > 2 else ["结构化要点提炼，直击行业核心变量"],
            "kpi": [("多源核验", "100%"), ("主题引擎", theme_key.split("_")[0].upper()), ("信息密度", "HIGH")],
            "page": 1,
        }
    ]
    chunk_size = max(1, (len(lines) + total_pages - 2) // max(1, total_pages - 1))
    for p in range(2, total_pages + 1):
        start = (p - 2) * chunk_size
        seg = lines[start : start + 3] or [lines[-1]]
        slides_spec.append(
            {
                "title": f"核心拆解 0{p - 1} · {seg[0][:24]}",
                "subtitle": "",
                "quote": seg[0][:170],
                "bullets": seg[1:4] if len(seg) > 1 else [f"落地建议：{title[:36]}"],
                "kpi": None,
                "page": p,
            }
        )

    render_tasks = []
    for idx, spec in enumerate(slides_spec, start=1):
        html_doc = _build_card_html(
            theme_key=theme_key,
            title=spec["title"],
            subtitle=spec["subtitle"],
            bullets=spec["bullets"],
            quote=spec["quote"],
            badge=badge,
            page_num=spec["page"],
            total_pages=total_pages,
            source_watermark=source_watermark,
            kpi_metrics=spec["kpi"],
            aspect="3:4",
        )
        render_tasks.append((f"card_{idx:02d}.png", "image", 1080, 1440, html_doc))

    if include_covers:
        cover_16_9 = _build_card_html(
            theme_key=theme_key,
            title=title,
            subtitle=lines[0][:100] if lines else "",
            bullets=[],
            quote=lines[1][:130] if len(lines) > 1 else "OmniMedia Studio 深度专题封面",
            badge=badge,
            page_num=1,
            total_pages=1,
            source_watermark=source_watermark,
            kpi_metrics=[("画幅", "16:9 HD"), ("主题", theme_key), ("核验", "PASS")],
            aspect="16:9",
        )
        render_tasks.append(("cover_16x9.png", "cover_16x9", 1280, 720, cover_16_9))

    async def _render_one(fname: str, kind: str, w: int, h: int, doc: str) -> dict[str, Any]:
        png_bytes = await render_pool.screenshot_html(doc, width=w, height=h, dpr=2)
        key = f"{workspace_id}/variants/{variant_id}/{theme_key}_{uuid.uuid4().hex[:6]}_{fname}"
        stored = storage.put_bytes(key, png_bytes, content_type="image/png")
        return {
            "storage_key": stored.storage_key,
            "local_path": stored.local_path,
            "signed_url": stored.signed_url,
            "sha256": stored.sha256,
            "kind": kind,
            "width": w,
            "height": h,
            "theme": theme_key,
            "filename": fname,
            "size_bytes": stored.size_bytes,
        }

    results = await asyncio.gather(*(_render_one(*task) for task in render_tasks))
    return list(results)


async def render_vertical_video_scenes(
    *,
    workspace_id: str,
    variant_id: str,
    scenes: list[dict[str, str]],
    theme: str = "editorial_warm",
    badge: str = "SHORT VIDEO",
    source_watermark: str = "OmniMedia Studio v2.0",
) -> list[dict[str, Any]]:
    """Render 3~5 vertical 1080x1920 high-DPI scene slides for Ken Burns FFmpeg video engine."""
    theme_key = theme if theme in THEMES else "editorial_warm"
    storage = get_storage()
    total = len(scenes)

    async def _render_scene(idx: int, sc: dict[str, str]) -> dict[str, Any]:
        doc = _build_card_html(
            theme_key=theme_key,
            title=sc.get("headline", f"分镜 0{idx}"),
            subtitle=sc.get("subline", ""),
            bullets=sc.get("points", []),
            quote=sc.get("narration", ""),
            badge=f"{badge} · SCENE {idx}",
            page_num=idx,
            total_pages=total,
            source_watermark=source_watermark,
            kpi_metrics=None,
            aspect="9:16",
        )
        png_bytes = await render_pool.screenshot_html(doc, width=1080, height=1920, dpr=2)
        fname = f"scene_{idx:02d}.png"
        key = f"{workspace_id}/variants/{variant_id}/scenes/{theme_key}_{uuid.uuid4().hex[:6]}_{fname}"
        stored = storage.put_bytes(key, png_bytes, content_type="image/png")
        return {
            "storage_key": stored.storage_key,
            "local_path": stored.local_path,
            "signed_url": stored.signed_url,
            "sha256": stored.sha256,
            "kind": "video_scene",
            "width": 1080,
            "height": 1920,
            "theme": theme_key,
            "filename": fname,
        }

    return list(await asyncio.gather(*(_render_scene(i, sc) for i, sc in enumerate(scenes, start=1))))
