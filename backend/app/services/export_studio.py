"""OmniMedia Studio v4.0 Delivery ZIP Asset Export Studio, SRT Subtitle Generator & Secret-Free Workspace Snapshot."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.storage import get_storage
from ..models import (
    Account,
    BrandKnowledgeDoc,
    CompetitorAccount,
    ComplianceRule,
    ContentVariant,
    CreativeTemplate,
    MasterContent,
    Pipeline,
    Source,
    Workspace,
    utcnow,
)

_SENSITIVE_KEY_TOKENS = (
    "password",
    "secret",
    "token",
    "credential",
    "key_hash",
    "api_key",
    "apikey",
    "private_key",
    "encrypted",
    "cookie",
    "authorization",
)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _safe_slug(text: str, fallback: str = "item", max_len: int = 40) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (text or "").strip()).strip("_").lower()
    if not cleaned:
        cleaned = fallback
    return cleaned[:max_len]


def _safe_filename(name: str, fallback: str = "asset.bin") -> str:
    base = Path((name or "").replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or fallback


def _escape_md_cell(value: Any) -> str:
    return str(value or "").replace("\r\n", " ").replace("\n", " ").replace("|", "\\|").strip()


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours = total_ms // 3_600_000
    minutes = (total_ms % 3_600_000) // 60_000
    secs = (total_ms % 60_000) // 1000
    ms = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _extract_scene_caption(scene: dict[str, Any]) -> str:
    narration = str(scene.get("narration") or "").strip()
    if narration:
        return re.sub(r"\s+", " ", narration)

    headline = str(scene.get("headline") or "").strip()
    subline = str(scene.get("subline") or "").strip()
    if headline and subline:
        return f"{headline}\n{subline}"
    if headline:
        return headline

    text = str(scene.get("text") or "").strip()
    if text:
        return re.sub(r"\s+", " ", text)

    points = scene.get("points")
    if isinstance(points, list):
        joined = " · ".join(str(p).strip() for p in points if str(p).strip())
        if joined:
            return joined

    return ""


def generate_srt_from_scenes(
    scenes: list[dict[str, Any]] | None,
    default_duration: float = 3.0,
    fallback_title: str = "",
) -> str:
    """Convert script_scenes_json into standards-compliant .srt subtitles."""
    base_dur = max(0.5, float(default_duration or 3.0))
    blocks: list[str] = []
    t_cursor = 0.15
    cue_index = 1

    for raw_scene in scenes or []:
        if not isinstance(raw_scene, dict):
            continue
        caption = _extract_scene_caption(raw_scene)
        if not caption:
            continue
        try:
            dur = float(raw_scene.get("duration") or base_dur)
        except (TypeError, ValueError):
            dur = base_dur
        dur = max(0.5, dur)

        start_ts = _format_srt_timestamp(t_cursor)
        end_ts = _format_srt_timestamp(t_cursor + dur)
        blocks.append(f"{cue_index}\n{start_ts} --> {end_ts}\n{caption}")
        cue_index += 1
        t_cursor += dur + 0.15

    if not blocks:
        fallback_caption = (fallback_title or "").strip() or "OmniMedia Studio Subtitle"
        start_ts = _format_srt_timestamp(0.15)
        end_ts = _format_srt_timestamp(0.15 + base_dur)
        blocks.append(f"1\n{start_ts} --> {end_ts}\n{fallback_caption}")

    return "\n\n".join(blocks) + "\n"


def _summarize_compliance(report: dict[str, Any] | None) -> str:
    if not isinstance(report, dict) or not report:
        return "not_scanned"
    status = str(report.get("status") or "").strip()
    passed = report.get("passed")
    issues = report.get("issues") or report.get("hits") or []
    issue_count = len(issues) if isinstance(issues, list) else int(report.get("issue_count") or 0)
    if status:
        return f"{status} ({issue_count} issues)" if issue_count else status
    if passed is True:
        return "passed (0 issues)" if issue_count == 0 else f"passed ({issue_count} notes)"
    if passed is False:
        return f"blocked ({issue_count} issues)"
    return f"reviewed ({issue_count} issues)"


def _format_hashtags(hashtags: list[Any] | None) -> str:
    formatted: list[str] = []
    for raw in hashtags or []:
        tag = str(raw or "").strip()
        if not tag:
            continue
        formatted.append(tag if tag.startswith("#") else f"#{tag}")
    return " ".join(formatted)


def build_variant_markdown(variant: ContentVariant) -> str:
    """Create a clean, ready-to-paste publish sheet Markdown for a ContentVariant."""
    compliance_summary = _summarize_compliance(variant.compliance_report_json)
    cost_usd = float(variant.cost_usd or 0.0)
    quality = float(variant.quality_score or 0.0)
    hashtags_line = _format_hashtags(variant.hashtags_json)

    lines: list[str] = [
        f"# {variant.title}",
        "",
        "## 发布概览 / Publish Summary",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Variant ID | `{variant.id}` |",
        f"| Platform | `{variant.platform}` |",
        f"| Modality | `{variant.modality}` |",
        f"| Language | `{variant.target_language}` |",
        f"| A/B Group | `{variant.ab_group}` ({variant.ab_hook_style}) |",
        f"| Visual Theme | `{variant.theme}` |",
        f"| Status | `{variant.status}` |",
        f"| Quality Score | `{quality:.1f}` |",
        f"| Compliance | `{compliance_summary}` |",
        f"| Production Cost (USD) | `${cost_usd:.4f}` |",
        "",
        "## 正文 / Ready-to-Paste Copy",
        "",
        (variant.body or "").strip() or "_(No body text)_",
        "",
    ]

    if hashtags_line:
        lines.extend(
            [
                "## 话题标签 / Hashtags",
                "",
                hashtags_line,
                "",
            ]
        )

    scenes = variant.script_scenes_json or []
    if scenes:
        lines.extend(
            [
                "## 分镜脚本 / Storyboard",
                "",
                "| # | Headline | Narration / Subtitles | Key Points | Duration (s) | Motion |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for idx, sc in enumerate(scenes, start=1):
            if not isinstance(sc, dict):
                continue
            headline = _escape_md_cell(sc.get("headline") or f"Scene {idx}")
            narration = _escape_md_cell(sc.get("narration") or sc.get("subline") or "")
            pts = sc.get("points") if isinstance(sc.get("points"), list) else []
            points_str = _escape_md_cell(" ; ".join(str(p) for p in pts if str(p).strip()))
            dur = sc.get("duration", 3.0)
            motion = _escape_md_cell(sc.get("motion") or "zoom_in")
            lines.append(f"| {idx} | {headline} | {narration} | {points_str} | {dur} | {motion} |")
        lines.append("")

    assets = variant.media_assets_json or []
    if assets:
        lines.extend(
            [
                "## 媒体资产 / Media Assets",
                "",
            ]
        )
        for idx, asset in enumerate(assets, start=1):
            if not isinstance(asset, dict):
                continue
            kind = asset.get("kind", "media")
            fname = asset.get("filename") or Path(str(asset.get("storage_key") or asset.get("local_path") or f"asset_{idx}")).name
            dims = ""
            if asset.get("width") and asset.get("height"):
                dims = f" ({asset['width']}x{asset['height']})"
            elif asset.get("duration"):
                dims = f" ({asset['duration']}s)"
            lines.append(f"- `{idx:02d}` [{kind}] `{fname}`{dims}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_master_markdown(master: MasterContent, variants: list[ContentVariant]) -> str:
    lines: list[str] = [
        f"# {master.title}",
        "",
        "## 母稿元信息 / Master Metadata",
        "",
        f"- **Master ID**: `{master.id}`",
        f"- **Language**: `{master.language}`",
        f"- **Status**: `{master.status}`",
        f"- **Quality Score**: `{float(master.quality_score or 0.0):.1f}`",
        f"- **Breaking Sprint**: `{'yes' if master.breaking_sprint else 'no'}`",
        f"- **Variants**: `{len(variants)}`",
        "",
    ]
    if (master.thesis or "").strip():
        lines.extend(["## 核心论点 / Thesis", "", master.thesis.strip(), ""])

    lines.extend(
        [
            "## 母稿正文 / Master Draft",
            "",
            (master.body_markdown or "").strip() or "_(No master markdown body)_",
            "",
        ]
    )

    evidence = master.evidence_pack_json or []
    if evidence:
        lines.extend(["## 证据包 / Evidence Pack", ""])
        for idx, item in enumerate(evidence, start=1):
            if isinstance(item, dict):
                title = item.get("title") or item.get("source") or f"Evidence {idx}"
                url = item.get("url") or ""
                lines.append(f"- {title}" + (f" ({url})" if url else ""))
            else:
                lines.append(f"- {item}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_publish_guide(
    title: str,
    variant_entries: list[dict[str, Any]],
    *,
    is_master_bundle: bool = True,
) -> str:
    header = "Master Multi-Platform Delivery Bundle" if is_master_bundle else "Single-Variant Delivery Bundle"
    lines: list[str] = [
        f"# OmniMedia Studio Delivery Guide — {title}",
        "",
        f"> Package Type: **{header}**  ",
        f"> Exported At (UTC): `{utcnow().isoformat()}`",
        "",
        "## 发布前检查清单 / Pre-Publish Checklist",
        "",
        "1. 核对 `manifest.json` 中的各文件 SHA-256 校验值与合规体检状态（`compliance_status`）。",
        "2. 打开对应平台目录中的 `copy.md`（或富文本 `copy.html`），复制标题、正文与话题标签。",
        "3. 如包含短视频或口播素材，请将 `subtitles.srt` 直接导入剪映 / Premiere / 平台字幕轨。",
        "4. 上传 `media/` 目录内已生成的 2x DPR 图卡、信息图或 MP4 成片文件。",
        "5. 确认账号发布间隔 >= 35 分钟，避免同账号短时高频风控。",
        "",
        "## 包含内容 / Included Variants",
        "",
        "| # | Platform | Modality | A/B | Folder | Media Files | Compliance |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for idx, entry in enumerate(variant_entries, start=1):
        lines.append(
            f"| {idx} | `{entry['platform']}` | `{entry['modality']}` | `{entry['ab_group']}` "
            f"| `{entry['folder']}` | `{entry['media_count']}` | `{entry['compliance_status']}` |"
        )
    lines.append("")
    return "\n".join(lines)


def _resolve_media_path(asset: dict[str, Any]) -> tuple[Path | None, str]:
    """Resolve an existing media file on disk via local_path or StorageBackend."""
    local_raw = str(asset.get("local_path") or "").strip()
    storage_key = str(asset.get("storage_key") or "").strip()
    preferred_name = str(asset.get("filename") or "").strip()

    if local_raw:
        lp = Path(local_raw)
        if lp.is_file():
            return lp, _safe_filename(preferred_name or lp.name)

    if storage_key:
        storage = get_storage()
        get_path_fn = getattr(storage, "get_path", None) or getattr(storage, "get_local_path", None)
        if callable(get_path_fn):
            try:
                sp = Path(get_path_fn(storage_key))
                if sp.is_file():
                    return sp, _safe_filename(preferred_name or sp.name or storage_key.split("/")[-1])
            except (ValueError, OSError):
                pass

    return None, _safe_filename(preferred_name or storage_key.split("/")[-1] or "asset.bin")


def _write_zip_entry(
    zf: zipfile.ZipFile,
    inventory: list[dict[str, Any]],
    arcname: str,
    data: bytes,
    *,
    kind: str,
    variant_id: str | None = None,
) -> None:
    zf.writestr(arcname, data)
    inventory.append(
        {
            "path": arcname,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "kind": kind,
            "variant_id": variant_id,
        }
    )


def _pack_variant_files(
    zf: zipfile.ZipFile,
    inventory: list[dict[str, Any]],
    variant: ContentVariant,
    prefix: str,
    *,
    always_include_srt: bool = False,
) -> dict[str, Any]:
    """Pack a single variant's markdown, optional HTML, subtitles, and media assets into the ZIP."""
    # copy.md
    copy_md = build_variant_markdown(variant).encode("utf-8")
    _write_zip_entry(zf, inventory, f"{prefix}copy.md", copy_md, kind="markdown", variant_id=variant.id)

    # copy.html (if present)
    if (variant.html_body or "").strip():
        _write_zip_entry(
            zf,
            inventory,
            f"{prefix}copy.html",
            variant.html_body.encode("utf-8"),
            kind="html",
            variant_id=variant.id,
        )

    # subtitles.srt (when scenes present, or forced for single-variant delivery bundle)
    if variant.script_scenes_json or always_include_srt:
        srt_text = generate_srt_from_scenes(
            variant.script_scenes_json or [],
            fallback_title=variant.title,
        )
        _write_zip_entry(
            zf,
            inventory,
            f"{prefix}subtitles.srt",
            srt_text.encode("utf-8"),
            kind="subtitles",
            variant_id=variant.id,
        )

    # Media files on disk
    used_names: set[str] = set()
    bundled_media: list[str] = []
    for idx, asset in enumerate(variant.media_assets_json or [], start=1):
        if not isinstance(asset, dict):
            continue
        file_path, fname = _resolve_media_path(asset)
        if file_path is None:
            continue
        stem = Path(fname).stem
        suffix = Path(fname).suffix
        candidate = fname
        counter = 2
        while candidate in used_names:
            candidate = f"{stem}_{counter}{suffix}"
            counter += 1
        used_names.add(candidate)

        raw_bytes = file_path.read_bytes()
        arcname = f"{prefix}media/{candidate}"
        _write_zip_entry(
            zf,
            inventory,
            arcname,
            raw_bytes,
            kind=str(asset.get("kind") or "media"),
            variant_id=variant.id,
        )
        bundled_media.append(arcname)

    return {
        "id": variant.id,
        "folder": prefix or "./",
        "platform": variant.platform,
        "modality": variant.modality,
        "target_language": variant.target_language,
        "ab_group": variant.ab_group,
        "ab_hook_style": variant.ab_hook_style,
        "title": variant.title,
        "status": variant.status,
        "quality_score": float(variant.quality_score or 0.0),
        "compliance_status": _summarize_compliance(variant.compliance_report_json),
        "compliance_report": variant.compliance_report_json or {},
        "cost_usd": round(float(variant.cost_usd or 0.0), 6),
        "hashtags": list(variant.hashtags_json or []),
        "media_count": len(bundled_media),
        "media_files": bundled_media,
    }


