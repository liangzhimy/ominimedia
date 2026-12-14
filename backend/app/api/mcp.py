"""Standard Model Context Protocol (MCP) JSON-RPC 2.0 Endpoint (POST /mcp) with strict Bearer / X-API-Key auth."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, require_mcp_auth
from ..database import get_db
from ..models import Account, EventCluster, PublishJob
from ..services.content_factory import produce_master_and_variants
from ..services.growth_engine import run_self_evolving_optimizer, trigger_breaking_sprint
from ..services.ingestion import fetch_universal_url

router = APIRouter(tags=["mcp"])

MCP_TOOLS = [
    {
        "name": "omni_list_clusters",
        "description": "List semantic EventClusters with multi-source resonance scores.",
        "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}},
    },
    {
        "name": "omni_ingest_url",
        "description": "Feed a URL/article/YouTube link into the semantic cluster pool.",
        "inputSchema": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "region": {"type": "string", "default": "global"},
            },
        },
    },
    {
        "name": "omni_produce_content",
        "description": "Run DAG concurrent content + 3:4 card + short video generation from a cluster.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cluster_id": {"type": "string"},
                "platforms": {"type": "array", "items": {"type": "string"}},
                "target_language": {"type": "string", "default": "zh"},
                "theme": {"type": "string", "default": "editorial_warm"},
            },
        },
    },
    {
        "name": "omni_trigger_breaking_sprint",
        "description": "Trigger Breaking Sprint fast-lane DAG production & publish for a high-resonance cluster.",
        "inputSchema": {
            "type": "object",
            "required": ["cluster_id"],
            "properties": {"cluster_id": {"type": "string"}, "auto_publish": {"type": "boolean", "default": True}},
        },
    },
    {
        "name": "omni_run_optimizer",
        "description": "Run Self-Evolving Optimizer to analyze metrics and evolve prompts/source weights.",
        "inputSchema": {"type": "object", "properties": {"auto_apply": {"type": "boolean", "default": True}}},
    },
    {
        "name": "omni_studio_status",
        "description": "Get accounts & recent publish job summary for the current workspace.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


@router.post("/mcp")
async def mcp_jsonrpc(
    body: dict[str, Any],
    request: Request,
    auth: AuthContext = Depends(require_mcp_auth),
    db: AsyncSession = Depends(get_db),
):
    rpc_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "omni-media-studio-v2", "version": "2.0.0"},
                "capabilities": {"tools": {}},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            data = await _dispatch_mcp_tool(db, auth, tool_name, args, str(request.base_url).rstrip("/"))
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "content": [{"type": "text", "text": __import__("json").dumps(data, ensure_ascii=False)}],
                    "structuredContent": data,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {"code": -32000, "message": str(exc)},
            }

    return {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


async def _dispatch_mcp_tool(
    db: AsyncSession,
    auth: AuthContext,
    tool_name: str,
    args: dict[str, Any],
    base_url: str,
) -> dict[str, Any]:
    ws = auth.workspace_id
    if tool_name == "omni_list_clusters":
        limit = int(args.get("limit", 10))
        res = await db.execute(
            select(EventCluster)
            .where(EventCluster.workspace_id == ws)
            .order_by(desc(EventCluster.resonance_score))
            .limit(limit)
        )
        return {
            "clusters": [
                {
                    "id": c.id,
                    "title": c.canonical_title,
                    "resonance_score": c.resonance_score,
                    "signal_count": c.signal_count,
                }
                for c in res.scalars().all()
            ]
        }

    if tool_name == "omni_ingest_url":
        sig, clu, is_new = await fetch_universal_url(
            db,
            ws,
            url=args["url"],
            title=args.get("title", ""),
            content=args.get("content", ""),
            region=args.get("region", "global"),
        )
        return {"is_new": is_new, "signal_id": sig.id, "cluster_id": clu.id, "resonance_score": clu.resonance_score}

    if tool_name == "omni_produce_content":
        res = await produce_master_and_variants(
            db,
            ws,
            cluster_id=args.get("cluster_id"),
            platforms=args.get("platforms") or ["xiaohongshu", "x_twitter"],
            target_language=args.get("target_language", "zh"),
            modalities=["image_cards", "thread"],
            theme=args.get("theme", "editorial_warm"),
        )
        return {
            "master_id": res["master"].id,
            "variants": [{"id": v.id, "platform": v.platform, "quality_score": v.quality_score} for v in res["variants"]],
            "dag_metrics": res["dag_metrics"],
        }

    if tool_name == "omni_trigger_breaking_sprint":
        return await trigger_breaking_sprint(
            db, ws, args["cluster_id"], auto_publish=bool(args.get("auto_publish", True)), base_url=base_url
        )

    if tool_name == "omni_run_optimizer":
        return await run_self_evolving_optimizer(db, ws, auto_apply=bool(args.get("auto_apply", True)))

    if tool_name == "omni_studio_status":
        accs = (await db.execute(select(Account).where(Account.workspace_id == ws))).scalars().all()
        jobs = (
            await db.execute(
                select(PublishJob).where(PublishJob.workspace_id == ws).order_by(desc(PublishJob.created_at)).limit(10)
            )
        ).scalars().all()
        return {
            "workspace_id": ws,
            "accounts": len(accs),
            "recent_jobs": [{"id": j.id, "platform": j.platform, "status": j.status} for j in jobs],
        }

    raise ValueError(f"Unknown MCP tool: {tool_name}")
