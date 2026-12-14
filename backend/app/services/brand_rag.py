"""Brand Knowledge Base & Semantic RAG retrieval with Brand Kit palette/watermark context."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import BrandKnowledgeDoc
from .llm_gateway import cosine_similarity, local_semantic_embedding

_ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_-]")
_SENTENCE_BREAKS = ("\n\n", "\n", "。", "！", "？", "；", ". ", "! ", "? ", "; ")


def _is_ascii_word_char(ch: str) -> bool:
    return bool(ch and _ASCII_WORD_RE.match(ch))


def chunk_document_text(
    content: str,
    *,
    chunk_size: int = 260,
    overlap: int = 40,
) -> list[dict[str, Any]]:
    """Split text into ~260-char overlapping chunks cleanly without breaking ASCII words."""
    text = re.sub(r"\r\n?", "\n", (content or "")).strip()
    if not text:
        return []

    chunk_size = max(60, int(chunk_size))
    overlap = max(0, min(int(overlap), chunk_size // 2))

    chunks: list[dict[str, Any]] = []
    n = len(text)
    start = 0
    idx = 0

    while start < n:
        raw_end = min(n, start + chunk_size)
        end = raw_end

        if end < n:
            # Prefer a natural sentence/paragraph boundary in the latter portion of the window
            min_preferred = start + int(chunk_size * 0.55)
            best_break = -1
            for sep in _SENTENCE_BREAKS:
                pos = text.rfind(sep, min_preferred, end)
                if pos != -1:
                    candidate = pos + len(sep)
                    if candidate > best_break:
                        best_break = candidate

            if best_break != -1:
                end = best_break
            elif _is_ascii_word_char(text[end - 1]) and _is_ascii_word_char(text[end]):
                # Walk backward to avoid splitting an ASCII word in half
                back = end
                min_back = start + max(20, chunk_size // 3)
                while back > min_back and _is_ascii_word_char(text[back - 1]):
                    back -= 1
                if back > min_back:
                    end = back
                else:
                    # Single very long ASCII token: walk forward to its end
                    fwd = end
                    max_fwd = min(n, start + int(chunk_size * 1.35))
                    while fwd < max_fwd and _is_ascii_word_char(text[fwd]):
                        fwd += 1
                    end = fwd

        raw_slice = text[start:end]
        lead_ws = len(raw_slice) - len(raw_slice.lstrip())
        trail_ws = len(raw_slice) - len(raw_slice.rstrip())
        chunk_text = raw_slice.strip()
        if chunk_text:
            char_start = start + lead_ws
            char_end = end - trail_ws
            chunks.append(
                {
                    "chunk_index": idx,
                    "text": chunk_text,
                    "char_start": char_start,
                    "char_end": char_end,
                    "embedding": local_semantic_embedding(chunk_text, dim=128),
                }
            )
            idx += 1

        if end >= n:
            break

        next_start = max(start + 1, end - overlap)
        # Avoid starting the next chunk inside an ASCII word
        if next_start < n and next_start > start and _is_ascii_word_char(text[next_start - 1]) and _is_ascii_word_char(text[next_start]):
            # Try advancing to the next word boundary first
            fwd = next_start
            while fwd < end and _is_ascii_word_char(text[fwd]):
                fwd += 1
            while fwd < n and text[fwd].isspace():
                fwd += 1
            if fwd < n and fwd > start:
                next_start = fwd
            else:
                # Fall back to stepping back to word start if strictly > start
                back = next_start
                while back > start + 1 and _is_ascii_word_char(text[back - 1]):
                    back -= 1
                next_start = back

        while next_start < n and text[next_start].isspace():
            next_start += 1

        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def serialize_brand_doc(doc: BrandKnowledgeDoc, *, include_chunks: bool = False) -> dict[str, Any]:
    raw_chunks = doc.chunks_json or []
    result: dict[str, Any] = {
        "id": doc.id,
        "workspace_id": doc.workspace_id,
        "title": doc.title,
        "doc_type": doc.doc_type,
        "content": doc.content,
        "chunk_count": len(raw_chunks),
        "embedding_dim": len(doc.embedding_json or []),
        "brand_palette": doc.brand_palette_json or {},
        "watermark_text": doc.watermark_text or "",
        "enabled": doc.enabled,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }
    if include_chunks:
        result["chunks"] = [
            {
                "chunk_index": c.get("chunk_index", i),
                "text": c.get("text", ""),
                "char_start": c.get("char_start", 0),
                "char_end": c.get("char_end", 0),
                "embedding_dim": len(c.get("embedding") or []),
            }
            for i, c in enumerate(raw_chunks)
        ]
    return result


async def list_brand_docs(
    db: AsyncSession,
    workspace_id: str,
    *,
    doc_type: str | None = None,
    enabled_only: bool = False,
) -> list[BrandKnowledgeDoc]:
    stmt = select(BrandKnowledgeDoc).where(BrandKnowledgeDoc.workspace_id == workspace_id)
    if doc_type:
        stmt = stmt.where(BrandKnowledgeDoc.doc_type == doc_type)
    if enabled_only:
        stmt = stmt.where(BrandKnowledgeDoc.enabled.is_(True))
    res = await db.execute(stmt.order_by(desc(BrandKnowledgeDoc.created_at)))
    return list(res.scalars().all())


async def create_brand_doc(
    db: AsyncSession,
    workspace_id: str,
    *,
    title: str,
    doc_type: str = "brand_kit",
    content: str = "",
    brand_palette: dict[str, Any] | None = None,
    watermark_text: str = "",
    enabled: bool = True,
) -> BrandKnowledgeDoc:
    chunks = chunk_document_text(content)
    doc_embedding = local_semantic_embedding(f"{title}\n{content[:1500]}", dim=128)
    doc = BrandKnowledgeDoc(
        workspace_id=workspace_id,
        title=title.strip(),
        doc_type=doc_type,
        content=content,
        chunks_json=chunks,
        embedding_json=doc_embedding,
        brand_palette_json=dict(brand_palette or {}),
        watermark_text=(watermark_text or "").strip(),
        enabled=enabled,
    )
    db.add(doc)
    await db.flush()
    return doc


async def update_brand_doc(
    db: AsyncSession,
    workspace_id: str,
    doc_id: str,
    *,
    title: str | None = None,
    doc_type: str | None = None,
    content: str | None = None,
    brand_palette: dict[str, Any] | None = None,
    watermark_text: str | None = None,
    enabled: bool | None = None,
) -> BrandKnowledgeDoc | None:
    doc = await db.get(BrandKnowledgeDoc, doc_id)
    if not doc or doc.workspace_id != workspace_id:
        return None

    reembed = False
    if title is not None:
        doc.title = title.strip()
        reembed = True
    if doc_type is not None:
        doc.doc_type = doc_type
    if content is not None:
        doc.content = content
        doc.chunks_json = chunk_document_text(content)
        reembed = True
    if brand_palette is not None:
        doc.brand_palette_json = dict(brand_palette)
    if watermark_text is not None:
        doc.watermark_text = watermark_text.strip()
    if enabled is not None:
        doc.enabled = enabled

    if reembed:
        doc.embedding_json = local_semantic_embedding(f"{doc.title}\n{(doc.content or '')[:1500]}", dim=128)

    await db.flush()
    return doc


async def delete_brand_doc(db: AsyncSession, workspace_id: str, doc_id: str) -> bool:
    doc = await db.get(BrandKnowledgeDoc, doc_id)
    if not doc or doc.workspace_id != workspace_id:
        return False
    await db.delete(doc)
    await db.flush()
    return True


def _resolve_active_brand_kit(docs: list[BrandKnowledgeDoc]) -> tuple[dict[str, Any], str]:
    """Extract active brand palette and watermark prioritizing enabled brand_kit docs."""
    ordered = sorted(
        docs,
        key=lambda d: (0 if d.doc_type == "brand_kit" else 1),
    )
    palette: dict[str, Any] = {}
    watermark = ""
    for doc in ordered:
        if not palette and doc.brand_palette_json:
            palette = dict(doc.brand_palette_json)
        if not watermark and (doc.watermark_text or "").strip():
            watermark = doc.watermark_text.strip()
        if palette and watermark:
            break
    return palette, watermark


async def retrieve_brand_context(
    db: AsyncSession,
    workspace_id: str,
    query: str,
    *,
    top_k: int = 3,
    doc_type: str | None = None,
) -> dict[str, Any]:
    """Retrieve top-K semantically matching chunks plus active Brand Kit palette & watermark."""
    all_enabled_docs = await list_brand_docs(db, workspace_id, enabled_only=True)
    brand_palette, watermark_text = _resolve_active_brand_kit(all_enabled_docs)

    candidate_docs = [d for d in all_enabled_docs if not doc_type or d.doc_type == doc_type]
    query_vec = local_semantic_embedding(query, dim=128)
    limit = max(1, min(int(top_k), 20))

    scored_chunks: list[dict[str, Any]] = []
    for doc in candidate_docs:
        title_vec = local_semantic_embedding(doc.title, dim=128)
        title_sim = cosine_similarity(query_vec, title_vec)
        chunks = doc.chunks_json or []

        if chunks:
            for i, chunk in enumerate(chunks):
                chunk_text = chunk.get("text", "")
                chunk_vec = chunk.get("embedding") or local_semantic_embedding(chunk_text, dim=128)
                sim = cosine_similarity(query_vec, chunk_vec)
                # Blend chunk semantic similarity with modest title relevance
                combined = round(min(1.0, sim * 0.88 + max(0.0, title_sim) * 0.12), 4)
                scored_chunks.append(
                    {
                        "doc_id": doc.id,
                        "title": doc.title,
                        "doc_type": doc.doc_type,
                        "chunk_index": chunk.get("chunk_index", i),
                        "text": chunk_text,
                        "score": combined,
                        "cosine_similarity": round(sim, 4),
                    }
                )
        elif doc.content:
            doc_vec = doc.embedding_json or local_semantic_embedding(doc.content, dim=128)
            sim = cosine_similarity(query_vec, doc_vec)
            scored_chunks.append(
                {
                    "doc_id": doc.id,
                    "title": doc.title,
                    "doc_type": doc.doc_type,
                    "chunk_index": 0,
                    "text": doc.content[:260],
                    "score": round(sim, 4),
                    "cosine_similarity": round(sim, 4),
                }
            )

    scored_chunks.sort(key=lambda item: (item["score"], item["cosine_similarity"]), reverse=True)
    top_chunks = scored_chunks[:limit]

    prompt_lines: list[str] = []
    if top_chunks:
        prompt_lines.append("[Brand Knowledge Context]")
        for rank, item in enumerate(top_chunks, start=1):
            prompt_lines.append(f"{rank}. ({item['doc_type']} | {item['title']}): {item['text']}")
    if watermark_text:
        prompt_lines.append(f"[Brand Watermark]: {watermark_text}")
    if brand_palette:
        palette_desc = ", ".join(f"{k}={v}" for k, v in brand_palette.items())
        prompt_lines.append(f"[Brand Palette]: {palette_desc}")

    return {
        "query": query,
        "top_k": limit,
        "doc_type": doc_type,
        "total_docs_searched": len(candidate_docs),
        "chunks": top_chunks,
        "brand_palette": brand_palette,
        "watermark_text": watermark_text,
        "prompt_injection": "\n".join(prompt_lines),
    }
