"""Production ASGI Telemetry Middleware & Rolling Latency/Error Collector for OmniMedia Studio v4.0."""
from __future__ import annotations

import math
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Patterns for normalizing dynamic path parameters into canonical route templates
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_NUMERIC_RE = re.compile(r"^\d+$")
_PREFIXED_HEX_ID_RE = re.compile(r"^[a-z]{2,8}_[0-9a-fA-F]{8,}$")
_PREFIXED_ALNUM_ID_RE = re.compile(r"^[a-z]{2,8}_(?=.*\d)[A-Za-z0-9_-]{6,}$")
_SHARE_OR_KEY_TOKEN_RE = re.compile(r"^(?:shr|omni_live|omni_pair)_[A-Za-z0-9_-]{8,}$")
_LONG_HEX_RE = re.compile(r"^[0-9a-fA-F]{12,}$")
_SIGNED_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}$")
_OPAQUE_TOKEN_RE = re.compile(r"^(?=.*[0-9])(?=.*[A-Za-z])[A-Za-z0-9_-]{20,}$")

# Segments whose immediate child is always a dynamic token / slug / short code
_DYNAMIC_PARENT_SEGMENTS = frozenset({"signed", "share", "s"})


def normalize_route_path(path: str) -> str:
    """Normalize dynamic IDs and tokens in URL paths for clean route-level aggregation.

    Examples:
        /api/v3/studio/variants/var_1a2b3c4d5e6f7890/scenes -> /api/v3/studio/variants/{id}/scenes
        /api/v3/calendar/jobs/job_9988776655443322/reschedule -> /api/v3/calendar/jobs/{id}/reschedule
        /api/media/signed/eyJrIjoiLi4uIn0.abc123def456 -> /api/media/signed/{id}
    """
    clean = (path or "/").split("?", 1)[0].strip()
    if not clean.startswith("/"):
        clean = "/" + clean
    raw_segments = [seg for seg in clean.split("/") if seg]
    if not raw_segments:
        return "/"

    normalized: list[str] = []
    for idx, seg in enumerate(raw_segments):
        prev = raw_segments[idx - 1].lower() if idx > 0 else ""
        if (
            prev in _DYNAMIC_PARENT_SEGMENTS
            or _NUMERIC_RE.match(seg)
            or _UUID_RE.match(seg)
            or _PREFIXED_HEX_ID_RE.match(seg)
            or _PREFIXED_ALNUM_ID_RE.match(seg)
            or _SHARE_OR_KEY_TOKEN_RE.match(seg)
            or _LONG_HEX_RE.match(seg)
            or _SIGNED_TOKEN_RE.match(seg)
            or _OPAQUE_TOKEN_RE.match(seg)
        ):
            normalized.append("{id}")
        else:
            normalized.append(seg)
    return "/" + "/".join(normalized)


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile on an already-sorted non-empty float list."""
    if not sorted_values:
        return 0.0
    n = len(sorted_values)
    if n == 1:
        return round(sorted_values[0], 3)
    rank = (n - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(sorted_values[low], 3)
    interp = sorted_values[low] * (high - rank) + sorted_values[high] * (rank - low)
    return round(interp, 3)


class TelemetryCollector:
    """Thread/async-safe rolling ring buffer collecting HTTP request telemetry."""

    def __init__(self, maxlen: int = 500) -> None:
        self._maxlen = max(1, int(maxlen))
        self._records: deque[dict[str, Any]] = deque(maxlen=self._maxlen)
        self._lock = threading.Lock()
        self._started_monotonic = time.monotonic()
        self._started_at = datetime.now(timezone.utc)
        self._total_requests = 0
        self._total_errors = 0

    def reset(self) -> None:
        """Clear collected telemetry records and counters (useful in tests)."""
        with self._lock:
            self._records.clear()
            self._started_monotonic = time.monotonic()
            self._started_at = datetime.now(timezone.utc)
            self._total_requests = 0
            self._total_errors = 0

    def record(
        self,
        *,
        request_id: str,
        method: str,
        path: str,
        status_code: int,
        latency_ms: float,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        """Append a completed HTTP request observation to the rolling buffer."""
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        method_upper = (method or "GET").upper()
        status_int = int(status_code)
        lat_rounded = round(max(0.0, float(latency_ms)), 3)

        entry: dict[str, Any] = {
            "request_id": request_id,
            "method": method_upper,
            "path": path or "/",
            "status_code": status_int,
            "latency_ms": lat_rounded,
            "timestamp": ts,
        }
        with self._lock:
            self._records.append(entry)
            self._total_requests += 1
            if status_int >= 500:
                self._total_errors += 1
        return entry

    def recent_records(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the most recent request records (newest first)."""
        with self._lock:
            items = list(self._records)
        items.reverse()
        return items[: max(1, min(limit, self._maxlen))]

    def snapshot(self) -> dict[str, Any]:
        """Compute live SLA metrics, latency percentiles, and top 12 normalized routes."""
        with self._lock:
            records = list(self._records)
            total_requests = self._total_requests
            total_errors = self._total_errors
            uptime_seconds = round(max(0.0, time.monotonic() - self._started_monotonic), 2)
            started_at_iso = self._started_at.isoformat()

        window_size = len(records)
        if window_size == 0:
            return {
                "uptime_seconds": uptime_seconds,
                "started_at": started_at_iso,
                "total_requests": total_requests,
                "window_size": 0,
                "window_capacity": self._maxlen,
                "error_count": 0,
                "total_error_count": total_errors,
                "client_error_count": 0,
                "error_rate_pct": 0.0,
                "latency_ms": {
                    "avg": 0.0,
                    "p50": 0.0,
                    "p95": 0.0,
                    "p99": 0.0,
                    "max": 0.0,
                },
                "top_routes": [],
            }

        latencies = sorted(float(r["latency_ms"]) for r in records)
        error_count = sum(1 for r in records if int(r["status_code"]) >= 500)
        client_error_count = sum(1 for r in records if 400 <= int(r["status_code"]) < 500)
        error_rate_pct = round((error_count / window_size) * 100.0, 2)
        avg_ms = round(sum(latencies) / window_size, 3)

        route_buckets: dict[tuple[str, str], dict[str, Any]] = defaultdict(
            lambda: {"latencies": [], "error_count": 0}
        )
        for rec in records:
            method = rec["method"]
            norm_path = normalize_route_path(rec["path"])
            bucket = route_buckets[(method, norm_path)]
            bucket["latencies"].append(float(rec["latency_ms"]))
            if int(rec["status_code"]) >= 500:
                bucket["error_count"] += 1

        route_summaries: list[dict[str, Any]] = []
        for (method, norm_path), bucket in route_buckets.items():
            lats = sorted(bucket["latencies"])
            cnt = len(lats)
            route_summaries.append(
                {
                    "route": f"{method} {norm_path}",
                    "method": method,
                    "path": norm_path,
                    "count": cnt,
                    "avg_ms": round(sum(lats) / cnt, 3),
                    "p95_ms": _percentile(lats, 95.0),
                    "error_count": bucket["error_count"],
                }
            )

        # Rank busiest & slowest routes to surface hotspots
        route_summaries.sort(
            key=lambda item: (-item["count"], -item["p95_ms"], -item["avg_ms"], item["route"])
        )

        return {
            "uptime_seconds": uptime_seconds,
            "started_at": started_at_iso,
            "total_requests": total_requests,
            "window_size": window_size,
            "window_capacity": self._maxlen,
            "error_count": error_count,
            "total_error_count": total_errors,
            "client_error_count": client_error_count,
            "error_rate_pct": error_rate_pct,
            "latency_ms": {
                "avg": avg_ms,
                "p50": _percentile(latencies, 50.0),
                "p95": _percentile(latencies, 95.0),
                "p99": _percentile(latencies, 99.0),
                "max": round(latencies[-1], 3),
            },
            "top_routes": route_summaries[:12],
        }


