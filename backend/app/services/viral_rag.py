"""ViralPattern RAG repository for retrieving top-performing hooks & templates."""
from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ViralPattern


async def retrieve_top_viral_patterns(
    db: AsyncSession,
    workspace_id: str,
    platform: str,
    niche: str = "ai_tech",
    limit: int = 3,
) -> list[dict]:
    """Retrieve Top-K viral patterns prioritizing exact platform+niche then global platform."""
    res = await db.execute(
        select(ViralPattern)
        .where(ViralPattern.workspace_id == workspace_id)
        .order_by(desc(ViralPattern.avg_engagement_rate))
    )
    all_patterns = list(res.scalars().all())
    scored: list[tuple[float, ViralPattern]] = []
    for p in all_patterns:
        score = p.avg_engagement_rate * 100.0
        if p.platform == platform:
            score += 30.0
        elif p.platform == "all":
            score += 10.0
        if p.niche == niche:
            score += 15.0
        scored.append((score, p))
    scored.sort(key=lambda item: item[0], reverse=True)
    top = [p for _, p in scored[:limit]]
    for p in top:
        p.usage_count += 1
    return [
        {
            "id": p.id,
            "platform": p.platform,
            "niche": p.niche,
            "hook_type": p.hook_type,
            "title_formula": p.title_formula,
            "hook_template": p.hook_template,
            "structure": p.structure_json,
            "visual_theme": p.visual_theme,
            "avg_engagement_rate": p.avg_engagement_rate,
        }
        for p in top
    ]
