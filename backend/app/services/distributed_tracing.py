"""Bounded, privacy-safe distributed trace correlation."""
from __future__ import annotations

import re
import secrets
import threading
import time
from collections import deque
from contextvars import ContextVar
from typing import Any

TRACEPARENT_RE = re.compile(
    r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$"
)

_current_trace: ContextVar[dict | None] = ContextVar("kshemos_trace", default=None)
_lock = threading.RLock()
_spans = deque(maxlen=10000)
_dependencies = {
    "api": {"depends_on": ["persistence", "security"], "owner": "platform"},
    "persistence": {"depends_on": [], "owner": "data"},
    "security": {"depends_on": ["persistence"], "owner": "security"},
    "queue": {"depends_on": ["persistence"], "owner": "platform"},
    "worker": {"depends_on": ["queue", "persistence"], "owner": "platform"},
}


def new_id(length: int) -> str:
    return secrets.token_hex(length // 2)


def parse_traceparent(value: str | None) -> dict | None:
    if not value:
        return None
    match = TRACEPARENT_RE.fullmatch(value.strip().lower())
    if not match:
        return None
    trace_id, parent_id, flags = match.groups()
    if trace_id == "0" * 32 or parent_id == "0" * 16:
        return None
    return {"trace_id": trace_id, "parent_span_id": parent_id,
            "sampled": bool(int(flags, 16) & 1)}


def start_trace(traceparent: str | None = None) -> dict:
    parent = parse_traceparent(traceparent)
    return {
        "trace_id": parent["trace_id"] if parent else new_id(32),
        "parent_span_id": parent["parent_span_id"] if parent else None,
        "span_id": new_id(16),
        "sampled": parent["sampled"] if parent else True,
    }


def format_traceparent(trace: dict) -> str:
    """Format a trace context dictionary as a W3C traceparent header."""
    flags = "01" if trace.get("sampled", True) else "00"
    return f"00-{trace['trace_id']}-{trace['span_id']}-{flags}"


def start_child_span(parent: dict | None = None) -> dict:
    """Create a child span inheriting the active or provided trace_id."""
    active = parent if parent is not None else current_trace()
    if not active:
        return start_trace()
    return {
        "trace_id": active["trace_id"],
        "parent_span_id": active["span_id"],
        "span_id": new_id(16),
        "sampled": bool(active.get("sampled", True)),
    }


def resolve_correlation_id(header_value: str | None, trace: dict) -> str:
    """Return a sanitized X-Correlation-ID or fall back to the active trace_id."""
    if header_value:
        cleaned = re.sub(r"[^a-zA-Z0-9._-]", "", header_value.strip())[:64]
        if cleaned:
            return cleaned
    return trace["trace_id"]


def export_spans(
    *,
    tenant_id: str | None = None,
    is_admin: bool = False,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Export bounded JSON-serializable span records from the in-memory ring buffer."""
    return search_traces(
        tenant_id=tenant_id,
        is_admin=is_admin,
        limit=limit,
    )


def current_trace() -> dict | None:
    value = _current_trace.get()
    return dict(value) if value else None


def set_current_trace(value: dict):
    return _current_trace.set(value)


def reset_current_trace(token):
    _current_trace.reset(token)


def record_span(
    trace: dict,
    *,
    service: str,
    operation: str,
    status: str = "ok",
    duration_ms: float = 0,
    tenant_id: str | None = None,
    attributes: dict[str, Any] | None = None,
):
    # Only explicitly approved, bounded attributes are retained.
    safe_attributes = {}
    allowed = {"route", "method", "dependency", "http_status", "operation"}
    for key, value in (attributes or {}).items():
        if key in allowed and isinstance(value, (str, int, float, bool)):
            safe_attributes[key] = str(value)[:120]

    if not trace.get("sampled") and status != "error":
        return

    item = {
        "trace_id": trace["trace_id"],
        "span_id": trace["span_id"],
        "parent_span_id": trace.get("parent_span_id"),
        "service": str(service)[:80],
        "operation": str(operation)[:120],
        "status": status if status in {"ok", "error"} else "error",
        "duration_ms": max(0.0, min(float(duration_ms), 300000.0)),
        "tenant_id": tenant_id,
        "timestamp": int(time.time() * 1000),
        "attributes": safe_attributes,
    }
    with _lock:
        _spans.append(item)


def search_traces(
    *,
    tenant_id: str | None,
    is_admin: bool = False,
    trace_id: str | None = None,
    service: str | None = None,
    operation: str | None = None,
    status: str | None = None,
    limit: int = 100,
):
    limit = max(1, min(int(limit), 200))
    with _lock:
        items = list(_spans)

    results = []
    for item in reversed(items):
        if not is_admin and item["tenant_id"] != tenant_id:
            continue
        if trace_id and item["trace_id"] != trace_id:
            continue
        if service and item["service"] != service:
            continue
        if operation and item["operation"] != operation:
            continue
        if status and item["status"] != status:
            continue
        results.append(dict(item))
        if len(results) >= limit:
            break
    return results


def dependency_health(*, tenant_id: str | None = None, is_admin: bool = False):
    with _lock:
        spans = list(_spans)

    if not is_admin:
        spans = [s for s in spans if s["tenant_id"] == tenant_id]

    now = int(time.time() * 1000)
    result = []
    for name, metadata in _dependencies.items():
        recent = [
            span for span in spans
            if span["service"] == name and now - span["timestamp"] <= 300000
        ]
        errors = sum(span["status"] == "error" for span in recent)
        count = len(recent)
        result.append({
            "service": name,
            "owner": metadata["owner"],
            "depends_on": metadata["depends_on"],
            "requests_5m": count,
            "error_rate": round(errors / count, 4) if count else None,
            "average_latency_ms": (
                round(sum(s["duration_ms"] for s in recent) / count, 2)
                if count else None
            ),
            "health": (
                "unhealthy" if count and errors / count >= 0.5
                else "healthy" if count else "unknown"
            ),
        })
    return {"services": result, "generated_at": now}


def clear_state():
    with _lock:
        _spans.clear()
