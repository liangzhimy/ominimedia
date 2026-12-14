"""OmniMedia Studio v4.0 — 6-Axis Viral Potential Scorer & Viral Hook Lab Service.

Provides quantitative 6-dimension viral scoring grounded in real compliance scanning,
platform-native heuristics, and 5-style viral hook generation with live LLM + crisp
deterministic offline fallback.
"""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ContentVariant, ViralAnalysisRecord, utcnow
from .collab_audit import log_audit_event
from .compliance_guard import scan_text_compliance
from .llm_gateway import llm_gateway

DIMENSION_WEIGHTS: dict[str, float] = {
    "hook_curiosity": 0.22,
    "data_density": 0.18,
    "readability": 0.15,
    "platform_fit": 0.17,
    "compliance_safety": 0.15,
    "emotional_resonance": 0.13,
}

HOOK_STYLES: list[tuple[str, str]] = [
    ("data", "数据实测"),
    ("contrarian", "反常识破局"),
    ("suspense", "悬念反差"),
    ("story", "亲历复盘"),
    ("checklist", "直接抄作业清单"),
]

_ZH_POWER_HOOKS = (
    "为什么",
    "实测",
    "别再",
    "对比",
    "清单",
    "真相",
    "复盘",
    "拆解",
    "揭秘",
    "避坑",
    "反直觉",
    "竟然",
    "核心",
    "暴涨",
    "翻倍",
    "提效",
    "指南",
    "公式",
    "底层逻辑",
    "亲测",
    "踩坑",
    "干货",
    "一文看懂",
    "直接抄",
    "居然",
    "别用",
)

_EN_POWER_HOOKS = (
    "why",
    "how",
    "stop",
    "tested",
    "benchmark",
    "breakdown",
    "playbook",
    "checklist",
    "mistake",
    "truth",
    "lessons",
    "framework",
    "guide",
    "actually",
    "don't",
    "never",
    "exact",
    "vs",
    "what changed",
    "deep dive",
)

_CONTRAST_PATTERNS = (
    re.compile(r"不是.{1,16}而是", re.S),
    re.compile(r"别再?.{1,16}[！!，,：:]", re.S),
    re.compile(r"从.{1,12}到.{1,12}"),
    re.compile(r"\bvs\.?\b|\binstead of\b|\bbefore\b.{1,20}\bafter\b", re.I),
    re.compile(r"对比|反差|逆袭|淘汰|改写"),
)

_READER_PRONOUNS_ZH = ("你", "你们", "大家", "我们", "团队", "创作者", "博主", "运营", "新手", "老板", "开发者", "个人")
_READER_PRONOUNS_EN = ("you", "your", "we", "our", "teams", "founders", "creators", "builders", "operators")

_BENEFIT_TERMS_ZH = (
    "省时",
    "省钱",
    "避坑",
    "少走弯路",
    "翻倍",
    "直接用",
    "抄作业",
    "效率",
    "痛点",
    "告别",
    "解决",
    "提升",
    "搞定",
    "落地",
    "复用",
    "提速",
    "降本",
    "增长",
    "变现",
    "拿走",
)
_BENEFIT_TERMS_EN = (
    "save",
    "cut",
    "boost",
    "avoid",
    "actionable",
    "workflow",
    "playbook",
    "faster",
    "ship",
    "convert",
    "scale",
    "revenue",
    "latency",
    "free up",
)

_CTA_TERMS_ZH = (
    "收藏",
    "点赞",
    "关注",
    "评论区",
    "留言",
    "转发",
    "清单",
    "模板",
    "保存",
    "马住",
    "先码",
    "欢迎交流",
    "直接拿走",
    "主页",
)
_CTA_TERMS_EN = (
    "save",
    "bookmark",
    "comment",
    "share",
    "follow",
    "reply",
    "try this",
    "template",
    "checklist",
    "link",
    "drop a",
)

_BENCHMARK_TERMS = (
    "实测",
    "基准",
    "数据",
    "对比",
    "样本",
    "均值",
    "提升",
    "下降",
    "耗时",
    "成本",
    "转化率",
    "互动率",
    "留存",
    "roi",
    "benchmark",
    "latency",
    "accuracy",
    "retention",
    "conversion",
    "metric",
    "stars",
    "throughput",
    "median",
)

_CITATION_PATTERNS = (
    re.compile(r"https?://\S+", re.I),
    re.compile(r"信息源|来源|信源|核验|引用|报告|论文|白皮书|调研|数据来源"),
    re.compile(r"\b(arxiv|github|hacker news|source|verified|according to|benchmark report|36氪)\b", re.I),
)


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return round(max(lo, min(hi, value)), 1)


def compute_viral_grade(score: float) -> str:
    if score >= 90.0:
        return "S"
    if score >= 84.0:
        return "A+"
    if score >= 78.0:
        return "A"
    if score >= 70.0:
        return "B+"
    if score >= 60.0:
        return "B"
    return "C"


