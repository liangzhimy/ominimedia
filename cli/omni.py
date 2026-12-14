#!/usr/bin/env python3
"""OmniMedia Studio v2.0 Unified CLI (`omni`)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import click
import httpx
from rich.console import Console
from rich.table import Table

console = Console()
DEFAULT_SERVER = os.environ.get("OMNI_SERVER_URL", "http://127.0.0.1:8000")


def _resolve_api_key(explicit: str) -> str:
    if explicit:
        return explicit
    if os.environ.get("OMNI_API_KEY"):
        return os.environ["OMNI_API_KEY"]
    key_file = Path(__file__).resolve().parents[1] / "data" / ".bootstrap_api_key"
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip()
    return ""


def _headers(api_key: str) -> dict[str, str]:
    k = _resolve_api_key(api_key)
    return {"X-API-Key": k} if k else {}


@click.group()
@click.option("--server", default=DEFAULT_SERVER, help="OmniMedia Studio control plane URL")
@click.option("--api-key", default="", help="API Key (defaults to OMNI_API_KEY or bootstrap key)")
@click.pass_context
def cli(ctx: click.Context, server: str, api_key: str) -> None:
    ctx.ensure_object(dict)
    ctx.obj["server"] = server.rstrip("/")
    ctx.obj["headers"] = _headers(api_key)


@cli.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Inspect system health, KPIs, and online executor nodes."""
    r = httpx.get(f"{ctx.obj['server']}/api/publish/overview", headers=ctx.obj["headers"], timeout=15.0)
    r.raise_for_status()
    data = r.json()
    tbl = Table(title="OmniMedia Studio v2.0 Status")
    tbl.add_column("Metric")
    tbl.add_column("Value")
    for k, v in data["kpis"].items():
        tbl.add_row(str(k), str(v))
    console.print(tbl)


@cli.command()
@click.argument("url")
@click.option("--title", default="")
@click.option("--region", default="global")
@click.pass_context
def ingest(ctx: click.Context, url: str, title: str, region: str) -> None:
    """Feed any URL or YouTube link into the semantic EventCluster pool."""
    r = httpx.post(
        f"{ctx.obj['server']}/api/sources/universal-feed",
        headers=ctx.obj["headers"],
        json={"url": url, "title": title, "region": region},
        timeout=25.0,
    )
    r.raise_for_status()
    console.print_json(json.dumps(r.json(), ensure_ascii=False))


@cli.command()
@click.option("--cluster-id", default=None)
@click.option("--platforms", default="xiaohongshu,douyin,x_twitter")
@click.option("--theme", default="editorial_warm")
@click.option("--ab/--no-ab", default=False)
@click.pass_context
def produce(ctx: click.Context, cluster_id: str | None, platforms: str, theme: str, ab: bool) -> None:
    """Run DAG concurrent content, card & short video production."""
    r = httpx.post(
        f"{ctx.obj['server']}/api/content/produce",
        headers=ctx.obj["headers"],
        json={
            "cluster_id": cluster_id,
            "platforms": [p.strip() for p in platforms.split(",") if p.strip()],
            "theme": theme,
            "ab_testing": ab,
        },
        timeout=120.0,
    )
    r.raise_for_status()
    console.print_json(json.dumps(r.json(), ensure_ascii=False))


@cli.command("mcp-ping")
@click.pass_context
def mcp_ping(ctx: click.Context) -> None:
    """Verify authenticated MCP JSON-RPC 2.0 tools/list."""
    r = httpx.post(
        f"{ctx.obj['server']}/mcp",
        headers=ctx.obj["headers"],
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        timeout=15.0,
    )
    r.raise_for_status()
    console.print_json(json.dumps(r.json(), ensure_ascii=False))


if __name__ == "__main__":
    cli()
