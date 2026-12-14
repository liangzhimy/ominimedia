"""Validation suite for OmniMedia Studio v3.0 DevOps, Docker Stack, Tray Agent & Benchmark."""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.prod.yml"
BACKEND_DOCKERFILE = ROOT / "docker" / "Dockerfile.backend"
AGENT_DOCKERFILE = ROOT / "docker" / "Dockerfile.agent"
TRAY_APP_FILE = ROOT / "executor-agent" / "tray_app.py"
BENCHMARK_FILE = ROOT / "scripts" / "benchmark_v3.py"
DEPLOYMENT_DOC = ROOT / "docs" / "DEPLOYMENT_V3.md"


def _load_tray_module():
    spec = importlib.util.spec_from_file_location("test_omni_tray_app", str(TRAY_APP_FILE))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _env_to_dict(env_cfg) -> dict[str, str]:
    if isinstance(env_cfg, dict):
        return {str(k): str(v) for k, v in env_cfg.items()}
    result: dict[str, str] = {}
    for item in env_cfg or []:
        if "=" in item:
            k, v = item.split("=", 1)
            result[k] = v
    return result


def test_docker_compose_prod_structure_and_healthchecks():
    assert COMPOSE_FILE.is_file(), "docker-compose.prod.yml is missing"
    data = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)

    services = data.get("services", {})
    for required in ("postgres", "redis", "minio", "backend", "render-worker", "executor-agent"):
        assert required in services, f"Missing required service {required!r}"

    # Postgres with pgvector + pg_isready healthcheck
    pg = services["postgres"]
    assert "pgvector/pgvector" in pg["image"]
    assert "pg_isready" in " ".join(pg["healthcheck"]["test"])
    assert any("pg_data:" in str(v) for v in pg.get("volumes", []))

    # Redis with appendonly + redis-cli ping healthcheck
    redis_svc = services["redis"]
    assert redis_svc["image"].startswith("redis:7")
    cmd_str = " ".join(redis_svc.get("command", [])) if isinstance(redis_svc.get("command"), list) else str(redis_svc.get("command", ""))
    assert "--appendonly" in cmd_str
    assert "redis-cli" in " ".join(redis_svc["healthcheck"]["test"])
    assert any("redis_data:" in str(v) for v in redis_svc.get("volumes", []))

    # MinIO with 9000/9001 ports + healthcheck
    minio = services["minio"]
    assert "minio/minio" in minio["image"]
    ports_joined = " ".join(str(p) for p in minio.get("ports", []))
    assert "9000" in ports_joined and "9001" in ports_joined
    assert "healthcheck" in minio
    assert any("minio_data:" in str(v) for v in minio.get("volumes", []))

    # Backend control plane
    backend = services["backend"]
    assert backend["build"]["dockerfile"] == "docker/Dockerfile.backend"
    deps = backend.get("depends_on", {})
    for dep in ("postgres", "redis", "minio"):
        assert dep in deps
        assert deps[dep]["condition"] == "service_healthy"
    backend_env = _env_to_dict(backend.get("environment"))
    assert "postgresql+asyncpg://" in backend_env["OMNI_DATABASE_URL"]
    assert backend_env["OMNI_STORAGE_BACKEND"] == "s3"
    assert "minio:9000" in backend_env["OMNI_S3_ENDPOINT_URL"]
    assert "/api/health" in " ".join(backend["healthcheck"]["test"])

    # Scalable render-worker
    worker = services["render-worker"]
    assert worker["build"]["dockerfile"] == "docker/Dockerfile.backend"
    worker_env = _env_to_dict(worker.get("environment"))
    assert worker_env["OMNI_ENABLE_SCHEDULER"].lower() == "false"
    assert int(worker["deploy"]["replicas"]) >= 2

    # Optional executor-agent profile
    agent = services["executor-agent"]
    assert "agent" in agent.get("profiles", [])
    assert agent["build"]["dockerfile"] == "docker/Dockerfile.agent"

    # Volumes & bridge network
    volumes = data.get("volumes", {})
    for vol in ("pg_data", "redis_data", "minio_data"):
        assert vol in volumes
    networks = data.get("networks", {})
    assert "omni-net" in networks
    assert networks["omni-net"]["driver"] == "bridge"


