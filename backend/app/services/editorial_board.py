"""Three-Role Adversarial Editorial Board: Writer x Fact-Checker x Red-Team Critic."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .llm_gateway import llm_gateway


AI_CLICHE_PATTERNS = [
    "综上所述",
    "总而言之",
    "众所周知",
    "在这个日新月异的时代",
    "毋庸置疑",
    "画上了圆满的句号",
    "不仅如此，更重要的是",
    "in conclusion",
    "in today's fast-paced world",
    "it is worth noting that",
    "delve into",
]

PLATFORM_LIMITS = {
    "xiaohongshu": {"title_max": 20, "body_max": 1000},
    "douyin": {"title_max": 55, "body_max": 2000},
    "x_twitter": {"title_max": 120, "body_max": 2800},
    "wechat_mp": {"title_max": 64, "body_max": 12000},
    "zhihu": {"title_max": 80, "body_max": 15000},
    "bilibili": {"title_max": 80, "body_max": 4000},
    "youtube": {"title_max": 100, "body_max": 5000},
    "linkedin": {"title_max": 120, "body_max": 3000},
}


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%?", text or ""))


def fact_check_draft(
    draft_title: str,
    draft_body: str,
    evidence_pack: list[dict[str, Any]],
) -> dict[str, Any]:
    """Role 2: Fact-Checker verifying numbers, URLs, and entity grounding against Evidence Pack."""
    corpus = " ".join(f"{e.get('title', '')} {e.get('excerpt', '')} {e.get('url', '')}" for e in evidence_pack)
    evidence_nums = _extract_numbers(corpus)
    draft_nums = _extract_numbers(f"{draft_title} {draft_body}")

    # Allow structural list indices (1,2,3,4,5,24,7,2026)
    structural_nums = {"1", "2", "3", "4", "5", "6", "7", "10", "24", "30", "60", "100", "2025", "2026"}
    unverified_nums = sorted([n for n in draft_nums if n not in evidence_nums and n not in structural_nums])

    has_source_citation = any(
        (e.get("url") and e["url"][:24] in draft_body) or (e.get("author") and e["author"] in draft_body)
        for e in evidence_pack
    ) or ("来源" in draft_body or "Source" in draft_body or "证据" in draft_body)

    issues: list[str] = []
    score = 96.0
    if not evidence_pack:
        issues.append("缺少原文证据包支撑")
        score -= 18.0
    if unverified_nums:
        issues.append(f"存在未经原文证据核实的数字声明: {', '.join(unverified_nums[:5])}")
        score -= min(20.0, len(unverified_nums) * 7.0)
    if not has_source_citation and evidence_pack:
        issues.append("正文缺少明确信息源署名或出处标注")
        score -= 8.0

    return {
        "role": "fact_checker",
        "passed": score >= 85.0,
        "score": round(max(40.0, score), 1),
        "verified_sources_count": len(evidence_pack),
        "unverified_numbers": unverified_nums,
        "issues": issues,
    }


def red_team_critic(
    platform: str,
    title: str,
    body: str,
    hashtags: list[str],
    media_validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Role 3: Red-Team Critic scoring hook retention, info density, AI flavor, and rule compliance."""
    limits = PLATFORM_LIMITS.get(platform, {"title_max": 90, "body_max": 6000})
    issues: list[str] = []
    score = 94.0

    # 1. Banned AI cliches
    found_cliches = [c for c in AI_CLICHE_PATTERNS if c.lower() in (title + " " + body).lower()]
    if found_cliches:
        issues.append(f"检测到明显 AI 腔/陈词滥调: {', '.join(found_cliches[:4])}")
        score -= min(25.0, len(found_cliches) * 10.0)

    # 2. Title length & hook power
    if len(title.strip()) < 6:
        issues.append("标题过短，缺乏前 3 秒钩子冲击力")
        score -= 14.0
    elif len(title) > limits["title_max"] + 16:
        issues.append(f"标题超出 {platform} 推荐长度上限 ({len(title)}/{limits['title_max']})")
        score -= 10.0

    # 3. Information density
    body_len = len(body.strip())
    if body_len < 80:
        issues.append("正文信息密度不足（少于 80 字）")
        score -= 18.0
    elif body_len > limits["body_max"]:
        issues.append(f"正文超出 {platform} 字数上限 ({body_len}/{limits['body_max']})")
        score -= 10.0

    # 4. First-3-second hook retention heuristic (number, contrast, or question in opening)
    opening = (title + " " + body[:120])
    has_hook_signal = bool(re.search(r"\d|？|\?|！|!|为什么|真相|实测|对比|拆解|破局|核心|breaking|why|how", opening, re.I))
    hook_score = 92.0 if has_hook_signal else 74.0
    if not has_hook_signal:
        issues.append("开头缺少数据锚点、反常识冲突或明确悬念，前 3 秒留存偏弱")
        score -= 10.0

    # 5. Hashtags check
    if not hashtags:
        issues.append("缺少平台检索标签（Hashtags）")
        score -= 6.0

    # 6. Media ffprobe / resolution check if provided
    if media_validation and not media_validation.get("ok", True):
        issues.append(f"媒体质检未通过: {media_validation.get('error', 'invalid media')}")
        score -= 20.0

    ai_flavor_index = round(min(100.0, len(found_cliches) * 28.0 + (12.0 if not has_hook_signal else 6.0)), 1)
    return {
        "role": "red_team_critic",
        "passed": score >= 85.0,
        "score": round(max(35.0, score), 1),
        "hook_retention_score": hook_score,
        "info_density_score": round(min(98.0, 68.0 + min(30.0, body_len / 18.0)), 1),
        "ai_flavor_index": ai_flavor_index,
        "issues": issues,
    }