def _extract_hashtags(body: str, hashtags: list[str] | None) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for tag in hashtags or []:
        clean = str(tag or "").strip()
        if not clean:
            continue
        if not clean.startswith("#"):
            clean = f"#{clean}"
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            merged.append(clean)
    for m in re.findall(r"#([^\s#，。！？；：,.;:]{1,28})", body or ""):
        clean = f"#{m.strip()}"
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            merged.append(clean)
    return merged


def _score_hook_curiosity(title: str, body: str) -> float:
    t = (title or "").strip()
    opening = (body or "").strip()[:140]
    combined = f"{t}\n{opening}"
    combined_lower = combined.lower()

    if not t and not opening:
        return 10.0

    score = 28.0

    # 1. Power hook keywords (Chinese + English)
    zh_hits = sum(1 for kw in _ZH_POWER_HOOKS if kw in combined)
    en_hits = sum(1 for kw in _EN_POWER_HOOKS if re.search(rf"\b{re.escape(kw)}\b", combined_lower))
    hook_hits = zh_hits + en_hits
    score += min(28.0, hook_hits * 9.5)

    # 2. Numeric specificity in title / opening hook
    title_nums = re.findall(r"\d+(?:\.\d+)?\s*(?:%|倍|x|X|小时|天|步|个|万|k|K|min|h)?", t)
    open_nums = re.findall(r"\d+(?:\.\d+)?", opening)
    if title_nums:
        score += min(16.0, 10.0 + (len(title_nums) - 1) * 4.0)
    elif open_nums:
        score += 7.0

    # 3. Curiosity punctuation (? / ! / : / —)
    punct_bonus = 0.0
    if any(ch in t for ch in ("?", "？")):
        punct_bonus += 9.0
    if any(ch in t for ch in ("!", "！")):
        punct_bonus += 6.0
    if any(ch in t for ch in (":", "：", "—", "|", "｜")):
        punct_bonus += 5.0
    score += min(15.0, punct_bonus)

    # 4. Opening contrast / tension pattern
    contrast_hits = sum(1 for pat in _CONTRAST_PATTERNS if pat.search(combined))
    score += min(14.0, contrast_hits * 7.5)

    # 5. Title length hygiene
    t_len = len(t)
    if t_len < 6:
        score -= 14.0
    elif 10 <= t_len <= 42:
        score += 6.0
    elif t_len > 75:
        score -= 8.0

    return _clamp(score, 10.0, 100.0)


def _score_data_density(title: str, body: str) -> float:
    text = f"{title or ''}\n{body or ''}"
    text_lower = text.lower()

    score = 20.0

    # Concrete numbers with units (percentages, multipliers, timeframes, currency/scale)
    pct_mult = re.findall(r"\d+(?:\.\d+)?\s*(?:%|百分点|倍|[xX]\b)", text)
    timeframes = re.findall(
        r"\d+(?:\.\d+)?\s*(?:小时|分钟|秒|天|周|个月|月|年|ms|sec|min|mins|hr|hrs|h\b|days?|weeks?|months?)",
        text,
        re.I,
    )
    quant_units = re.findall(
        r"(?:\$|USD|¥|￥)\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:万|千|亿|[kKmM]\b|次|条|个|步|份|人|篇|张|分|元|stars?)",
        text,
        re.I,
    )
    all_nums = re.findall(r"\b\d+(?:\.\d+)?\b", text)

    score += min(24.0, len(pct_mult) * 10.0)
    score += min(18.0, len(timeframes) * 8.0)
    score += min(16.0, len(quant_units) * 6.0)
    if not pct_mult and not timeframes and not quant_units:
        score += min(14.0, len(all_nums) * 4.5)
    elif len(all_nums) >= 4:
        score += 6.0

    # Benchmark / quantitative vocabulary
    bench_hits = sum(1 for term in _BENCHMARK_TERMS if term in text_lower)
    score += min(16.0, bench_hits * 4.5)

    # Source citations / verifiable grounding
    cite_hits = sum(1 for pat in _CITATION_PATTERNS if pat.search(text))
    score += min(16.0, cite_hits * 8.0)

    return _clamp(score, 10.0, 100.0)


