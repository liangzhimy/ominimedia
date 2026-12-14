#!/usr/bin/env python3
"""OmniMedia Studio v3.0 Desktop Tray & Visual Configuration Launcher for Executor Agent.

Wraps `executor-agent/agent.py` with:
- Visual pairing wizard & live status dashboard (tkinter GUI + system-tray mode when display is available)
- Full headless / CLI diagnostic mode (`--headless`, `--status`, `--write-config`, `--check-server`, `--json`)
- Structured configuration persisted at `~/.omnimedia/agent_config.json` with 0600 permissions and
  Fernet token encryption (when `cryptography` is installed)
- Safe import on headless Linux servers without `DISPLAY` or `tkinter`
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import importlib.util
import json
import os
import platform
import signal
import socket
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

try:
    from cryptography.fernet import Fernet, InvalidToken

    _HAS_FERNET = True
except Exception:  # pragma: no cover - optional in ultra-minimal agent images
    Fernet = None  # type: ignore[assignment]
    InvalidToken = Exception  # type: ignore[assignment,misc]
    _HAS_FERNET = False

try:
    import tkinter as tk
    from tkinter import messagebox, ttk

    _HAS_TK = True
except Exception:  # pragma: no cover - headless Linux without python3-tk
    tk = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    _HAS_TK = False


VALID_REGIONS = ("china", "global")
DEFAULT_CAPABILITIES = ["chrome_cdp", "mobile_emu"]
DEFAULT_CONFIG_PATH = Path.home() / ".omnimedia" / "agent_config.json"


def resolve_config_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path).expanduser()
    env_override = os.environ.get("OMNI_AGENT_CONFIG_PATH", "").strip()
    if env_override:
        return Path(env_override).expanduser()
    return DEFAULT_CONFIG_PATH


def _derive_fernet_key() -> bytes:
    """Derive a stable per-machine/user Fernet key (or use explicit OMNI_AGENT_CONFIG_SECRET)."""
    explicit = os.environ.get("OMNI_AGENT_CONFIG_SECRET", "").strip()
    if explicit:
        seed = explicit.encode("utf-8")
    else:
        identity = f"omnimedia-agent-v3:{os.path.expanduser('~')}:{socket.gethostname()}:{platform.system()}"
        seed = identity.encode("utf-8")
    digest = hashlib.sha256(seed).digest()
    return base64.urlsafe_b64encode(digest)


def _encrypt_token(token: str) -> tuple[str, bool]:
    if not token:
        return "", False
    if _HAS_FERNET and Fernet is not None:
        fernet = Fernet(_derive_fernet_key())
        return fernet.encrypt(token.encode("utf-8")).decode("ascii"), True
    return token, False


def _decrypt_token(raw: str, encrypted: bool) -> str:
    if not raw:
        return ""
    if encrypted and _HAS_FERNET and Fernet is not None:
        try:
            fernet = Fernet(_derive_fernet_key())
            return fernet.decrypt(raw.encode("ascii")).decode("utf-8")
        except InvalidToken:
            return ""
    return raw


@dataclass
class AgentConfig:
    server_url: str = "http://127.0.0.1:8000"
    pairing_token: str = ""
    region: str = "china"
    capabilities: list[str] = field(default_factory=lambda: list(DEFAULT_CAPABILITIES))
    auto_start: bool = False
    node_name: str = field(default_factory=lambda: socket.gethostname())
    updated_at: str = ""

    def validate(self) -> list[str]:
        errors: list[str] = []
        url = (self.server_url or "").strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            errors.append(f"server_url must start with http:// or https:// (got: {url!r})")
        if self.region not in VALID_REGIONS:
            errors.append(f"region must be one of {VALID_REGIONS} (got: {self.region!r})")
        if not self.capabilities or not all(isinstance(c, str) and c.strip() for c in self.capabilities):
            errors.append("capabilities must contain at least one non-empty capability string")
        return errors

    def normalized(self) -> "AgentConfig":
        caps = [c.strip() for c in self.capabilities if isinstance(c, str) and c.strip()]
        if not caps:
            caps = list(DEFAULT_CAPABILITIES)
        region = self.region.strip().lower() if self.region else "china"
        if region not in VALID_REGIONS:
            raise ValueError(f"Unsupported region {region!r}; expected one of {VALID_REGIONS}")
        server_url = (self.server_url or "http://127.0.0.1:8000").strip().rstrip("/")
        if not (server_url.startswith("http://") or server_url.startswith("https://")):
            raise ValueError(f"Invalid server_url {server_url!r}; must begin with http:// or https://")
        return AgentConfig(
            server_url=server_url,
            pairing_token=(self.pairing_token or "").strip(),
            region=region,
            capabilities=caps,
            auto_start=bool(self.auto_start),
            node_name=(self.node_name or socket.gethostname()).strip(),
            updated_at=self.updated_at or datetime.now(timezone.utc).isoformat(),
        )

    def masked_token(self) -> str:
        tok = self.pairing_token or ""
        if not tok:
            return "(not set)"
        if len(tok) <= 8:
            return "*" * len(tok)
        return f"{tok[:4]}...{tok[-4:]}"

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "server_url": self.server_url,
            "pairing_token_masked": self.masked_token(),
            "has_pairing_token": bool(self.pairing_token),
            "region": self.region,
            "capabilities": list(self.capabilities),
            "auto_start": self.auto_start,
            "node_name": self.node_name,
            "updated_at": self.updated_at,
        }


def save_config(cfg: AgentConfig, path: str | Path | None = None) -> Path:
    """Validate and save AgentConfig to `~/.omnimedia/agent_config.json` (0600 permissions)."""
    norm = cfg.normalized()
    norm.updated_at = datetime.now(timezone.utc).isoformat()
    target = resolve_config_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    enc_token, is_encrypted = _encrypt_token(norm.pairing_token)
    payload: dict[str, Any] = {
        "schema_version": "3.0",
        "server_url": norm.server_url,
        "region": norm.region,
        "capabilities": norm.capabilities,
        "auto_start": norm.auto_start,
        "node_name": norm.node_name,
        "token_encrypted": is_encrypted,
        "pairing_token_enc": enc_token if is_encrypted else "",
        "pairing_token": "" if is_encrypted else enc_token,
        "updated_at": norm.updated_at,
    }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def load_config(path: str | Path | None = None) -> AgentConfig:
    """Load AgentConfig from disk, falling back to environment defaults if missing."""
    target = resolve_config_path(path)
    if not target.is_file():
        caps_env = os.environ.get("OMNI_AGENT_CAPABILITIES", ",".join(DEFAULT_CAPABILITIES))
        caps = [c.strip() for c in caps_env.split(",") if c.strip()] or list(DEFAULT_CAPABILITIES)
        region = os.environ.get("OMNI_AGENT_REGION", "china").strip().lower()
        if region not in VALID_REGIONS:
            region = "china"
        return AgentConfig(
            server_url=os.environ.get("OMNI_SERVER_URL", "http://127.0.0.1:8000").rstrip("/"),
            pairing_token=os.environ.get("OMNI_PAIRING_TOKEN", ""),
            region=region,
            capabilities=caps,
            auto_start=False,
            node_name=socket.gethostname(),
            updated_at="",
        )

    data = json.loads(target.read_text(encoding="utf-8"))
    is_encrypted = bool(data.get("token_encrypted", False))
    raw_token = data.get("pairing_token_enc") if is_encrypted else data.get("pairing_token", "")
    token = _decrypt_token(str(raw_token or ""), is_encrypted)
    if not token and data.get("pairing_token"):
        token = str(data.get("pairing_token", ""))

    caps_raw = data.get("capabilities", DEFAULT_CAPABILITIES)
    if isinstance(caps_raw, str):
        caps = [c.strip() for c in caps_raw.split(",") if c.strip()]
    elif isinstance(caps_raw, list):
        caps = [str(c).strip() for c in caps_raw if str(c).strip()]
    else:
        caps = list(DEFAULT_CAPABILITIES)

    region = str(data.get("region", "china")).strip().lower()
    if region not in VALID_REGIONS:
        region = "china"

    return AgentConfig(
        server_url=str(data.get("server_url", "http://127.0.0.1:8000")).rstrip("/"),
        pairing_token=token,
        region=region,
        capabilities=caps or list(DEFAULT_CAPABILITIES),
        auto_start=bool(data.get("auto_start", False)),
        node_name=str(data.get("node_name", socket.gethostname())),
        updated_at=str(data.get("updated_at", "")),
    )


def check_server_health(server_url: str, timeout: float = 5.0) -> dict[str, Any]:
    """Ping the Control Plane `/api/health` endpoint and return structured diagnostics."""
    health_url = f"{server_url.rstrip('/')}/api/health"
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(health_url)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        payload: dict[str, Any] | None = None
        try:
            payload = resp.json()
        except Exception:
            payload = None
        ok = resp.status_code == 200 and (payload is None or payload.get("status", "ok") == "ok")
        return {
            "ok": ok,
            "url": health_url,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "payload": payload,
            "error": "" if ok else f"HTTP {resp.status_code}",
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return {
            "ok": False,
            "url": health_url,
            "status_code": None,
            "latency_ms": latency_ms,
            "payload": None,
            "error": str(exc),
        }


def load_executor_agent_class():
    """Dynamically load `ExecutorAgent` from sibling `executor-agent/agent.py`."""
    agent_path = Path(__file__).resolve().with_name("agent.py")
    if not agent_path.is_file():
        raise FileNotFoundError(f"Executor agent script not found at {agent_path}")
    spec = importlib.util.spec_from_file_location("omni_executor_agent_mod", str(agent_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to create module spec for {agent_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ExecutorAgent


def is_display_available() -> bool:
    """Return True when a graphical display session and tkinter are both available."""
    if not _HAS_TK:
        return False
    sys_name = platform.system()
    if sys_name in {"Darwin", "Windows"}:
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def format_status(
    cfg: AgentConfig,
    *,
    health: dict[str, Any] | None = None,
    config_path: Path | None = None,
    running: bool = False,
) -> str:
    """Format a human-readable diagnostic status summary for CLI or tray tooltips."""
    cfg_file = resolve_config_path(config_path)
    lines = [
        "OmniMedia Studio v3.0 — Executor Agent Status",
        "-" * 50,
        f"Config File   : {cfg_file} ({'exists' if cfg_file.is_file() else 'defaults'})",
        f"Node Name     : {cfg.node_name}",
        f"Server URL    : {cfg.server_url}",
        f"Pairing Token : {cfg.masked_token()}",
        f"Region        : {cfg.region}",
        f"Capabilities  : {', '.join(cfg.capabilities)}",
        f"Auto-Start    : {'enabled' if cfg.auto_start else 'disabled'}",
        f"GUI Available : {'yes' if is_display_available() else 'no (headless)'}",
        f"Agent State   : {'running' if running else 'standby'}",
    ]
    if health is not None:
        state_str = (
            f"REACHABLE ({health.get('latency_ms', 0)} ms, HTTP {health.get('status_code')})"
            if health.get("ok")
            else f"UNREACHABLE ({health.get('error') or 'unknown error'})"
        )
        lines.append(f"Control Plane : {state_str}")
    return "\n".join(lines)


def run_headless_agent(cfg: AgentConfig) -> int:
    """Launch `ExecutorAgent` in foreground headless mode with clean signal handling."""
    norm = cfg.normalized()
    if not norm.pairing_token:
        print("[omni-tray] Error: pairing_token is empty. Run --write-config --token <TOKEN> first.", file=sys.stderr)
        return 2

    agent_cls = load_executor_agent_class()
    agent = agent_cls(
        server_url=norm.server_url,
        pairing_token=norm.pairing_token,
        region=norm.region,
        capabilities=norm.capabilities,
    )

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, agent.stop)
        except (NotImplementedError, ValueError):
            pass

    print(
        f"[omni-tray] Starting headless ExecutorAgent -> {norm.server_url} "
        f"(region={norm.region}, caps={','.join(norm.capabilities)})",
        flush=True,
    )
    try:
        loop.run_until_complete(agent.run_forever())
    finally:
        loop.close()
    return 0


class AgentTrayGUI:
    """Desktop visual pairing wizard & status dashboard using tkinter."""

    def __init__(self, config_path: Path | None = None) -> None:
        if not is_display_available() or tk is None or ttk is None:
            raise RuntimeError("Graphical display or tkinter is not available; run with --headless or --status.")
        self.config_path = resolve_config_path(config_path)
        self.cfg = load_config(self.config_path)
        self._agent = None
        self._agent_loop: asyncio.AbstractEventLoop | None = None
        self._agent_thread: threading.Thread | None = None
        self._running = False

        self.root = tk.Tk()
        self.root.title("OmniMedia Studio v3.0 — Executor Agent")
        self.root.geometry("540x430")
        self.root.resizable(False, False)

        self.var_server = tk.StringVar(value=self.cfg.server_url)
        self.var_token = tk.StringVar(value=self.cfg.pairing_token)
        self.var_region = tk.StringVar(value=self.cfg.region)
        self.var_caps = tk.StringVar(value=",".join(self.cfg.capabilities))
        self.var_autostart = tk.BooleanVar(value=self.cfg.auto_start)
        self.var_status = tk.StringVar(value="Standby — Ready to pair with Control Plane")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        assert ttk is not None and tk is not None
        frame = ttk.Frame(self.root, padding=18)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="OmniMedia Executor Agent v3.0", font=("TkDefaultFont", 14, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        rows = [
            ("Control Plane URL:", self.var_server, False),
            ("Pairing Token:", self.var_token, True),
            ("Capabilities (CSV):", self.var_caps, False),
        ]
        for idx, (label, var, is_secret) in enumerate(rows, start=1):
            ttk.Label(frame, text=label).grid(row=idx, column=0, sticky="w", pady=6)
            entry = ttk.Entry(frame, textvariable=var, width=42, show="*" if is_secret else "")
            entry.grid(row=idx, column=1, sticky="ew", pady=6)

        ttk.Label(frame, text="Geo Region:").grid(row=4, column=0, sticky="w", pady=6)
        region_cb = ttk.Combobox(frame, textvariable=self.var_region, values=list(VALID_REGIONS), state="readonly")
        region_cb.grid(row=4, column=1, sticky="ew", pady=6)

        ttk.Checkbutton(frame, text="Launch automatically on desktop login", variable=self.var_autostart).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=8
        )

        btn_bar = ttk.Frame(frame)
        btn_bar.grid(row=6, column=0, columnspan=2, sticky="ew", pady=12)
        ttk.Button(btn_bar, text="Save Config", command=self._handle_save).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(btn_bar, text="Ping /api/health", command=self._handle_ping).pack(side=tk.LEFT, padx=(0, 8))
        self.btn_toggle = ttk.Button(btn_bar, text="Start Agent", command=self._handle_toggle_agent)
        self.btn_toggle.pack(side=tk.RIGHT)

        status_box = ttk.LabelFrame(frame, text="Live Node Diagnostics", padding=10)
        status_box.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(status_box, textvariable=self.var_status, wraplength=470, justify="left").pack(anchor="w")
        frame.columnconfigure(1, weight=1)

    def _collect_config(self) -> AgentConfig:
        caps = [c.strip() for c in self.var_caps.get().split(",") if c.strip()]
        return AgentConfig(
            server_url=self.var_server.get().strip(),
            pairing_token=self.var_token.get().strip(),
            region=self.var_region.get().strip() or "china",
            capabilities=caps or list(DEFAULT_CAPABILITIES),
            auto_start=bool(self.var_autostart.get()),
            node_name=self.cfg.node_name,
        ).normalized()

    def _handle_save(self) -> None:
        try:
            self.cfg = self._collect_config()
            saved = save_config(self.cfg, self.config_path)
            self.var_status.set(f"Saved encrypted config to {saved}")
        except Exception as exc:
            if messagebox is not None:
                messagebox.showerror("Invalid Configuration", str(exc))
            self.var_status.set(f"Config error: {exc}")

    def _handle_ping(self) -> None:
        url = self.var_server.get().strip()
        self.var_status.set(f"Pinging {url}/api/health ...")

        def _worker() -> None:
            res = check_server_health(url)
            msg = (
                f"Connected: {res['url']} ({res['latency_ms']} ms, HTTP {res['status_code']})"
                if res["ok"]
                else f"Unreachable: {res['url']} ({res['error']})"
            )
            self.root.after(0, lambda: self.var_status.set(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _handle_toggle_agent(self) -> None:
        if self._running:
            self._stop_agent()
        else:
            self._start_agent()

    def _start_agent(self) -> None:
        try:
            self.cfg = self._collect_config()
            if not self.cfg.pairing_token:
                raise ValueError("Pairing token is required before starting the Executor Agent.")
            save_config(self.cfg, self.config_path)
            agent_cls = load_executor_agent_class()
            self._agent = agent_cls(
                server_url=self.cfg.server_url,
                pairing_token=self.cfg.pairing_token,
                region=self.cfg.region,
                capabilities=self.cfg.capabilities,
            )
        except Exception as exc:
            if messagebox is not None:
                messagebox.showerror("Startup Failed", str(exc))
            self.var_status.set(f"Startup failed: {exc}")
            return

        self._running = True
        self.btn_toggle.configure(text="Stop Agent")
        self.var_status.set(f"Running — Connected to {self.cfg.server_url} ({self.cfg.region})")

        def _runner() -> None:
            loop = asyncio.new_event_loop()
            self._agent_loop = loop
            asyncio.set_event_loop(loop)
            try:
                assert self._agent is not None
                loop.run_until_complete(self._agent.run_forever())
            finally:
                loop.close()
                self._running = False
                self.root.after(0, lambda: self.btn_toggle.configure(text="Start Agent"))

        self._agent_thread = threading.Thread(target=_runner, daemon=True)
        self._agent_thread.start()

    def _stop_agent(self) -> None:
        if self._agent is not None and self._agent_loop is not None:
            self._agent_loop.call_soon_threadsafe(self._agent.stop)
        self._running = False
        self.btn_toggle.configure(text="Start Agent")
        self.var_status.set("Stopped — Standby")

    def _on_close(self) -> None:
        self._stop_agent()
        self.root.destroy()

    def run(self) -> int:
        self.root.mainloop()
        return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tray_app.py",
        description="OmniMedia Studio v3.0 Executor Agent Tray & Headless CLI Wrapper",
    )
    parser.add_argument("--config", default=None, help="Override config file path (default ~/.omnimedia/agent_config.json)")
    parser.add_argument("--server", default=None, help="Control Plane URL (e.g. https://omni.example.com)")
    parser.add_argument("--token", default=None, help="Executor node pairing token")
    parser.add_argument("--region", choices=VALID_REGIONS, default=None, help="Agent geographic region")
    parser.add_argument("--capabilities", default=None, help="Comma-separated capabilities (e.g. chrome_cdp,mobile_emu)")
    parser.add_argument("--auto-start", dest="auto_start", action="store_true", default=None, help="Enable auto-start flag")
    parser.add_argument("--no-auto-start", dest="auto_start", action="store_false", help="Disable auto-start flag")
    parser.add_argument("--write-config", action="store_true", help="Write updated configuration to disk and exit")
    parser.add_argument("--status", action="store_true", help="Print agent configuration & status diagnostics")
    parser.add_argument("--check-server", action="store_true", help="Ping Control Plane /api/health and exit with status code")
    parser.add_argument("--headless", action="store_true", help="Run ExecutorAgent directly in headless CLI mode")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Emit machine-readable JSON output")
    return parser


def _merge_cli_overrides(cfg: AgentConfig, args: argparse.Namespace) -> AgentConfig:
    if args.server is not None:
        cfg.server_url = args.server
    if args.token is not None:
        cfg.pairing_token = args.token
    if args.region is not None:
        cfg.region = args.region
    if args.capabilities is not None:
        cfg.capabilities = [c.strip() for c in args.capabilities.split(",") if c.strip()]
    if args.auto_start is not None:
        cfg.auto_start = bool(args.auto_start)
    return cfg.normalized()


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    cfg_path = resolve_config_path(args.config)
    cfg = load_config(cfg_path)
    cfg = _merge_cli_overrides(cfg, args)

    if args.write_config:
        saved = save_config(cfg, cfg_path)
        if args.as_json:
            print(json.dumps({"ok": True, "config_path": str(saved), "config": cfg.to_public_dict()}, ensure_ascii=False))
        else:
            print(f"[omni-tray] Configuration saved to {saved}")
            print(format_status(cfg, config_path=saved))
        return 0

    if args.check_server:
        health = check_server_health(cfg.server_url)
        if args.as_json:
            print(json.dumps(health, ensure_ascii=False))
        else:
            print(format_status(cfg, health=health, config_path=cfg_path))
        return 0 if health["ok"] else 1

    if args.status:
        if args.as_json:
            payload = {
                "config_path": str(cfg_path),
                "config_exists": cfg_path.is_file(),
                "display_available": is_display_available(),
                "config": cfg.to_public_dict(),
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(format_status(cfg, config_path=cfg_path))
        return 0

    if args.headless:
        return run_headless_agent(cfg)

    # Default interactive mode: launch GUI if display exists, otherwise print status gracefully
    if is_display_available():
        return AgentTrayGUI(config_path=cfg_path).run()

    print("[omni-tray] No graphical DISPLAY detected; printing status (use --headless to run daemon).")
    print(format_status(cfg, config_path=cfg_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
