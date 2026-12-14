"""OmniMedia Studio v3.0 Tests: Brand RAG, Competitor Radar, Compliance Guard & Account Fingerprint Health."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.app.database import get_session_factory
from backend.app.models import BrandKnowledgeDoc, CompetitorPost, EventCluster, ViralPattern
from backend.app.services.brand_rag import chunk_document_text
from backend.app.services.compliance_guard import ensure_default_compliance_rules


@pytest_asyncio.fixture
async def v3_client(test_env):
    from backend.app.api.brand_intel import router as brand_intel_router

    app = test_env["app"]
    mounted_paths = {getattr(r, "path", "") for r in app.routes}
    if "/api/v3/brand/docs" not in mounted_paths:
        app.include_router(brand_intel_router)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


def test_brand_chunker_preserves_ascii_words_and_embeddings():
    words = [f"OmniArchitectureToken{i:02d}" for i in range(45)]
    content = " ".join(words)
    chunks = chunk_document_text(content, chunk_size=260, overlap=40)

    assert len(chunks) >= 3
    for idx, ch in enumerate(chunks):
        assert ch["chunk_index"] == idx
        assert len(ch["embedding"]) == 128
        assert ch["text"]
        # Ensure no ASCII word was split at the start or end of any chunk
        first_token = ch["text"].split()[0]
        last_token = ch["text"].split()[-1]
        assert first_token in words
        assert last_token in words


@pytest.mark.asyncio
async def test_brand_rag_crud_and_semantic_search(v3_client, api_key):
    headers = {"X-API-Key": api_key}

    # 1. Create Brand Kit doc with palette + watermark + long content
    brand_kit_content = (
        "OmniMedia Studio flagship brand voice emphasizes engineering rigor, verifiable benchmarks, "
        "and calm editorial authority without hype. Always cite primary data sources and architecture diagrams. "
        "Our multi-platform workflow automates Xiaohongshu 3:4 cards, Douyin short scripts, and WeChat deep essays "
        "with deterministic compliance checks and zero hallucinated metrics. "
        "Color palette uses warm editorial ivory paper with vermilion accents and deep ink typography."
    )
    r_kit = await v3_client.post(
        "/api/v3/brand/docs",
        headers=headers,
        json={
            "title": "OmniMedia Editorial Brand Kit",
            "doc_type": "brand_kit",
            "content": brand_kit_content,
            "brand_palette": {"primary": "#C94A2F", "background": "#FAF6F0", "ink": "#1C1917"},
            "watermark_text": "@OmniMediaStudio",
            "enabled": True,
        },
    )
    assert r_kit.status_code == 200
    kit_doc = r_kit.json()
    assert kit_doc["chunk_count"] >= 2
    assert kit_doc["embedding_dim"] == 128
    assert kit_doc["watermark_text"] == "@OmniMediaStudio"
    assert kit_doc["brand_palette"]["primary"] == "#C94A2F"

    # Verify DB stores 128-dim embeddings on doc and every chunk
    factory = get_session_factory()
    async with factory() as db:
        db_doc = await db.get(BrandKnowledgeDoc, kit_doc["id"])
        assert db_doc is not None
        assert len(db_doc.embedding_json) == 128
        assert len(db_doc.chunks_json) >= 2
        assert all(len(c["embedding"]) == 128 for c in db_doc.chunks_json)

    # 2. Create a product_sheet doc on a distinct topic
    r_prod = await v3_client.post(
        "/api/v3/brand/docs",
        headers=headers,
        json={
            "title": "Quantum Espresso Grinder Spec Sheet",
            "doc_type": "product_sheet",
            "content": (
                "The Quantum Burr Grinder uses 64mm DLC-coated flat titanium burrs running at 1400 RPM "
                "with zero-retention ionizer chute, stepless micrometer dial, and 0.1g integrated load cell."
            ),
            "enabled": True,
        },
    )
    assert r_prod.status_code == 200
    prod_doc = r_prod.json()

    # 3. List docs with optional doc_type filter
    r_list = await v3_client.get("/api/v3/brand/docs", headers=headers)
    assert r_list.status_code == 200
    ids = {d["id"] for d in r_list.json()}
    assert kit_doc["id"] in ids and prod_doc["id"] in ids

    r_list_prod = await v3_client.get("/api/v3/brand/docs?doc_type=product_sheet", headers=headers)
    assert r_list_prod.status_code == 200
    assert all(d["doc_type"] == "product_sheet" for d in r_list_prod.json())

    # 4. Semantic search ranks relevant product_sheet chunk #1 while returning active Brand Kit metadata
    r_search = await v3_client.post(
        "/api/v3/brand/search",
        headers=headers,
        json={"query": "64mm flat titanium burrs stepless micrometer grinder", "top_k": 3},
    )
    assert r_search.status_code == 200
    sr = r_search.json()
    assert len(sr["chunks"]) >= 1
    assert sr["chunks"][0]["doc_id"] == prod_doc["id"]
    scores = [c["score"] for c in sr["chunks"]]
    assert scores == sorted(scores, reverse=True)
    assert sr["watermark_text"] == "@OmniMediaStudio"
    assert sr["brand_palette"]["primary"] == "#C94A2F"
    assert "@OmniMediaStudio" in sr["prompt_injection"]

    # 5. Update doc (re-chunk & re-embed) and delete
    r_patch = await v3_client.patch(
        f"/api/v3/brand/docs/{prod_doc['id']}",
        headers=headers,
        json={
            "title": "Quantum Espresso Grinder v2 Spec",
            "content": "Updated 83mm ceramic burr system with quiet brushless motor and Bluetooth scale sync.",
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["title"] == "Quantum Espresso Grinder v2 Spec"
    assert "83mm ceramic" in r_patch.json()["chunks"][0]["text"]

    r_del = await v3_client.delete(f"/api/v3/brand/docs/{prod_doc['id']}", headers=headers)
    assert r_del.status_code == 200 and r_del.json()["ok"] is True

    r_del_404 = await v3_client.delete(f"/api/v3/brand/docs/{prod_doc['id']}", headers=headers)
    assert r_del_404.status_code == 404


@pytest.mark.asyncio
async def test_competitor_radar_scan_deconstruct_promote_and_cluster(v3_client, api_key):
    headers = {"X-API-Key": api_key}

    # 1. Create CompetitorAccount
    r_comp = await v3_client.post(
        "/api/v3/competitors",
        headers=headers,
        json={
            "platform": "xiaohongshu",
            "handle": "@rival_ai_ops",
            "display_name": "竞品 AI 效能研究所",
            "niche": "ai_tech",
            "avg_engagement_rate": 0.05,
        },
    )
    assert r_comp.status_code == 200
    comp = r_comp.json()
    comp_id = comp["id"]
    assert comp["last_scanned_at"] is None

    # 2. Scan with empty posts -> generates 4 realistic niche posts with >=1 outlier (>=3x)
    r_scan_auto = await v3_client.post(f"/api/v3/competitors/{comp_id}/scan", headers=headers, json={})
    assert r_scan_auto.status_code == 200
    scan_auto = r_scan_auto.json()
    assert scan_auto["scanned_count"] == 4
    assert scan_auto["outlier_count"] >= 1
    assert scan_auto["competitor"]["last_scanned_at"] is not None
    assert any(p["outlier_multiplier"] >= 3.0 for p in scan_auto["posts"])

    # 3. Scan with explicit posts -> verify engagement_rate & outlier_multiplier math
    r_scan_custom = await v3_client.post(
        f"/api/v3/competitors/{comp_id}/scan",
        headers=headers,
        json={
            "posts": [
                {
                    "title": "别再手动排版了！实测 7 天用多模态 Agent 把小红书产能拉满 5 倍",
                    "url": "https://xiaohongshu.example.com/explore/outlier-999",
                    "views": 50000,
                    "likes": 10000,  # ER = 0.20, baseline = 0.05 => outlier_multiplier = 4.0
                }
            ]
        },
    )
    assert r_scan_custom.status_code == 200
    custom_post = r_scan_custom.json()["posts"][0]
    assert abs(custom_post["engagement_rate"] - 0.2) < 1e-6
    assert custom_post["outlier_multiplier"] == 4.0
    assert custom_post["is_outlier"] is True
    post_id = custom_post["id"]

    # 4. List competitors includes scanned posts
    r_list = await v3_client.get("/api/v3/competitors", headers=headers)
    assert r_list.status_code == 200
    found_comp = next(c for c in r_list.json() if c["id"] == comp_id)
    assert found_comp["post_count"] == 5
    assert found_comp["outlier_count"] >= 2

    # 5. Deconstruct outlier post
    r_decon = await v3_client.post(f"/api/v3/competitors/posts/{post_id}/deconstruct", headers=headers)
    assert r_decon.status_code == 200
    decon = r_decon.json()["deconstruction"]
    assert decon["title_formula"]
    assert decon["hook_type"] in {"data", "contrarian", "suspense", "tutorial"}
    assert decon["hook_analysis"]
    assert isinstance(decon["storyboard_pacing"], list) and len(decon["storyboard_pacing"]) == 4
    assert all("timestamp" in beat for beat in decon["storyboard_pacing"])
    assert isinstance(decon["emotion_curve"], list) and len(decon["emotion_curve"]) == 5
    assert all(0.0 <= float(v) <= 1.0 for v in decon["emotion_curve"])
    assert decon["replication_playbook"]

    # Verify saved on CompetitorPost.deconstruction_json
    factory = get_session_factory()
    async with factory() as db:
        db_post = await db.get(CompetitorPost, post_id)
        assert db_post is not None
        assert db_post.deconstruction_json.get("hook_type") == decon["hook_type"]

    # 6. Promote post to ViralPattern
    r_prom = await v3_client.post(f"/api/v3/competitors/posts/{post_id}/promote-pattern", headers=headers)
    assert r_prom.status_code == 200
    prom = r_prom.json()
    pat_id = prom["promoted_pattern_id"]
    assert pat_id and prom["pattern"]["platform"] == "xiaohongshu"

    async with factory() as db:
        db_post = await db.get(CompetitorPost, post_id)
        db_pat = await db.get(ViralPattern, pat_id)
        assert db_post.promoted_pattern_id == pat_id
        assert db_pat is not None
        assert db_pat.title_formula == decon["title_formula"]

    # 7. Convert outlier post into EventCluster via ingest_signal
    r_clu = await v3_client.post(f"/api/v3/competitors/posts/{post_id}/to-cluster", headers=headers)
    assert r_clu.status_code == 200
    clu_data = r_clu.json()
    cluster_id = clu_data["cluster"]["id"]
    assert clu_data["is_new"] is True
    assert clu_data["cluster"]["resonance_score"] >= 90.0

    async with factory() as db:
        db_clu = await db.get(EventCluster, cluster_id)
        assert db_clu is not None
        assert "多模态 Agent" in db_clu.canonical_title

    # 8. Delete competitor cascades cleanly
    r_del = await v3_client.delete(f"/api/v3/competitors/{comp_id}", headers=headers)
    assert r_del.status_code == 200 and r_del.json()["ok"] is True
    async with factory() as db:
        rem = (await db.execute(select(CompetitorPost).where(CompetitorPost.competitor_id == comp_id))).scalars().all()
        assert rem == []


@pytest.mark.asyncio
async def test_compliance_guard_rules_scan_autofix_and_custom_rule(v3_client, api_key, test_env):
    headers = {"X-API-Key": api_key}
    ws_id = test_env["boot"]["workspace_id"]

    # 1. Default rules seeded idempotently
    r_rules = await v3_client.get("/api/v3/compliance/rules", headers=headers)
    assert r_rules.status_code == 200
    rules = r_rules.json()
    patterns = {r["pattern"] for r in rules}
    for required in ("最第一", "国家级", "全网第一", "100%有效", "绝对", "唯一", "史上最", "顶级", "保证赚钱", "包治百病", "加微信", "私信领钱", "站外引流", "点击左下角免费领", "刷单"):
        assert required in patterns

    factory = get_session_factory()
    async with factory() as db:
        second_seed = await ensure_default_compliance_rules(db, ws_id)
        assert second_seed == []

    # 2. Scan text containing HTML chars, block words, warn words, and platform ban words
    sample = '<b>全网第一</b>的顶级AI工具，绝对省心，马上加微信领取资料！'
    r_scan = await v3_client.post(
        "/api/v3/compliance/scan",
        headers=headers,
        json={"text": sample, "platform": "xiaohongshu", "auto_fix": True},
    )
    assert r_scan.status_code == 200
    scan = r_scan.json()
    assert scan["risk_level"] == "blocked"
    assert scan["passed"] is False
    assert scan["block_count"] == 2  # 全网第一, 加微信
    assert scan["warn_count"] == 2   # 顶级, 绝对

    spans = scan["spans"]
    assert len(spans) == 4
    # Spans must be sorted by start and non-overlapping with exact char indices
    for i, sp in enumerate(spans):
        assert sample[sp["start"]:sp["end"]] == sp["matched_text"]
        if i > 0:
            assert sp["start"] >= spans[i - 1]["end"]

    # HTML must escape raw tags and wrap block/warn marks properly
    assert "&lt;b&gt;" in scan["highlighted_html"]
    assert 'class="compliance-mark-block"' in scan["highlighted_html"]
    assert 'class="compliance-mark-warn"' in scan["highlighted_html"]

    # Fixed text removes blocked & warned phrases using safe replacement hints
    for bad in ("全网第一", "顶级", "绝对", "加微信"):
        assert bad not in scan["fixed_text"]
    assert "高口碑优选" in scan["fixed_text"]
    assert "评论区交流" in scan["fixed_text"]
    assert scan["text"] == scan["fixed_text"]

    # 3. Clean text scan -> clean & passed
    r_clean = await v3_client.post(
        "/api/v3/compliance/scan",
        headers=headers,
        json={"text": "基于开源基准实测，这套工作流帮助团队提升了 3.2 倍选题效率。", "platform": "xiaohongshu"},
    )
    assert r_clean.status_code == 200
    clean = r_clean.json()
    assert clean["risk_level"] == "clean"
    assert clean["passed"] is True
    assert clean["block_count"] == 0 and clean["warn_count"] == 0

    # 4. Warn-only text -> risk_level == "warn" and passed == True
    r_warn = await v3_client.post(
        "/api/v3/compliance/scan",
        headers=headers,
        json={"text": "这是我们在内部测试中遇到的唯一方案。", "platform": "xiaohongshu"},
    )
    assert r_warn.status_code == 200
    warn_res = r_warn.json()
    assert warn_res["risk_level"] == "warn"
    assert warn_res["passed"] is True
    assert warn_res["warn_count"] == 1

    # 5. Custom platform-specific regex rule + delete
    r_custom = await v3_client.post(
        "/api/v3/compliance/rules",
        headers=headers,
        json={
            "platform": "douyin",
            "category": "brand_taboo",
            "pattern": r"免费送\d+元",
            "severity": "block",
            "replacement_hint": "参与互动了解详情",
        },
    )
    assert r_custom.status_code == 200
    custom_rule_id = r_custom.json()["id"]

    # Should trigger on douyin, NOT on x_twitter
    r_dy = await v3_client.post(
        "/api/v3/compliance/scan",
        headers=headers,
        json={"text": "评论区免费送500元大礼包", "platform": "douyin"},
    )
    assert r_dy.status_code == 200
    assert r_dy.json()["block_count"] == 1
    assert r_dy.json()["spans"][0]["matched_text"] == "免费送500元"

    r_x = await v3_client.post(
        "/api/v3/compliance/scan",
        headers=headers,
        json={"text": "评论区免费送500元大礼包", "platform": "x_twitter"},
    )
    assert r_x.status_code == 200
    assert r_x.json()["block_count"] == 0

    r_del = await v3_client.delete(f"/api/v3/compliance/rules/{custom_rule_id}", headers=headers)
    assert r_del.status_code == 200 and r_del.json()["ok"] is True


@pytest.mark.asyncio
async def test_account_fingerprint_health_collision_audit(v3_client, api_key):
    headers = {"X-API-Key": api_key}

    # Create 3 accounts:
    # - acc1 & acc2: SAME platform (xiaohongshu) sharing proxy_url & cdp_endpoint -> CRITICAL
    # - acc3: DIFFERENT platform (x_twitter) sharing proxy_url with a unique second platform (youtube) -> WARN
    shared_proxy_crit = "http://proxy-crit.internal:8080"
    shared_cdp_crit = "ws://127.0.0.1:9222/devtools/browser/shared"
    shared_proxy_warn = "http://proxy-cross.internal:8081"

    created_ids: list[str] = []
    payloads = [
        {
            "platform": "xiaohongshu",
            "handle": "@fp_xhs_a",
            "display_name": "XHS Account A",
            "proxy_url": shared_proxy_crit,
            "cdp_endpoint": shared_cdp_crit,
            "chrome_profile": "prof_unique_a",
        },
        {
            "platform": "xiaohongshu",
            "handle": "@fp_xhs_b",
            "display_name": "XHS Account B",
            "proxy_url": shared_proxy_crit,
            "cdp_endpoint": shared_cdp_crit,
            "chrome_profile": "prof_unique_b",
        },
        {
            "platform": "x_twitter",
            "handle": "@fp_x_cross",
            "display_name": "X Cross Account",
            "proxy_url": shared_proxy_warn,
            "chrome_profile": "prof_unique_x",
        },
        {
            "platform": "youtube",
            "handle": "@fp_yt_cross",
            "display_name": "YT Cross Account",
            "proxy_url": shared_proxy_warn,
            "chrome_profile": "prof_unique_yt",
        },
        {
            "platform": "linkedin",
            "handle": "@fp_clean_isolated",
            "display_name": "Isolated Clean Account",
            "proxy_url": "http://proxy-isolated-99.internal:9999",
            "cdp_endpoint": "ws://127.0.0.1:9333/devtools/browser/isolated",
            "adb_device_id": "adb-unique-99",
            "chrome_profile": "prof_unique_li",
        },
    ]

    for p in payloads:
        r = await v3_client.post("/api/accounts", headers=headers, json=p)
        assert r.status_code == 200
        created_ids.append(r.json()["id"])

    r_health = await v3_client.get("/api/v3/compliance/account-health", headers=headers)
    assert r_health.status_code == 200
    health = r_health.json()

    assert set(health.keys()) >= {"score", "healthy_count", "conflict_count", "conflicts", "accounts"}
    assert 0 <= health["score"] < 100
    assert health["conflict_count"] >= 3

    # Verify same-platform proxy_url & cdp_endpoint collisions are flagged as critical
    crit_proxy = [c for c in health["conflicts"] if c["field"] == "proxy_url" and c["value"] == shared_proxy_crit]
    assert len(crit_proxy) == 1
    assert crit_proxy[0]["severity"] == "critical"
    assert set(crit_proxy[0]["handles"]) == {"@fp_xhs_a", "@fp_xhs_b"}

    crit_cdp = [c for c in health["conflicts"] if c["field"] == "cdp_endpoint" and c["value"] == shared_cdp_crit]
    assert len(crit_cdp) == 1
    assert crit_cdp[0]["severity"] == "critical"

    # Verify cross-platform proxy_url collision is flagged as warn
    warn_proxy = [c for c in health["conflicts"] if c["field"] == "proxy_url" and c["value"] == shared_proxy_warn]
    assert len(warn_proxy) == 1
    assert warn_proxy[0]["severity"] == "warn"
    assert set(warn_proxy[0]["platforms"]) == {"x_twitter", "youtube"}

    # Verify isolated account is reported as healthy
    acc_by_handle = {a["handle"]: a for a in health["accounts"]}
    assert acc_by_handle["@fp_clean_isolated"]["health_status"] == "healthy"
    assert acc_by_handle["@fp_xhs_a"]["health_status"] == "critical"
    assert acc_by_handle["@fp_x_cross"]["health_status"] == "warn"
    assert health["healthy_count"] >= 1

    # Cleanup created test accounts & their PromptVersion rows cleanly
    from sqlalchemy import delete as sa_delete
    from backend.app.models import Account, PromptVersion

    factory = get_session_factory()
    async with factory() as db:
        await db.execute(sa_delete(PromptVersion).where(PromptVersion.account_id.in_(created_ids)))
        await db.execute(sa_delete(Account).where(Account.id.in_(created_ids)))
        await db.commit()


@pytest.mark.asyncio
async def test_compliance_scan_deoverlaps_overlapping_rules(v3_client, api_key):
    headers = {"X-API-Key": api_key}

    # Add an overlapping warn rule ("第一") that overlaps with built-in block rule ("全网第一")
    r_rule = await v3_client.post(
        "/api/v3/compliance/rules",
        headers=headers,
        json={
            "platform": "xiaohongshu",
            "category": "brand_taboo",
            "pattern": "第一",
            "severity": "warn",
            "replacement_hint": "领先",
        },
    )
    assert r_rule.status_code == 200
    rule_id = r_rule.json()["id"]

    try:
        r_scan = await v3_client.post(
            "/api/v3/compliance/scan",
            headers=headers,
            json={"text": "这是全网第一的效率方案", "platform": "xiaohongshu", "auto_fix": True},
        )
        assert r_scan.status_code == 200
        res = r_scan.json()
        # Only the longer/earlier block span "全网第一" should remain, never overlapping with "第一"
        assert len(res["spans"]) == 1
        assert res["spans"][0]["matched_text"] == "全网第一"
        assert res["spans"][0]["severity"] == "block"
        assert res["fixed_text"] == "这是高口碑优选的效率方案"
    finally:
        await v3_client.delete(f"/api/v3/compliance/rules/{rule_id}", headers=headers)