def test_dockerfiles_have_required_production_instructions():
    assert BACKEND_DOCKERFILE.is_file()
    assert AGENT_DOCKERFILE.is_file()

    backend_txt = BACKEND_DOCKERFILE.read_text(encoding="utf-8")
    for token in (
        "FROM python:3.12-slim",
        "ffmpeg",
        "fonts-noto-cjk",
        "playwright install",
        "chromium",
        "USER omni",
        "EXPOSE 8000",
        "HEALTHCHECK",
        "/api/health",
        "CMD",
        "alembic upgrade head",
        "uvicorn backend.app.main:app",
    ):
        assert token in backend_txt, f"Dockerfile.backend missing {token!r}"

    agent_txt = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    for token in (
        "FROM python:3.12-slim",
        "android-tools-adb",
        "chromium",
        "httpx",
        "websockets",
        "playwright",
        "OMNI_SERVER_URL",
        "OMNI_PAIRING_TOKEN",
        "OMNI_AGENT_REGION",
        "OMNI_AGENT_CAPABILITIES",
        "HEALTHCHECK",
        "ENTRYPOINT",
        "agent.py",
    ):
        assert token in agent_txt, f"Dockerfile.agent missing {token!r}"


def test_tray_app_config_roundtrip_status_and_headless_cli(tmp_path, monkeypatch):
    # Ensure headless import succeeds cleanly with no DISPLAY
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    tray = _load_tray_module()

    cfg_path = tmp_path / "agent_config.json"
    cfg = tray.AgentConfig(
        server_url="https://studio.example.com/",
        pairing_token="pair_secret_token_987654321",
        region="global",
        capabilities=["chrome_cdp", "mobile_emu"],
        auto_start=True,
        node_name="tokyo-node-01",
    )
    saved_path = tray.save_config(cfg, cfg_path)
    assert saved_path == cfg_path
    assert cfg_path.is_file()

    # Check restrictive permissions on POSIX
    mode = stat.S_IMODE(cfg_path.stat().st_mode)
    assert mode == 0o600

    # Raw JSON should not store plaintext token when cryptography/Fernet is installed
    raw_json = json.loads(cfg_path.read_text(encoding="utf-8"))
    if raw_json.get("token_encrypted"):
        assert raw_json["pairing_token"] == ""
        assert raw_json["pairing_token_enc"] != cfg.pairing_token

    loaded = tray.load_config(cfg_path)
    assert loaded.server_url == "https://studio.example.com"
    assert loaded.pairing_token == "pair_secret_token_987654321"
    assert loaded.region == "global"
    assert loaded.capabilities == ["chrome_cdp", "mobile_emu"]
    assert loaded.auto_start is True
    assert loaded.node_name == "tokyo-node-01"
    assert loaded.masked_token() == "pair...4321"

    # Format status summary should include masked token and never raw secret
    status_text = tray.format_status(loaded, config_path=cfg_path)
    assert "studio.example.com" in status_text
    assert "pair...4321" in status_text
    assert "pair_secret_token_987654321" not in status_text
    assert "global" in status_text

    # Dynamic ExecutorAgent loader should find sibling agent.py class
    agent_cls = tray.load_executor_agent_class()
    agent = agent_cls(
        server_url=loaded.server_url,
        pairing_token=loaded.pairing_token,
        region=loaded.region,
        capabilities=loaded.capabilities,
    )
    assert agent.ws_endpoint().startswith("wss://studio.example.com/api/executors/ws?pairing_token=")

    # Unreachable healthcheck fails gracefully without throwing
    bad_health = tray.check_server_health("http://127.0.0.1:1", timeout=0.5)
    assert bad_health["ok"] is False
    assert bad_health["error"]

    # Headless CLI invocation via subprocess (--write-config + --status + --status --json)
    cli_cfg = tmp_path / "cli_config.json"
    env = {k: v for k, v in os.environ.items() if k not in {"DISPLAY", "WAYLAND_DISPLAY"}}

    write_proc = subprocess.run(
        [
            sys.executable,
            str(TRAY_APP_FILE),
            "--config",
            str(cli_cfg),
            "--write-config",
            "--server",
            "http://127.0.0.1:8000",
            "--token",
            "tok_cli_abcdef1234",
            "--region",
            "china",
            "--capabilities",
            "chrome_cdp",
            "--auto-start",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
        check=False,
    )
    assert write_proc.returncode == 0, write_proc.stderr
    assert cli_cfg.is_file()

    status_proc = subprocess.run(
        [sys.executable, str(TRAY_APP_FILE), "--config", str(cli_cfg), "--status"],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
        check=False,
    )
    assert status_proc.returncode == 0, status_proc.stderr
    assert "OmniMedia Studio v3.0" in status_proc.stdout
    assert "tok_...1234" in status_proc.stdout

    json_proc = subprocess.run(
        [sys.executable, str(TRAY_APP_FILE), "--config", str(cli_cfg), "--status", "--json"],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
        check=False,
    )
    assert json_proc.returncode == 0, json_proc.stderr
    parsed = json.loads(json_proc.stdout)
    assert parsed["config_exists"] is True
    assert parsed["config"]["region"] == "china"
    assert parsed["config"]["auto_start"] is True
    assert parsed["config"]["has_pairing_token"] is True


def test_benchmark_v3_executes_end_to_end_json():
    assert BENCHMARK_FILE.is_file()
    proc = subprocess.run(
        [
            sys.executable,
            str(BENCHMARK_FILE),
            "--json",
            "--embeddings",
            "60",
            "--cards",
            "2",
            "--db-writes",
            "20",
            "--db-reads",
            "40",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, f"benchmark_v3.py failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    report = json.loads(proc.stdout)

    assert report["benchmark"] == "omnimedia-studio-v3"
    assert report["environment"]["isolated_db"] is True
    assert report["total_elapsed_ms"] > 0

    emb = report["semantic_clustering"]
    assert emb["documents"] == 60
    assert emb["embed_ops_per_sec"] > 0
    assert emb["cluster_ops_per_sec"] > 0
    assert emb["clusters_formed"] >= 1

    card = report["playwright_card_render"]
    assert card["cards_per_pass"] == 2
    assert card["dpr"] == 2
    assert card["sequential_cards_per_sec"] > 0
    assert card["parallel_cards_per_sec"] > 0
    assert card["speedup_ratio"] > 0
    assert card["avg_png_bytes"] > 5000

    db = report["sqlalchemy_async_db"]
    assert db["writes"] == 20
    assert db["reads"] == 40
    assert db["reads_matched"] == 40
    assert db["write_ops_per_sec"] > 0
    assert db["read_ops_per_sec"] > 0
    assert db["total_ops_per_sec"] > 0

    assert report["video_render"]["skipped"] is True


def test_deployment_doc_covers_key_v3_topics():
    assert DEPLOYMENT_DOC.is_file()
    text = DEPLOYMENT_DOC.read_text(encoding="utf-8")
    for keyword in (
        "docker-compose.prod.yml",
        "pgvector",
        "MinIO",
        "--scale render-worker=4",
        "tray_app.py",
        "alembic upgrade head",
        "benchmark_v3.py",
        "AES-256-GCM",
        "OMNI_SECRET_KEY",
    ):
        assert keyword in text, f"DEPLOYMENT_V3.md missing required topic {keyword!r}"