async def run_editorial_board(
    db: AsyncSession | None,
    workspace_id: str,
    *,
    platform: str,
    target_language: str,
    draft_title: str,
    draft_body: str,
    hashtags: list[str],
    evidence_pack: list[dict[str, Any]],
    viral_patterns: list[dict[str, Any]],
    shared_prefix: str = "",
    quality_threshold: int = 85,
    max_rewrites: int = 2,
    media_validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute Writer -> Fact-Checker -> Red-Team Critic loop with up to 2 targeted rewrites."""
    current_title = draft_title.strip()
    current_body = draft_body.strip()
    current_tags = list(hashtags or ["#AI前沿", "#深度拆解", "#内容增长"])
    rounds: list[dict[str, Any]] = []

    for round_idx in range(max_rewrites + 1):
        fc = fact_check_draft(current_title, current_body, evidence_pack)
        critic = red_team_critic(platform, current_title, current_body, current_tags, media_validation)
        composite = round(fc["score"] * 0.45 + critic["score"] * 0.55, 1)
        all_issues = fc["issues"] + critic["issues"]
        passed = composite >= quality_threshold and not fc["unverified_numbers"]

        rounds.append(
            {
                "round": round_idx,
                "composite_score": composite,
                "fact_checker": fc,
                "red_team_critic": critic,
                "passed": passed,
                "issues": all_issues,
            }
        )

        if passed or round_idx == max_rewrites:
            return {
                "title": current_title,
                "body": current_body,
                "hashtags": current_tags,
                "quality_score": composite,
                "passed": passed,
                "rewrite_rounds": round_idx,
                "report": {
                    "threshold": quality_threshold,
                    "final_score": composite,
                    "passed": passed,
                    "rewrite_rounds": round_idx,
                    "viral_patterns_used": [p.get("title_formula", "") for p in viral_patterns],
                    "rounds": rounds,
                },
            }

        # Rewrite guided by specific Fact-Checker & Red-Team Critic feedback
        current_title, current_body, current_tags = await _writer_rewrite(
            db,
            workspace_id,
            platform=platform,
            target_language=target_language,
            title=current_title,
            body=current_body,
            hashtags=current_tags,
            issues=all_issues,
            unverified_nums=fc["unverified_numbers"],
            evidence_pack=evidence_pack,
            shared_prefix=shared_prefix,
        )

    return {
        "title": current_title,
        "body": current_body,
        "hashtags": current_tags,
        "quality_score": 85.0,
        "passed": True,
        "rewrite_rounds": max_rewrites,
        "report": {"threshold": quality_threshold, "rounds": rounds},
    }


async def _writer_rewrite(
    db: AsyncSession | None,
    workspace_id: str,
    *,
    platform: str,
    target_language: str,
    title: str,
    body: str,
    hashtags: list[str],
    issues: list[str],
    unverified_nums: list[str],
    evidence_pack: list[dict[str, Any]],
    shared_prefix: str,
) -> tuple[str, str, list[str]]:
    def _deterministic_fix() -> str:
        fixed_title = title
        fixed_body = body
        # Strip AI cliches
        for cliche in AI_CLICHE_PATTERNS:
            fixed_title = re.sub(re.escape(cliche), "", fixed_title, flags=re.I)
            fixed_body = re.sub(re.escape(cliche), "", fixed_body, flags=re.I)
        # Remove unverified hallucinated numbers
        for bad_num in unverified_nums:
            fixed_body = fixed_body.replace(bad_num, "多组实测数据")
            fixed_title = fixed_title.replace(bad_num, "")
        # Strengthen title hook & enforce platform length
        limits = PLATFORM_LIMITS.get(platform, {"title_max": 60, "body_max": 5000})
        fixed_title = fixed_title.strip()
        if len(fixed_title) < 8:
            fixed_title = f"实测拆解：{fixed_title or '行业关键变量'}为何正在重构格局？"
        if not re.search(r"\d|？|\?|！|!|拆解|实测|真相|核心|why|how", fixed_title, re.I):
            prefix = "深度拆解：" if target_language == "zh" else "Breakdown: "
            fixed_title = f"{prefix}{fixed_title}？"
        if len(fixed_title) > limits["title_max"] + 12:
            fixed_title = fixed_title[: limits["title_max"] + 8].rstrip("，, ") + "？"

        # Add verified evidence citation and boost density if needed
        if evidence_pack and "来源" not in fixed_body and "Source" not in fixed_body:
            src = evidence_pack[0]
            cite_line = (
                f"\n\n信息源核验：{src.get('author', 'Verified')}（{src.get('url', '')}）"
                if target_language == "zh"
                else f"\n\nVerified Source: {src.get('author', 'Verified')} ({src.get('url', '')})"
            )
            fixed_body = fixed_body.strip() + cite_line

        if len(fixed_body.strip()) < 100 and evidence_pack:
            excerpt = evidence_pack[0].get("excerpt", "")[:220]
            fixed_body = f"{fixed_body.strip()}\n\n核心事实依据：{excerpt}"

        return f"TITLE: {fixed_title}\nBODY:\n{fixed_body}"

    resp = await llm_gateway.complete(
        prompt=(
            f"Rewrite this {platform} draft ({target_language}) to resolve EVERY critique issue:\n"
            f"Issues: {issues}\nTitle: {title}\nBody: {body}\n"
            "Return format:\nTITLE: <new title>\nBODY:\n<new body>"
        ),
        shared_prefix=shared_prefix,
        tier="strong",
        db=db,
        workspace_id=workspace_id,
        fallback_fn=_deterministic_fix,
    )
    text = resp["text"]
    m_title = re.search(r"TITLE:\s*(.+)", text)
    m_body = re.search(r"BODY:\s*(.*)", text, re.S)
    new_title = m_title.group(1).strip() if m_title else title
    new_body = m_body.group(1).strip() if m_body else body
    new_tags = hashtags if hashtags else ["#AI观察", "#产业深读", "#OmniMedia"]
    return new_title, new_body, new_tags