def _score_readability(body: str) -> float:
    text = (body or "").strip()
    if not text:
        return 15.0

    char_len = len(text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    score = 38.0

    # 1. Paragraph rhythm
    para_count = len(paragraphs)
    if para_count >= 4:
        score += 22.0
    elif para_count == 3:
        score += 18.0
    elif para_count == 2:
        score += 11.0
    elif len(lines) >= 4:
        score += 14.0
    else:
        score -= 8.0

    # 2. Bullet / numbered structure
    structured_lines = sum(
        1
        for ln in lines
        if re.match(r"^(?:\d+\s*[.、)/]|[-•*✅🔥💡📌⚡①②③④⑤]|STEP\s*\d+|第[一二三四五六七八九十\d]+[步点条])", ln, re.I)
    )
    if structured_lines >= 3:
        score += 22.0
    elif structured_lines >= 1:
        score += 12.0

    # 3. Sentence length balance
    sentences = [s.strip() for s in re.split(r"[。！？!?.\n]+", text) if len(s.strip()) >= 3]
    if sentences:
        avg_sent = sum(len(s) for s in sentences) / len(sentences)
        if 14 <= avg_sent <= 52:
            score += 14.0
        elif 8 <= avg_sent <= 75:
            score += 7.0
        else:
            score -= 8.0

    # 4. Wall-of-text penalty
    longest_block = max((len(p) for p in paragraphs), default=char_len)
    if longest_block > 260 and para_count <= 1:
        score -= 22.0
    elif longest_block > 180 and structured_lines == 0:
        score -= 10.0

    # 5. Substance check
    if char_len < 45:
        score -= 18.0
    elif char_len >= 120:
        score += 5.0

    return _clamp(score, 10.0, 100.0)


def _score_platform_fit(title: str, body: str, platform: str, hashtags: list[str]) -> float:
    plat = (platform or "xiaohongshu").strip().lower()
    t = (title or "").strip()
    b = (body or "").strip()
    t_len = len(t)
    b_len = len(b)
    tag_count = len(hashtags)
    lines = [ln.strip() for ln in b.splitlines() if ln.strip()]

    score = 42.0

    if plat in {"xiaohongshu", "instagram"}:
        # XHS sweet spot: title <= 24 chars, 3-6 tags, scannable body 100-950 chars
        if 8 <= t_len <= 24:
            score += 24.0
        elif 25 <= t_len <= 30:
            score += 14.0
        elif t_len > 36:
            score -= 12.0
        else:
            score += 4.0

        if 3 <= tag_count <= 6:
            score += 20.0
        elif 1 <= tag_count <= 8:
            score += 10.0
        else:
            score -= 8.0

        if 100 <= b_len <= 950:
            score += 14.0
        elif b_len >= 60:
            score += 6.0
        else:
            score -= 10.0

    elif plat in {"douyin", "tiktok", "kuaishou", "youtube", "bilibili", "wechat_channels"}:
        # Short video / oral pacing: crisp hook, short sentences, clear beats
        first_line = lines[0] if lines else t
        if 8 <= len(first_line) <= 45:
            score += 20.0
        else:
            score += 6.0

        sentences = [s.strip() for s in re.split(r"[。！？!?.\n]+", b) if s.strip()]
        avg_s = (sum(len(s) for s in sentences) / len(sentences)) if sentences else b_len
        if avg_s <= 42:
            score += 18.0
        elif avg_s <= 65:
            score += 9.0
        else:
            score -= 10.0

        if 2 <= tag_count <= 6:
            score += 12.0
        elif tag_count >= 1:
            score += 6.0

        if 80 <= b_len <= 700:
            score += 10.0
        elif b_len < 40:
            score -= 10.0

    elif plat in {"wechat_mp", "zhihu", "toutiao", "medium", "wordpress"}:
        # Deep longform: rich substance, >= 3 paragraphs, title 10-42 chars
        if 10 <= t_len <= 42:
            score += 18.0
        else:
            score += 6.0

        paragraphs = [p for p in re.split(r"\n\s*\n", b) if p.strip()]
        if len(paragraphs) >= 3:
            score += 20.0
        elif len(lines) >= 3:
            score += 12.0
        else:
            score -= 8.0

        if b_len >= 220:
            score += 20.0
        elif b_len >= 120:
            score += 10.0
        else:
            score -= 10.0

    elif plat in {"x_twitter", "threads", "linkedin"}:
        # Thread / scannable beats
        thread_beats = len(re.findall(r"(?:^|\n)\s*\d+\s*[/.)]", b))
        if thread_beats >= 3:
            score += 26.0
        elif thread_beats >= 2 or len(lines) >= 3:
            score += 16.0
        else:
            score += 4.0

        if 12 <= t_len <= 85:
            score += 16.0
        else:
            score += 6.0

        if 1 <= tag_count <= 5:
            score += 16.0
        elif tag_count > 7:
            score -= 6.0
    else:
        if 8 <= t_len <= 48:
            score += 18.0
        if 2 <= tag_count <= 6:
            score += 16.0
        if b_len >= 100:
            score += 18.0

    return _clamp(score, 10.0, 100.0)


def _score_emotional_resonance(title: str, body: str) -> float:
    text = f"{title or ''}\n{body or ''}"
    text_lower = text.lower()
    tail = (body or "").strip()[-160:].lower()

    score = 26.0

    # 1. Reader-centric pronouns / identity framing
    zh_pronouns = sum(1 for p in _READER_PRONOUNS_ZH if p in text)
    en_pronouns = sum(1 for p in _READER_PRONOUNS_EN if re.search(rf"\b{re.escape(p)}\b", text_lower))
    score += min(24.0, (zh_pronouns + en_pronouns) * 7.0)

    # 2. Concrete benefit / pain-point resolution
    zh_ben = sum(1 for b in _BENEFIT_TERMS_ZH if b in text)
    en_ben = sum(1 for b in _BENEFIT_TERMS_EN if re.search(rf"\b{re.escape(b)}\b", text_lower))
    score += min(28.0, (zh_ben + en_ben) * 6.5)

    # 3. Call-to-action / save-worthy closing
    zh_cta = sum(1 for c in _CTA_TERMS_ZH if c in text)
    en_cta = sum(1 for c in _CTA_TERMS_EN if re.search(rf"\b{re.escape(c)}\b", text_lower))
    tail_cta = sum(1 for c in _CTA_TERMS_ZH if c in tail) + sum(1 for c in _CTA_TERMS_EN if c in tail)
    score += min(22.0, (zh_cta + en_cta) * 7.0 + (4.0 if tail_cta > 0 else 0.0))

    return _clamp(score, 10.0, 100.0)


def _build_suggestions(
    dimensions: dict[str, float],
    *,
    platform: str,
    title: str,
    hashtags: list[str],
    compliance: dict[str, Any],
) -> list[str]:
    suggestions: list[str] = []

    if dimensions["hook_curiosity"] < 82.0:
        suggestions.append(
            "[Hook 吸引力] 标题前 12 字建议加入具体数字、悬念提问或反常识对比（如「实测/为什么/别再」）。"
            " | Add a concrete number, question, or contrarian contrast in your opening hook."
        )

    if dimensions["data_density"] < 82.0:
        suggestions.append(
            "[数据密度] 补充至少 2 组量化指标（百分比、倍差、耗时或成本）并标注可溯源信源链接。"
            " | Ground the copy with >=2 concrete metrics (%, multipliers, timeframes) and a verifiable source."
        )

    if dimensions["readability"] < 82.0:
        suggestions.append(
            "[结构可读性] 拆分为 3-4 个短段落并使用「1. / 2. / 3.」编号清单，避免大段无换行的文字墙。"
            " | Break text into 3-4 crisp paragraphs with numbered bullets to eliminate walls of text."
        )

    if dimensions["platform_fit"] < 82.0:
        plat = (platform or "xiaohongshu").lower()
        if plat == "xiaohongshu":
            suggestions.append(
                f"[平台适配 · 小红书] 标题控制在 24 字以内（当前 {len(title.strip())} 字），并搭配 3-6 个垂类标签（当前 {len(hashtags)} 个）。"
                " | Keep Xiaohongshu title <=24 chars and attach 3-6 niche hashtags."
            )
        elif plat == "x_twitter":
            suggestions.append(
                "[平台适配 · X Thread] 采用「1/ 2/ 3/」编号串联核心观点，首条 80 字内抛结论。"
                " | Structure as a numbered 1/ 2/ 3/ thread with an upfront TL;DR hook."
            )
        elif plat == "douyin":
            suggestions.append(
                "[平台适配 · 抖音] 首句控制在 30 字内直给反差结论，压缩长句以适配前 3 秒口播完播节奏。"
                " | Open with a punchy <=30-char spoken hook and tighten long sentences for 3-second retention."
            )
        else:
            suggestions.append(
                f"[平台适配 · {platform}] 优化标题长度、段落结构与标签数量（当前 {len(hashtags)} 个标签）以贴合平台推荐机制。"
                f" | Tune title length, formatting cadence, and hashtag count for {platform}."
            )

    if dimensions["compliance_safety"] < 82.0:
        spans = compliance.get("spans") or []
        flagged = ", ".join(
            f"「{sp['matched_text']}」→「{sp.get('replacement_hint') or '安全表达'}」"
            for sp in spans[:4]
        )
        detail = f"命中高风险词：{flagged}。" if flagged else "检测到潜在广告法或平台限流敏感词。"
        suggestions.append(
            f"[合规安全] {detail}建议立即替换为中性实测表达，避免限流或下架。"
            " | Replace flagged banned/extreme terms with factual, compliant phrasing to avoid shadowbans."
        )

    if dimensions["emotional_resonance"] < 82.0:
        suggestions.append(
            "[情绪与互动共鸣] 增加面向读者的第二人称（「你/团队」）痛点收益表达，并在文末加入收藏/评论引导 CTA。"
            " | Address the reader directly with concrete benefits and end with a save/comment CTA."
        )

    return suggestions


def serialize_viral_record(record: ViralAnalysisRecord) -> dict[str, Any]:
    overall = float(record.overall_score or 0.0)
    return {
        "id": record.id,
        "workspace_id": record.workspace_id,
        "variant_id": record.variant_id,
        "platform": record.platform,
        "title": record.title,
        "body_preview": record.body_preview,
        "overall_score": overall,
        "grade": compute_viral_grade(overall),
        "dimensions": dict(record.dimensions_json or {}),
        "suggestions": list(record.suggestions_json or []),
        "generated_hooks": list(record.generated_hooks_json or []),
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


async def analyze_viral_potential(
    db: AsyncSession,
    workspace_id: str,
    *,
    title: str,
    body: str,
    platform: str = "xiaohongshu",
    hashtags: list[str] | None = None,
    variant_id: str | None = None,
    save_record: bool = True,
) -> dict[str, Any]:
    """Run quantitative 6-axis viral potential scoring with real Compliance Guard integration."""
    clean_title = (title or "").strip()
    clean_body = (body or "").strip()
    plat = (platform or "xiaohongshu").strip().lower()
    resolved_tags = _extract_hashtags(clean_body, hashtags)

    # Real compliance scan against workspace rules (China Ad Law + Platform Bans)
    compliance = await scan_text_compliance(
        db,
        workspace_id,
        f"{clean_title}\n{clean_body}",
        platform=plat,
        auto_fix=False,
    )
    block_count = int(compliance.get("block_count", 0))
    warn_count = int(compliance.get("warn_count", 0))
    compliance_safety = _clamp(100.0 - block_count * 28.0 - warn_count * 10.0, 10.0, 100.0)

    dimensions: dict[str, float] = {
        "hook_curiosity": _score_hook_curiosity(clean_title, clean_body),
        "data_density": _score_data_density(clean_title, clean_body),
        "readability": _score_readability(clean_body),
        "platform_fit": _score_platform_fit(clean_title, clean_body, plat, resolved_tags),
        "compliance_safety": compliance_safety,
        "emotional_resonance": _score_emotional_resonance(clean_title, clean_body),
    }

    weighted = sum(dimensions[k] * w for k, w in DIMENSION_WEIGHTS.items())
    overall_score = _clamp(weighted, 0.0, 100.0)
    grade = compute_viral_grade(overall_score)

    suggestions = _build_suggestions(
        dimensions,
        platform=plat,
        title=clean_title,
        hashtags=resolved_tags,
        compliance=compliance,
    )

    compliance_summary = {
        "passed": bool(compliance.get("passed", True)),
        "risk_level": compliance.get("risk_level", "clean"),
        "block_count": block_count,
        "warn_count": warn_count,
        "spans": compliance.get("spans", []),
        "fixed_text": compliance.get("fixed_text", ""),
    }

    safe_variant_id: str | None = None
    if variant_id:
        existing_var = await db.get(ContentVariant, variant_id)
        if existing_var and existing_var.workspace_id == workspace_id:
            safe_variant_id = existing_var.id

    record_id: str | None = None
    created_at_iso: str | None = None
    if save_record:
        rec = ViralAnalysisRecord(
            workspace_id=workspace_id,
            variant_id=safe_variant_id,
            platform=plat,
            title=clean_title[:320] or "(Untitled)",
            body_preview=clean_body[:500],
            overall_score=overall_score,
            dimensions_json=dimensions,
            suggestions_json=suggestions,
            generated_hooks_json=[],
        )
        db.add(rec)
        await db.flush()
        record_id = rec.id
        created_at_iso = rec.created_at.isoformat() if rec.created_at else utcnow().isoformat()

    return {
        "id": record_id,
        "workspace_id": workspace_id,
        "variant_id": safe_variant_id or variant_id,
        "platform": plat,
        "title": clean_title,
        "body_preview": clean_body[:500],
        "overall_score": overall_score,
        "grade": grade,
        "dimensions": dimensions,
        "suggestions": suggestions,
        "hashtags": resolved_tags,
        "compliance_summary": compliance_summary,
        "created_at": created_at_iso,
    }


def _short_topic(topic: str, max_len: int) -> str:
    clean = re.sub(r"\s+", " ", (topic or "AI 内容工作流").strip())
    if len(clean) <= max_len:
        return clean
    cut = clean[:max_len]
    if cut and cut[-1].isascii() and cut[-1].isalnum() and clean[max_len].isascii() and clean[max_len].isalnum():
        sep = max(cut.rfind(" "), cut.rfind("-"), cut.rfind("："), cut.rfind("，"))
        if sep >= max_len // 2:
            cut = cut[:sep]
    return cut.rstrip(" ,，-：:")


def _build_deterministic_hooks(
    topic: str,
    platform: str,
    target_language: str,
    count: int,
) -> list[dict[str, str]]:
    plat = (platform or "xiaohongshu").strip().lower()
    is_xhs = plat == "xiaohongshu"
    lang = (target_language or "zh").strip().lower()

    if lang.startswith("en"):
        st = _short_topic(topic, 34)
        base = [
            {
                "style": "data",
                "style_label": "数据实测 (Data Benchmark)",
                "title": f"We tested {st} for 14 days: 68% faster output",
                "hook_opening": (
                    f"1/ Real benchmark first: after 14 days testing {topic}, our workflow cut turnaround by 68% "
                    f"and lifted saves 2.4x. Here are the exact numbers you can reuse today:\n\n"
                    f"2/ Bookmark this breakdown & check verified benchmarks below. #AI #CreatorOps #Growth"
                ),
                "rationale": "Leads with concrete 14-day benchmark metrics and verifiable ROI.",
            },
            {
                "style": "contrarian",
                "style_label": "反常识破局 (Contrarian)",
                "title": f"Stop doing {st} the slow way — what actually works",
                "hook_opening": (
                    f"1/ Most teams waste 6+ hours/week on {topic} because they optimize the wrong step. "
                    f"Here is the contrarian 3-step system that cut latency by 62%:\n\n"
                    f"2/ Save this playbook before your next sprint. #Workflow #AI #Productivity"
                ),
                "rationale": "Challenges legacy habits with a clear before/after contrast.",
            },
            {
                "style": "suspense",
                "style_label": "悬念反差 (Suspense Gap)",
                "title": f"Why top teams quietly switched to {st} in 2026?",
                "hook_opening": (
                    f"1/ Why did 82% of top creator teams rebuild their {topic} stack this quarter? "
                    f"We audited 30+ live workflows and uncovered 3 surprising bottlenecks:\n\n"
                    f"2/ Read the 3-minute breakdown & bookmark for your team. #TechTrends #AI #Strategy"
                ),
                "rationale": "Opens an immediate curiosity gap backed by audit scale.",
            },
            {
                "style": "story",
                "style_label": "亲历复盘 (Founder Postmortem)",
                "title": f"30-day teardown: how {st} tripled our shipping speed",
                "hook_opening": (
                    f"1/ 30 days ago our team struggled to ship 3 assets/day on {topic}. "
                    f"After one architectural pivot, we hit 12 verified assets/day with 92% accuracy:\n\n"
                    f"2/ Here is the exact timeline & lessons so you avoid our mistakes. #BuildInPublic #AI #CaseStudy"
                ),
                "rationale": "First-person transformation story with crisp before/after metrics.",
            },
            {
                "style": "checklist",
                "style_label": "直接抄作业清单 (Actionable Checklist)",
                "title": f"5-step {st} checklist you can copy in 10 minutes",
                "hook_opening": (
                    f"1/ Skip the fluff — here is the exact 5-step {topic} checklist our team uses daily "
                    f"to boost output 3x while keeping 100% factual grounding:\n\n"
                    f"2/ Save & share this template with your operators. #Checklist #Playbook #AI"
                ),
                "rationale": "High save-rate utility promise with immediate 10-minute payoff.",
            },
        ]
    else:
        t_short = _short_topic(topic, 10 if is_xhs else 18)
        base = [
            {
                "style": "data",
                "style_label": "数据实测",
                "title": f"实测14天！{t_short}效率拉满3倍" if is_xhs else f"实测 14 天！{t_short} 提效 68% 的核心数据拆解",
                "hook_opening": (
                    f"先甩实测数据：围绕「{topic}」连续跑了 14 天对比测试，单条生产耗时下降 68%，收藏率提升 2.4 倍！\n\n"
                    f"1. 核心差异在哪里？帮你把 3 组真实基准数据和信源核验拆透。\n"
                    f"2. 建议先收藏，评论区告诉我你目前卡在哪一步？ #AI效率 #实测拆解 #增长干货 #{plat}"
                ),
                "rationale": "首行抛出 14 天实测与 68% 提效数据，强数字锚点拉高点击与信任感。",
            },
            {
                "style": "contrarian",
                "style_label": "反常识破局",
                "title": f"别再盲做{t_short}！90%人踩坑" if is_xhs else f"别再沿用旧打法！90% 团队在 {t_short} 上忽略的反常识真相",
                "hook_opening": (
                    f"先说反直觉结论：很多人做不好「{topic}」，不是不够努力，而是把 80% 时间花错了环节！\n\n"
                    f"1. 对比传统人工流程，换掉这 2 个低效动作后，团队产能直接翻倍。\n"
                    f"2. 建议收藏避坑清单，帮你少走 3 个月弯路！ #避坑指南 #效率翻倍 #自媒体干货 #{plat}"
                ),
                "rationale": "利用「别再 + 90% 踩坑」打破常规认知，制造强对比情绪钩子。",
            },
            {
                "style": "suspense",
                "style_label": "悬念反差",
                "title": f"为什么头部都在转向{t_short}？" if is_xhs else f"为什么头部团队都在悄悄押注 {t_short}？底层差距藏在这 3 点",
                "hook_opening": (
                    f"同样做内容，为什么头部团队用「{topic}」日产 20 条还能稳住 9.4% 互动率，而多数人每天熬夜却没流量？\n\n"
                    f"1. 我们拆解了 30+ 一线实战样本，发现真正拉开差距的是这 3 个隐蔽开关。\n"
                    f"2. 点赞收藏这份拆解，评论区交流你的实操痛点！ #深度拆解 #内容工厂 #流量密码 #{plat}"
                ),
                "rationale": "用「头部 vs 普通人」的数据反差发问，前 3 秒锁住好奇心。",
            },
            {
                "style": "story",
                "style_label": "亲历复盘",
                "title": f"亲测30天复盘：{t_short}提速3倍" if is_xhs else f"亲历 30 天完整复盘：把 {t_short} 跑通后，我们省下 65% 人工耗时",
                "hook_opening": (
                    f"30 天前我们团队在「{topic}」上每天反复返工 5 小时；重构工作流后，不仅省下 65% 人工时间，还跑出 3 条爆款！\n\n"
                    f"1. 从 0 到 1 踩过的 3 个大坑与最终落地方案，今天全部透明复盘给你。\n"
                    f"2. 建议码住慢慢看，直接复用我们验证过的参数！ #复盘日记 #实战经验 #个人成长 #{plat}"
                ),
                "rationale": "真实时间线与前后对比故事，兼具代入感与可信度。",
            },
            {
                "style": "checklist",
                "style_label": "直接抄作业清单",
                "title": f"{t_short}5步清单，10分钟抄作业" if is_xhs else f"直接抄作业！{t_short} 5 步高转化落地清单（附核验模板）",
                "hook_opening": (
                    f"不讲虚概念，直接给你一套 10 分钟就能照着跑的「{topic}」5 步落地清单，实测团队交付效率提升 3 倍：\n\n"
                    f"1. 从选题信号筛选、多源证据核验到合规体检，每一步都有明确验收标准。\n"
                    f"2. 强烈建议收藏这份模板，需要哪一步的细节欢迎在评论区留言！ #抄作业清单 #效率模板 #实操指南 #{plat}"
                ),
                "rationale": "明确承诺「5 步 + 10 分钟抄作业」，精准击中收藏转化动机。",
            },
        ]

    return base[: max(1, min(len(base), count))]


def _parse_llm_hooks_json(raw_text: str) -> list[dict[str, str]] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    # Strip markdown code fences if present
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    start = candidate.find("[")
    end = candidate.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(candidate[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, list) or len(parsed) < 3:
        return None
    valid: list[dict[str, str]] = []
    style_labels = dict(HOOK_STYLES)
    for idx, item in enumerate(parsed):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        hook_opening = str(item.get("hook_opening") or item.get("opening") or "").strip()
        if not title or not hook_opening:
            continue
        style = str(item.get("style") or HOOK_STYLES[idx % len(HOOK_STYLES)][0]).strip().lower()
        if style not in style_labels:
            style = HOOK_STYLES[idx % len(HOOK_STYLES)][0]
        valid.append(
            {
                "style": style,
                "style_label": str(item.get("style_label") or style_labels[style]),
                "title": title,
                "hook_opening": hook_opening,
                "rationale": str(item.get("rationale") or "高转化结构化钩子").strip(),
            }
        )
    return valid if len(valid) >= 3 else None


async def generate_viral_hooks(
    db: AsyncSession,
    workspace_id: str,
    *,
    topic: str,
    platform: str = "xiaohongshu",
    current_title: str = "",
    target_language: str = "zh",
    count: int = 5,
    variant_id: str | None = None,
) -> dict[str, Any]:
    """Generate 5 distinct high-converting title & opening hook pairs, each scored by the 6-axis viral engine."""
    clean_topic = (topic or current_title or "AI 内容自动化工作流").strip()
    plat = (platform or "xiaohongshu").strip().lower()
    lang = (target_language or "zh").strip().lower()
    desired_count = max(1, min(int(count or 5), 5))

    deterministic_fallback = _build_deterministic_hooks(clean_topic, plat, lang, desired_count)

    prompt = (
        f"Generate {desired_count} distinct viral title & opening hook pairs for platform '{plat}' in language '{lang}'.\n"
        f"Topic: {clean_topic}\n"
        + (f"Current title to outperform: {current_title}\n" if current_title else "")
        + "Cover these 5 styles: data (数据实测), contrarian (反常识破局), suspense (悬念反差), "
        "story (亲历复盘), checklist (直接抄作业清单).\n"
        "Return STRICT JSON array of objects with keys: style, style_label, title, hook_opening, rationale. "
        "Avoid China Ad Law banned words (e.g. 全网第一, 史上最, 100%有效, 加微信)."
    )

    llm_resp = await llm_gateway.complete(
        prompt=prompt,
        tier="strong",
        db=db,
        workspace_id=workspace_id,
        fallback_fn=lambda: json.dumps(deterministic_fallback, ensure_ascii=False),
    )

    candidates = _parse_llm_hooks_json(llm_resp.get("text", "")) or deterministic_fallback
    candidates = candidates[:desired_count]

    scored_hooks: list[dict[str, Any]] = []
    for cand in candidates:
        eval_res = await analyze_viral_potential(
            db,
            workspace_id,
            title=cand["title"],
            body=cand["hook_opening"],
            platform=plat,
            save_record=False,
        )
        scored_hooks.append(
            {
                "style": cand["style"],
                "style_label": cand["style_label"],
                "title": cand["title"],
                "hook_opening": cand["hook_opening"],
                "rationale": cand["rationale"],
                "predicted_score": eval_res["overall_score"],
                "grade": eval_res["grade"],
                "dimensions": eval_res["dimensions"],
                "compliance_passed": eval_res["compliance_summary"]["passed"],
            }
        )

    # Sort descending by real predicted_score
    scored_hooks.sort(key=lambda h: (-float(h["predicted_score"]), h["style"]))

    # Attach generated hooks to the latest ViralAnalysisRecord for this variant if one exists
    if variant_id:
        rec_res = await db.execute(
            select(ViralAnalysisRecord)
            .where(
                ViralAnalysisRecord.workspace_id == workspace_id,
                ViralAnalysisRecord.variant_id == variant_id,
            )
            .order_by(desc(ViralAnalysisRecord.created_at))
            .limit(1)
        )
        latest_rec = rec_res.scalar_one_or_none()
        if latest_rec is not None:
            latest_rec.generated_hooks_json = scored_hooks
            await db.flush()

    return {
        "topic": clean_topic,
        "platform": plat,
        "target_language": lang,
        "variant_id": variant_id,
        "count": len(scored_hooks),
        "hooks": scored_hooks,
        "mode": llm_resp.get("mode", "offline_fallback"),
        "model": llm_resp.get("model", ""),
    }


async def apply_hook_to_variant(
    db: AsyncSession,
    workspace_id: str,
    variant_id: str,
    *,
    title: str,
    hook_opening: str = "",
    actor_user_id: str | None = None,
    actor_name: str = "admin",
) -> dict[str, Any]:
    """Apply a winning viral title (and optional opening hook) onto a ContentVariant with AuditLog trace."""
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != workspace_id:
        raise LookupError("ContentVariant not found")

    new_title = (title or "").strip()
    if not new_title:
        raise ValueError("Title cannot be empty")

    old_title = variant.title
    old_body = variant.body or ""
    clean_opening = (hook_opening or "").strip()

    variant.title = new_title[:320]
    if clean_opening:
        if old_body.startswith(clean_opening):
            variant.body = old_body
        elif old_body:
            variant.body = f"{clean_opening}\n\n{old_body}"
        else:
            variant.body = clean_opening

    # Refresh compliance report on updated variant text
    comp = await scan_text_compliance(
        db,
        workspace_id,
        f"{variant.title}\n{variant.body}",
        platform=variant.platform,
        auto_fix=False,
    )
    variant.compliance_report_json = comp
    variant.updated_at = utcnow()

    audit = await log_audit_event(
        db,
        workspace_id,
        actor_user_id=actor_user_id,
        actor_name=actor_name,
        action="viral_lab.hook_applied",
        resource_type="content_variant",
        resource_id=variant.id,
        diff_json={
            "platform": variant.platform,
            "old_title": old_title,
            "new_title": variant.title,
            "hook_opening_prepended": bool(clean_opening),
            "hook_opening_preview": clean_opening[:160],
        },
    )
    await db.flush()

    return {
        "ok": True,
        "variant_id": variant.id,
        "master_id": variant.master_id,
        "platform": variant.platform,
        "old_title": old_title,
        "title": variant.title,
        "body": variant.body,
        "hook_opening_applied": bool(clean_opening),
        "compliance_report": comp,
        "audit_id": audit.id,
        "updated_at": variant.updated_at.isoformat() if variant.updated_at else None,
    }


async def list_viral_history(
    db: AsyncSession,
    workspace_id: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Return recent ViralAnalysisRecord rows for the workspace."""
    safe_limit = max(1, min(int(limit or 25), 100))
    res = await db.execute(
        select(ViralAnalysisRecord)
        .where(ViralAnalysisRecord.workspace_id == workspace_id)
        .order_by(desc(ViralAnalysisRecord.created_at))
        .limit(safe_limit)
    )
    return [serialize_viral_record(r) for r in res.scalars().all()]
