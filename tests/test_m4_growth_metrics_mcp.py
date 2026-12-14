"""Milestone 4 Tests: Breaking Sprint, A/B Racing, Auto-Engagement, Warmup Discovery, 24h/7d Metrics, Self-Evolving Optimizer + Rollback, MCP JSON-RPC 2.0."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_breaking_sprint_ab_race_and_metrics(client):
    clusters = (await client.get("/api/sources/clusters")).json()
    top_clu = clusters[0]

    # 1. Breaking Sprint fast-lane execution
    r_sprint = await client.post(f"/api/content/breaking-sprint/{top_clu['id']}?auto_publish=true")
    assert r_sprint.status_code == 200
    sprint_data = r_sprint.json()
    assert sprint_data["variants_count"] >= 2
    assert len(sprint_data["jobs"]) >= 1

    # 2. A/B racing evaluation & ViralPattern promotion
    r_ab_prod = await client.post(
        "/api/content/produce",
        json={
            "cluster_id": top_clu["id"],
            "platforms": ["xiaohongshu"],
            "modalities": ["image_cards"],
            "ab_testing": True,
            "ab_variants_count": 3,
        },
    )
    assert r_ab_prod.status_code == 200
    master_id = r_ab_prod.json()["master"]["id"]
    assert len(r_ab_prod.json()["variants"]) == 3

    r_eval = await client.post(f"/api/content/masters/{master_id}/ab-evaluate")
    assert r_eval.status_code == 200
    eval_data = r_eval.json()
    assert eval_data["winner"]["ab_group"] in {"A", "B", "C"}
    assert eval_data["promoted_viral_pattern_id"] is not None

    # 3. 24h and 7d real fetch_metrics() backflow
    r_m24 = await client.post("/api/publish/metrics/collect?horizon=24h")
    assert r_m24.status_code == 200
    assert r_m24.json()["collected"] >= 1

    r_m7d = await client.post("/api/publish/metrics/collect?horizon=7d")
    assert r_m7d.status_code == 200
    assert r_m7d.json()["collected"] >= 1


@pytest.mark.asyncio
async def test_auto_engagement_warmup_discovery_and_self_evolving_rollback(client):
    # 1. Auto-Engagement (benign auto-executed vs complaint flagged for manual approval)
    r_eng = await client.post("/api/pipelines/growth/engagement/run")
    assert r_eng.status_code == 200
    tasks = r_eng.json()["tasks"]
    assert any(t["requires_approval"] is False and t["status"] == "executed" for t in tasks)
    pending_sensitive = next(t for t in tasks if t["requires_approval"] is True and t["status"] == "pending")

    r_app = await client.post(f"/api/pipelines/growth/engagement/{pending_sensitive['id']}/approve")
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "executed"

    # 2. Warmup & Discovery ingests benchmark signals into Signal pool
    r_warm = await client.post("/api/pipelines/growth/warmup/run?keyword=AI多模态")
    assert r_warm.status_code == 200
    assert r_warm.json()["accounts_warmed"] >= 1
    assert len(r_warm.json()["discovered_signal_ids"]) >= 1

    # 3. Self-Evolving Optimizer creates new PromptVersion -> 1-click Rollback restores v1!
    accs = (await client.get("/api/accounts")).json()
    target_acc = accs[0]
    original_prompt = target_acc["persona_prompt"]

    r_opt = await client.post(f"/api/pipelines/growth/optimizer/run?account_id={target_acc['id']}&auto_apply=true")
    assert r_opt.status_code == 200
    assert len(r_opt.json()["prompt_versions"]) == 1

    versions = (await client.get(f"/api/pipelines/growth/prompt-versions?account_id={target_acc['id']}")).json()
    assert len(versions) >= 2
    v1 = next(v for v in versions if v["version_number"] == 1)

    accs_evolved = (await client.get("/api/accounts")).json()
    evolved_prompt = next(a for a in accs_evolved if a["id"] == target_acc["id"])["persona_prompt"]
    assert "自进化迭代" in evolved_prompt

    # Rollback to v1
    r_rb = await client.post(f"/api/pipelines/growth/prompt-versions/{v1['id']}/rollback")
    assert r_rb.status_code == 200
    assert r_rb.json()["version_number"] == 1

    accs_restored = (await client.get("/api/accounts")).json()
    restored_prompt = next(a for a in accs_restored if a["id"] == target_acc["id"])["persona_prompt"]
    assert restored_prompt == original_prompt


@pytest.mark.asyncio
async def test_mcp_jsonrpc_full_protocol(client, api_key):
    headers = {"X-API-Key": api_key}

    r_init = await client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r_init.status_code == 200
    assert r_init.json()["result"]["serverInfo"]["name"] == "omni-media-studio-v2"

    r_call = await client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "omni_list_clusters", "arguments": {"limit": 5}},
        },
    )
    assert r_call.status_code == 200
    assert len(r_call.json()["result"]["structuredContent"]["clusters"]) >= 1

    r_stat = await client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "omni_studio_status", "arguments": {}},
        },
    )
    assert r_stat.status_code == 200
    assert r_stat.json()["result"]["structuredContent"]["accounts"] >= 6
