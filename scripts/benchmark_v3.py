#!/usr/bin/env python3
"""OmniMedia Studio v3.0 — Concurrent Performance Benchmark Suite.

Runs completely isolated against a temporary SQLite WAL database and temporary
media directory so production data (`data/`) is never touched.

Benchmarks:
  1. Semantic embedding + online cosine clustering throughput (ops/sec & p95 latency)
  2. Concurrent Playwright 2x DPR magazine card rendering (parallel vs sequential speedup)
  3. Concurrent SQLAlchemy 2.0 async read/write throughput
  4. Optional (`--with-video`) FFmpeg multi-scene Ken Burns MP4 render + ffprobe validation
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


def _generate_corpus(count: int) -> list[str]:
    seeds = [
        "OpenAI 发布新一代多模态推理模型，代码生成与视觉理解成本下降 60%",
        "Anthropic Claude Agent SDK 实测：长程自主编程任务准确率突破 85%",
        "DeepSeek R2 开源权重引爆开发者社区，单卡推理吞吐翻倍",
        "小红书 2026 视觉算法升级：高密度杂志图文卡片互动率提升 3.2 倍",
        "YouTube Shorts & TikTok 跨语种 AI 配音工作流实战拆解",
        "PostgreSQL pgvector HNSW 索引在百万级内容向量检索中的 P95 延迟实测",
        "Playwright 2x DPR 无头渲染池并发优化：从串行 4 秒压缩至并行 1.1 秒",
        "AI MCN 矩阵合规风控指南：广告法极限词拦截与设备指纹隔离架构",
    ]
    corpus: list[str] = []
    for i in range(count):
        base = seeds[i % len(seeds)]
        corpus.append(f"{base} [batch #{i // len(seeds) + 1} · case {i:03d}]")
    return corpus


def bench_embedding_and_clustering(doc_count: int = 200, threshold: float = 0.42) -> dict[str, Any]:
    from backend.app.services.llm_gateway import cosine_similarity, local_semantic_embedding

    corpus = _generate_corpus(doc_count)
    embed_latencies_ms: list[float] = []
    vectors: list[list[float]] = []

    t0 = time.perf_counter()
    for text in corpus:
        s = time.perf_counter()
        vectors.append(local_semantic_embedding(text, dim=128))
        embed_latencies_ms.append((time.perf_counter() - s) * 1000.0)
    embed_total_s = max(1e-6, time.perf_counter() - t0)

    # Online cosine clustering matching EventCluster ingestion matching
    centroids: list[list[float]] = []
    cluster_latencies_ms: list[float] = []
    comparisons = 0

    t1 = time.perf_counter()
    for vec in vectors:
        s = time.perf_counter()
        best_sim = -1.0
        for c in centroids:
            comparisons += 1
            sim = cosine_similarity(vec, c)
            if sim > best_sim:
                best_sim = sim
        if best_sim < threshold:
            centroids.append(vec)
        cluster_latencies_ms.append((time.perf_counter() - s) * 1000.0)
    cluster_total_s = max(1e-6, time.perf_counter() - t1)

    return {
        "documents": doc_count,
        "vector_dim": 128,
        "embed_total_ms": round(embed_total_s * 1000.0, 2),
        "embed_ops_per_sec": round(doc_count / embed_total_s, 2),
        "embed_p50_ms": _percentile(embed_latencies_ms, 50),
        "embed_p95_ms": _percentile(embed_latencies_ms, 95),
        "clusters_formed": len(centroids),
        "cosine_comparisons": comparisons,
        "cluster_total_ms": round(cluster_total_s * 1000.0, 2),
        "cluster_ops_per_sec": round(max(1, comparisons) / cluster_total_s, 2),
        "cluster_p95_ms": _percentile(cluster_latencies_ms, 95),
    }


async def bench_playwright_cards(card_count: int = 4) -> dict[str, Any]:
    from backend.app.services.card_renderer import THEMES, _build_card_html, render_pool

    theme_keys = list(THEMES.keys())
    docs: list[str] = []
    for i in range(card_count):
        theme = theme_keys[i % len(theme_keys)]
        docs.append(
            _build_card_html(
                theme_key=theme,
                title=f"OmniMedia v3.0 压测卡片 #{i + 1} · {theme}",
                subtitle="2x DPR 杂志级排版与多核并发 Chromium 渲染池实测",
                bullets=[
                    "Playwright 单实例多上下文复用，避免冷启动开销",
                    "Noto CJK 高清字体渲染，杜绝中文断词与字符方块",
                    "并发 Semaphore 控制内存水位，支持 render-worker 水平扩展",
                ],
                quote="并行渲染吞吐与画质兼得，为多平台矩阵日更提供确定性 SLA。",
                badge="BENCHMARK V3",
                page_num=i + 1,
                total_pages=card_count,
                source_watermark="OmniMedia Studio v3.0 Benchmark",
                kpi_metrics=[("DPR", "2.0x"), ("分辨率", "1080x1440"), ("主题", theme.split("_")[0].upper())],
                aspect="3:4",
            )
        )

    # Warm up browser once so sequential vs parallel timing reflects true render throughput
    warmup_t0 = time.perf_counter()
    await render_pool.screenshot_html(docs[0], width=540, height=720, dpr=2)
    browser_warmup_ms = round((time.perf_counter() - warmup_t0) * 1000.0, 2)

    # Sequential pass
    seq_sizes: list[int] = []
    t_seq = time.perf_counter()
    for doc in docs:
        png = await render_pool.screenshot_html(doc, width=1080, height=1440, dpr=2)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("Invalid PNG header produced during sequential card benchmark")
        seq_sizes.append(len(png))
    seq_s = max(1e-6, time.perf_counter() - t_seq)

    # Parallel pass
    t_par = time.perf_counter()
    par_pngs = await asyncio.gather(
        *(render_pool.screenshot_html(doc, width=1080, height=1440, dpr=2) for doc in docs)
    )
    par_s = max(1e-6, time.perf_counter() - t_par)
    for png in par_pngs:
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("Invalid PNG header produced during parallel card benchmark")

    seq_ms = round(seq_s * 1000.0, 2)
    par_ms = round(par_s * 1000.0, 2)
    speedup = round(seq_s / par_s, 2)

    return {
        "cards_per_pass": card_count,
        "resolution": "1080x1440",
        "dpr": 2,
        "browser_warmup_ms": browser_warmup_ms,
        "sequential_ms": seq_ms,
        "parallel_ms": par_ms,
        "speedup_ratio": speedup,
        "sequential_cards_per_sec": round(card_count / seq_s, 2),
        "parallel_cards_per_sec": round(card_count / par_s, 2),
        "avg_png_bytes": int(sum(seq_sizes) / max(1, len(seq_sizes))),
    }


async def bench_sqlalchemy_async_io(write_count: int = 80, read_count: int = 160) -> dict[str, Any]:
    from sqlalchemy import select

    from backend.app.database import get_session_factory, init_db
    from backend.app.models import EventCluster, Signal, Workspace

    await init_db()
    factory = get_session_factory()

    ws_id = f"ws_bench_{uuid.uuid4().hex[:8]}"
    cluster_id = f"clu_bench_{uuid.uuid4().hex[:8]}"
    async with factory() as session:
        session.add(Workspace(id=ws_id, name="Benchmark Workspace", slug=f"bench-{uuid.uuid4().hex[:8]}"))
        await session.flush()
        session.add(
            EventCluster(
                id=cluster_id,
                workspace_id=ws_id,
                canonical_title="Benchmark Cluster",
                summary="Isolated SQLAlchemy async benchmark",
                resonance_score=91.0,
            )
        )
        await session.commit()

    write_sem = asyncio.Semaphore(8)
    write_latencies_ms: list[float] = []
    signal_ids: list[str] = []

    async def _write_one(idx: int) -> str:
        sig_id = f"sig_b_{idx:04d}_{uuid.uuid4().hex[:6]}"
        chash = hashlib.sha256(f"{ws_id}:{idx}:{sig_id}".encode("utf-8")).hexdigest()
        async with write_sem:
            s = time.perf_counter()
            async with factory() as session:
                session.add(
                    Signal(
                        id=sig_id,
                        workspace_id=ws_id,
                        cluster_id=cluster_id,
                        title=f"Benchmark Signal #{idx}",
                        url=f"https://bench.omni.local/signals/{idx}",
                        content=f"Concurrent async SQLAlchemy write payload #{idx}",
                        content_hash=chash,
                        heat_score=75.0 + (idx % 25),
                    )
                )
                await session.commit()
            write_latencies_ms.append((time.perf_counter() - s) * 1000.0)
        return sig_id

    t_w = time.perf_counter()
    signal_ids = list(await asyncio.gather(*(_write_one(i) for i in range(write_count))))
    write_s = max(1e-6, time.perf_counter() - t_w)

    read_sem = asyncio.Semaphore(16)
    read_latencies_ms: list[float] = []

    async def _read_one(idx: int) -> int:
        target_id = signal_ids[idx % len(signal_ids)]
        async with read_sem:
            s = time.perf_counter()
            async with factory() as session:
                row = (await session.execute(select(Signal).where(Signal.id == target_id))).scalar_one_or_none()
            read_latencies_ms.append((time.perf_counter() - s) * 1000.0)
            return 1 if row is not None else 0

    t_r = time.perf_counter()
    found = sum(await asyncio.gather(*(_read_one(i) for i in range(read_count))))
    read_s = max(1e-6, time.perf_counter() - t_r)
    total_s = write_s + read_s

    return {
        "writes": write_count,
        "reads": read_count,
        "reads_matched": found,
        "write_total_ms": round(write_s * 1000.0, 2),
        "write_ops_per_sec": round(write_count / write_s, 2),
        "write_p95_ms": _percentile(write_latencies_ms, 95),
        "read_total_ms": round(read_s * 1000.0, 2),
        "read_ops_per_sec": round(read_count / read_s, 2),
        "read_p95_ms": _percentile(read_latencies_ms, 95),
        "total_ops_per_sec": round((write_count + read_count) / total_s, 2),
    }


async def bench_ffmpeg_video() -> dict[str, Any]:
    from backend.app.services.video_engine import ffprobe_validate, render_multi_scene_short_video

    scenes = [
        {
            "headline": "OmniMedia v3.0 引擎实测",
            "narration": "多镜 Ken Burns 运镜叠加动态卡拉 OK 字幕。",
            "points": ["1080x1920 高清竖屏", "H.264 + AAC 编码"],
        },
        {
            "headline": "音频闪避混音管线",
            "narration": "Sidechain 压缩自动压低背景音乐，确保人声清晰突出。",
            "points": ["自动字幕时间轴对齐", "ffprobe 全链路完整性校验"],
        },
        {
            "headline": "可水平扩展渲染节点",
            "narration": "Docker Compose 一键扩展至多副本 Render Worker。",
            "points": ["PG + pgvector 向量存储", "MinIO 对象存储签发"],
        },
    ]

    t0 = time.perf_counter()
    res = await render_multi_scene_short_video(
        workspace_id="ws_bench_video",
        variant_id=f"var_{uuid.uuid4().hex[:8]}",
        title="OmniMedia v3.0 Benchmark Short Video",
        scenes=scenes,
        theme="tech_blueprint",
        language="zh",
        scene_duration=2.5,
        enable_bgm_ducking=True,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    probe = res.get("ffprobe") or await ffprobe_validate(res["local_path"])
    return {
        "skipped": False,
        "render_latency_ms": elapsed_ms,
        "ffprobe_ok": bool(probe.get("ok")),
        "duration_sec": probe.get("duration", 0.0),
        "size_bytes": probe.get("size_bytes", 0),
        "video_codec": probe.get("video_codec", ""),
        "audio_codec": probe.get("audio_codec", ""),
        "resolution": f"{probe.get('width', 0)}x{probe.get('height', 0)}",
    }


async def run_benchmarks(
    *,
    embeddings: int = 200,
    cards: int = 4,
    db_writes: int = 80,
    db_reads: int = 160,
    with_video: bool = False,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="omni_bench_v3_") as tmp_root:
        tmp_path = Path(tmp_root)
        db_file = tmp_path / "bench_omni.db"
        media_dir = tmp_path / "media"
        media_dir.mkdir(parents=True, exist_ok=True)

        os.environ["OMNI_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
        os.environ["OMNI_STORAGE_BACKEND"] = "local"
        os.environ["OMNI_LOCAL_STORAGE_DIR"] = media_dir.as_posix()
        os.environ["OMNI_ENABLE_SCHEDULER"] = "false"

        from backend.app.config import get_settings
        from backend.app.core.storage import reset_storage
        from backend.app.database import configure_database, get_engine
        from backend.app.services.card_renderer import render_pool

        get_settings.cache_clear()
        configure_database(os.environ["OMNI_DATABASE_URL"])
        reset_storage(media_dir)

        overall_t0 = time.perf_counter()
        try:
            emb_res = bench_embedding_and_clustering(doc_count=embeddings)
            card_res = await bench_playwright_cards(card_count=cards)
            db_res = await bench_sqlalchemy_async_io(write_count=db_writes, read_count=db_reads)
            if with_video:
                video_res = await bench_ffmpeg_video()
            else:
                video_res = {
                    "skipped": True,
                    "hint": "Pass --with-video to benchmark FFmpeg multi-scene MP4 rendering",
                }
        finally:
            await render_pool.close()
            await get_engine().dispose()

        total_elapsed_ms = round((time.perf_counter() - overall_t0) * 1000.0, 2)

        return {
            "benchmark": "omnimedia-studio-v3",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "cpu_count": os.cpu_count() or 1,
                "isolated_db": True,
            },
            "total_elapsed_ms": total_elapsed_ms,
            "semantic_clustering": emb_res,
            "playwright_card_render": card_res,
            "sqlalchemy_async_db": db_res,
            "video_render": video_res,
        }


def print_pretty_summary(report: dict[str, Any]) -> None:
    emb = report["semantic_clustering"]
    card = report["playwright_card_render"]
    db = report["sqlalchemy_async_db"]
    vid = report["video_render"]

    rows = [
        (
            "Semantic Embedding",
            f"{emb['embed_ops_per_sec']} docs/s",
            f"p95 {emb['embed_p95_ms']} ms ({emb['documents']} docs, 128d)",
        ),
        (
            "Cosine Clustering",
            f"{emb['cluster_ops_per_sec']} cmp/s",
            f"p95 {emb['cluster_p95_ms']} ms ({emb['clusters_formed']} clusters)",
        ),
        (
            "Playwright 2x DPR Cards",
            f"{card['parallel_cards_per_sec']} cards/s ({card['speedup_ratio']}x)",
            f"seq {card['sequential_ms']} ms vs par {card['parallel_ms']} ms",
        ),
        (
            "SQLAlchemy Async Writes",
            f"{db['write_ops_per_sec']} ops/s",
            f"p95 {db['write_p95_ms']} ms ({db['writes']} txns)",
        ),
        (
            "SQLAlchemy Async Reads",
            f"{db['read_ops_per_sec']} ops/s",
            f"p95 {db['read_p95_ms']} ms ({db['reads']} queries)",
        ),
    ]
    if not vid.get("skipped"):
        rows.append(
            (
                "FFmpeg Multi-Scene MP4",
                f"{vid['render_latency_ms']} ms",
                f"ffprobe_ok={vid['ffprobe_ok']} ({vid['resolution']}, {vid['duration_sec']}s)",
            )
        )
    else:
        rows.append(("FFmpeg Multi-Scene MP4", "SKIPPED", "Run with --with-video to include"))

    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        table = Table(title=f"OmniMedia Studio v3.0 Benchmark Summary ({report['total_elapsed_ms']} ms)")
        table.add_column("Subsystem", style="bold cyan")
        table.add_column("Throughput / Latency", style="bold green")
        table.add_column("Details", style="white")
        for sub, metric, detail in rows:
            table.add_row(sub, metric, detail)
        console.print(table)
    except Exception:
        print(f"=== OmniMedia Studio v3.0 Benchmark ({report['total_elapsed_ms']} ms) ===")
        for sub, metric, detail in rows:
            print(f"  {sub:<24} | {metric:<24} | {detail}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OmniMedia Studio v3.0 Concurrent Performance Benchmark")
    parser.add_argument("--embeddings", type=int, default=200, help="Number of documents for embedding/clustering test")
    parser.add_argument("--cards", type=int, default=4, help="Number of 2x DPR cards per sequential/parallel pass")
    parser.add_argument("--db-writes", type=int, default=80, help="Number of concurrent async DB write transactions")
    parser.add_argument("--db-reads", type=int, default=160, help="Number of concurrent async DB read queries")
    parser.add_argument("--with-video", action="store_true", help="Include FFmpeg multi-scene MP4 render benchmark")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Output pure JSON report to stdout")
    parser.add_argument("--output", default=None, help="Optional path to save JSON benchmark report")
    args = parser.parse_args(argv)

    report = asyncio.run(
        run_benchmarks(
            embeddings=max(10, args.embeddings),
            cards=max(2, args.cards),
            db_writes=max(10, args.db_writes),
            db_reads=max(10, args.db_reads),
            with_video=args.with_video,
        )
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_pretty_summary(report)
        print("\nJSON Snapshot:")
        print(json.dumps(report, indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