telemetry_collector = TelemetryCollector(maxlen=500)


class TelemetryMiddleware:
    """Pure ASGI middleware injecting X-Request-ID & X-Response-Time-Ms without buffering streams.

    Because it intercepts only `http.response.start` and forwards `http.response.body`
    chunks directly to the downstream `send`, SSE and StreamingResponse endpoints stream
    in real time with zero extra buffering.
    """

    def __init__(self, app: ASGIApp, collector: TelemetryCollector | None = None) -> None:
        self.app = app
        self.collector = collector or telemetry_collector

    @staticmethod
    def _extract_request_id(scope: Scope) -> str:
        for raw_name, raw_value in scope.get("headers") or ():
            if raw_name.lower() == b"x-request-id":
                candidate = raw_value.decode("latin-1", errors="ignore").strip()
                if candidate:
                    return candidate[:128]
        return f"req_{uuid.uuid4().hex[:12]}"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._extract_request_id(scope)
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["request_id"] = request_id

        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        start_ts = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message.get("type") == "http.response.start":
                response_started = True
                status_code = int(message.get("status", 200))
                header_elapsed_ms = (time.perf_counter() - start_ts) * 1000.0
                raw_headers = list(message.get("headers") or ())
                headers = MutableHeaders(raw=raw_headers)
                headers["X-Request-ID"] = request_id
                headers["X-Response-Time-Ms"] = f"{header_elapsed_ms:.2f}"
                message["headers"] = headers.raw
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            total_elapsed_ms = (time.perf_counter() - start_ts) * 1000.0
            final_status = status_code if response_started else 500
            self.collector.record(
                request_id=request_id,
                method=method,
                path=path,
                status_code=final_status,
                latency_ms=total_elapsed_ms,
            )