async def build_master_zip_bundle(
    db: AsyncSession,
    workspace_id: str,
    master_id: str,
) -> tuple[bytes, str]:
    """Build a complete ZIP_DEFLATED delivery bundle for a MasterContent and all its ContentVariants."""
    master = await db.get(MasterContent, master_id)
    if not master or master.workspace_id != workspace_id:
        raise LookupError("MasterContent not found")

    res = await db.execute(
        select(ContentVariant)
        .where(
            ContentVariant.workspace_id == workspace_id,
            ContentVariant.master_id == master.id,
        )
        .order_by(asc(ContentVariant.created_at), asc(ContentVariant.id))
    )
    variants = list(res.scalars().all())

    buf = io.BytesIO()
    inventory: list[dict[str, Any]] = []
    variant_summaries: list[dict[str, Any]] = []

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        master_md = _build_master_markdown(master, variants).encode("utf-8")
        _write_zip_entry(zf, inventory, "master/master.md", master_md, kind="master_markdown")

        for idx, variant in enumerate(variants, start=1):
            plat_slug = _safe_slug(variant.platform, fallback="platform", max_len=24)
            ab_slug = _safe_slug(variant.ab_group or "A", fallback="a", max_len=8)
            folder = f"variants/{idx:02d}_{plat_slug}_{ab_slug}/"
            summary = _pack_variant_files(zf, inventory, variant, folder, always_include_srt=False)
            variant_summaries.append(summary)

        guide_md = _build_publish_guide(master.title, variant_summaries, is_master_bundle=True).encode("utf-8")
        _write_zip_entry(zf, inventory, "README_PUBLISH_GUIDE.md", guide_md, kind="guide")

        total_cost = round(sum(v["cost_usd"] for v in variant_summaries), 6)
        media_total = sum(v["media_count"] for v in variant_summaries)
        manifest = {
            "schema_version": "4.0",
            "bundle_type": "master",
            "exported_at": utcnow().isoformat(),
            "workspace_id": workspace_id,
            "master": {
                "id": master.id,
                "title": master.title,
                "thesis": master.thesis,
                "language": master.language,
                "status": master.status,
                "quality_score": float(master.quality_score or 0.0),
                "breaking_sprint": bool(master.breaking_sprint),
                "created_at": _iso(master.created_at),
            },
            "summary": {
                "variant_count": len(variant_summaries),
                "media_files_included": media_total,
                "total_cost_usd": total_cost,
                "total_files": len(inventory) + 1,
            },
            "variants": variant_summaries,
            "files": inventory,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

    filename = f"omnimedia_master_{_safe_slug(master.id, 'master', 24)}.zip"
    return buf.getvalue(), filename


async def build_variant_zip_bundle(
    db: AsyncSession,
    workspace_id: str,
    variant_id: str,
) -> tuple[bytes, str]:
    """Build a single-variant delivery ZIP bundle with manifest, copy, SRT subtitles, and media assets."""
    variant = await db.get(ContentVariant, variant_id)
    if not variant or variant.workspace_id != workspace_id:
        raise LookupError("ContentVariant not found")

    master = await db.get(MasterContent, variant.master_id) if variant.master_id else None
    if master and master.workspace_id != workspace_id:
        master = None

    buf = io.BytesIO()
    inventory: list[dict[str, Any]] = []

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        summary = _pack_variant_files(zf, inventory, variant, "", always_include_srt=True)
        guide_md = _build_publish_guide(variant.title, [summary], is_master_bundle=False).encode("utf-8")
        _write_zip_entry(zf, inventory, "README_PUBLISH_GUIDE.md", guide_md, kind="guide", variant_id=variant.id)

        manifest = {
            "schema_version": "4.0",
            "bundle_type": "variant",
            "exported_at": utcnow().isoformat(),
            "workspace_id": workspace_id,
            "master": (
                {
                    "id": master.id,
                    "title": master.title,
                    "language": master.language,
                    "status": master.status,
                }
                if master
                else None
            ),
            "variant": summary,
            "summary": {
                "media_files_included": summary["media_count"],
                "cost_usd": summary["cost_usd"],
                "total_files": len(inventory) + 1,
            },
            "files": inventory,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

    filename = f"omnimedia_variant_{_safe_slug(variant.platform, 'var', 16)}_{_safe_slug(variant.id, 'id', 24)}.zip"
    return buf.getvalue(), filename


def _redact_url_userinfo(raw_url: str) -> str:
    val = (raw_url or "").strip()
    if not val:
        return ""
    try:
        parts = urlsplit(val)
        if parts.username or parts.password:
            host = parts.hostname or ""
            if parts.port:
                host = f"{host}:{parts.port}"
            return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))
    except Exception:
        return ""
    return val


def _sanitize_nested(obj: Any) -> Any:
    """Recursively strip any sensitive keys from arbitrary JSON blobs before snapshot export."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            k_lower = str(k).lower()
            if any(tok in k_lower for tok in _SENSITIVE_KEY_TOKENS):
                continue
            cleaned[k] = _sanitize_nested(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_nested(item) for item in obj]
    return obj


async def build_workspace_snapshot(
    db: AsyncSession,
    workspace_id: str,
) -> dict[str, Any]:
    """Export a structured, secret-free JSON backup of workspace configuration and entities."""
    workspace = await db.get(Workspace, workspace_id)
    if not workspace:
        raise LookupError("Workspace not found")

    sources = list(
        (
            await db.execute(
                select(Source).where(Source.workspace_id == workspace_id).order_by(asc(Source.created_at))
            )
        )
        .scalars()
        .all()
    )
    brand_docs = list(
        (
            await db.execute(
                select(BrandKnowledgeDoc)
                .where(BrandKnowledgeDoc.workspace_id == workspace_id)
                .order_by(asc(BrandKnowledgeDoc.created_at))
            )
        )
        .scalars()
        .all()
    )
    compliance_rules = list(
        (
            await db.execute(
                select(ComplianceRule)
                .where(ComplianceRule.workspace_id == workspace_id)
                .order_by(asc(ComplianceRule.created_at))
            )
        )
        .scalars()
        .all()
    )
    templates = list(
        (
            await db.execute(
                select(CreativeTemplate)
                .where(CreativeTemplate.workspace_id == workspace_id)
                .order_by(asc(CreativeTemplate.created_at))
            )
        )
        .scalars()
        .all()
    )
    competitors = list(
        (
            await db.execute(
                select(CompetitorAccount)
                .where(CompetitorAccount.workspace_id == workspace_id)
                .order_by(asc(CompetitorAccount.created_at))
            )
        )
        .scalars()
        .all()
    )
    pipelines = list(
        (
            await db.execute(
                select(Pipeline).where(Pipeline.workspace_id == workspace_id).order_by(asc(Pipeline.created_at))
            )
        )
        .scalars()
        .all()
    )
    accounts = list(
        (
            await db.execute(
                select(Account).where(Account.workspace_id == workspace_id).order_by(asc(Account.created_at))
            )
        )
        .scalars()
        .all()
    )

    snapshot: dict[str, Any] = {
        "schema_version": "4.0",
        "exported_at": utcnow().isoformat(),
        "sanitized": True,
        "workspace": {
            "id": workspace.id,
            "name": workspace.name,
            "slug": workspace.slug,
            "plan": workspace.plan,
            "created_at": _iso(workspace.created_at),
        },
        "counts": {
            "sources": len(sources),
            "brand_knowledge_docs": len(brand_docs),
            "compliance_rules": len(compliance_rules),
            "creative_templates": len(templates),
            "competitor_accounts": len(competitors),
            "pipelines": len(pipelines),
            "accounts": len(accounts),
        },
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "region": s.region,
                "source_type": s.source_type,
                "url": _redact_url_userinfo(s.url),
                "language": s.language,
                "niche": s.niche,
                "poll_interval_minutes": s.poll_interval_minutes,
                "weight": float(s.weight or 1.0),
                "enabled": bool(s.enabled),
                "config": _sanitize_nested(s.config_json or {}),
                "last_polled_at": _iso(s.last_polled_at),
                "created_at": _iso(s.created_at),
            }
            for s in sources
        ],
        "brand_knowledge_docs": [
            {
                "id": d.id,
                "title": d.title,
                "doc_type": d.doc_type,
                "content": d.content,
                "brand_palette": dict(d.brand_palette_json or {}),
                "watermark_text": d.watermark_text,
                "enabled": bool(d.enabled),
                "created_at": _iso(d.created_at),
            }
            for d in brand_docs
        ],
        "compliance_rules": [
            {
                "id": r.id,
                "platform": r.platform,
                "category": r.category,
                "pattern": r.pattern,
                "severity": r.severity,
                "replacement_hint": r.replacement_hint,
                "enabled": bool(r.enabled),
                "created_at": _iso(r.created_at),
            }
            for r in compliance_rules
        ],
        "creative_templates": [
            {
                "id": t.id,
                "name": t.name,
                "category": t.category,
                "platform": t.platform,
                "modality": t.modality,
                "theme": t.theme,
                "hook_formula": t.hook_formula,
                "structure": _sanitize_nested(t.structure_json or {}),
                "prompt_template": t.prompt_template,
                "sample_metrics": dict(t.sample_metrics_json or {}),
                "is_builtin": bool(t.is_builtin),
                "usage_count": int(t.usage_count or 0),
                "created_at": _iso(t.created_at),
            }
            for t in templates
        ],
        "competitor_accounts": [
            {
                "id": c.id,
                "platform": c.platform,
                "handle": c.handle,
                "display_name": c.display_name,
                "niche": c.niche,
                "avg_engagement_rate": float(c.avg_engagement_rate or 0.0),
                "enabled": bool(c.enabled),
                "last_scanned_at": _iso(c.last_scanned_at),
                "created_at": _iso(c.created_at),
            }
            for c in competitors
        ],
        "pipelines": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "source_ids": list(p.source_ids_json or []),
                "target_account_ids": list(p.target_account_ids_json or []),
                "target_languages": list(p.target_languages_json or []),
                "modalities": list(p.modalities_json or []),
                "schedule_cron": p.schedule_cron,
                "breaking_sprint_enabled": bool(p.breaking_sprint_enabled),
                "ab_testing_enabled": bool(p.ab_testing_enabled),
                "ab_variants_count": int(p.ab_variants_count or 2),
                "quality_threshold": int(p.quality_threshold or 85),
                "theme": p.theme,
                "enabled": bool(p.enabled),
                "last_run_at": _iso(p.last_run_at),
                "created_at": _iso(p.created_at),
            }
            for p in pipelines
        ],
        "accounts": [
            {
                "id": a.id,
                "platform": a.platform,
                "region": a.region,
                "handle": a.handle,
                "display_name": a.display_name,
                "driver_chain": list(a.driver_chain_json or []),
                "publish_mode": a.publish_mode,
                "daily_limit": int(a.daily_limit or 10),
                "published_today": int(a.published_today or 0),
                "session_status": a.session_status,
                "session_expires_at": _iso(a.session_expires_at),
                "proxy_url": _redact_url_userinfo(a.proxy_url),
                "cdp_endpoint": _redact_url_userinfo(a.cdp_endpoint),
                "adb_device_id": a.adb_device_id,
                "chrome_profile": a.chrome_profile,
                "persona_prompt": a.persona_prompt,
                "auto_engage_enabled": bool(a.auto_engage_enabled),
                "warmup_enabled": bool(a.warmup_enabled),
                "risk_locked": bool(a.risk_locked),
                "last_checked_at": _iso(a.last_checked_at),
                "created_at": _iso(a.created_at),
            }
            for a in accounts
        ],
    }
    return snapshot
