"""Bounded, privacy-safe Content Security Policy (CSP) violation reporting endpoint."""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
import threading
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.security import Principal, require_principal_roles

router = APIRouter(prefix="/api/security/csp-report", tags=["Security Headers & CSP"])

MAX_REPORT_BYTES = 8192
MAX_STORED_REPORTS = 500
MAX_BATCH_REPORTS = 20
MAX_DIRECTIVE_LEN = 128
MAX_URI_LEN = 256
MAX_RAW_URI_LEN = 2048

_OPAQUE_SCHEMES = frozenset(
    {
        "about",
        "blob",
        "data",
        "file",
        "filesystem",
        "javascript",
        "mailto",
        "srcdoc",
        "vbscript",
    }
)
_VALID_DISPOSITIONS = frozenset({"enforce", "report"})
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")

_lock = threading.RLock()
_reports: deque[dict[str, Any]] = deque(maxlen=MAX_STORED_REPORTS)


def _strip_control_chars(value: str) -> str:
    return _CONTROL_CHARS_RE.sub("", value).strip()


def _clean_optional_str(value: Any, *, field_name: str, max_len: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise HTTPException(
            status_code=400,
            detail=f"CSP report field '{field_name}' must be a string",
        )
    return _strip_control_chars(value)[:max_len]


def _strip_query(uri: str) -> str:
    """Remove credentials, query strings, fragments, and opaque URI payloads."""
    if not uri or not isinstance(uri, str):
        return ""

    cleaned = _strip_control_chars(uri)
    if not cleaned:
        return ""

    try:
        parts = urlsplit(cleaned)
    except ValueError:
        return ""

    scheme = parts.scheme.lower()
    if scheme in _OPAQUE_SCHEMES:
        return scheme

    if parts.netloc:
        try:
            port = parts.port
        except ValueError:
            return ""
        hostname = parts.hostname
        if not hostname:
            return ""
        host = f"[{hostname}]" if ":" in hostname else hostname
        authority = f"{host}:{port}" if port is not None else host
        if scheme:
            return f"{scheme}://{authority}{parts.path}"
        return f"//{authority}{parts.path}"

    if scheme:
        return scheme

    return parts.path


async def _read_bounded_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header",
            ) from exc
        if declared_length < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header",
            )
        if declared_length > MAX_REPORT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="CSP report payload exceeds 8KB limit",
            )

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total_bytes += len(chunk)
        if total_bytes > MAX_REPORT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="CSP report payload exceeds 8KB limit",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _normalize_report(report: Any, *, reporting_api: bool = False) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise HTTPException(status_code=400, detail="CSP report entry must be an object")

    if reporting_api:
        effective_directive = _clean_optional_str(
            report.get("effectiveDirective"),
            field_name="effectiveDirective",
            max_len=MAX_DIRECTIVE_LEN,
        )
        violated_raw = report.get("violatedDirective")
        violated_directive = (
            _clean_optional_str(
                violated_raw,
                field_name="violatedDirective",
                max_len=MAX_DIRECTIVE_LEN,
            )
            if violated_raw is not None
            else effective_directive
        )
        blocked_raw = _clean_optional_str(
            report.get("blockedURL"),
            field_name="blockedURL",
            max_len=MAX_RAW_URI_LEN,
        )
        document_raw = _clean_optional_str(
            report.get("documentURL"),
            field_name="documentURL",
            max_len=MAX_RAW_URI_LEN,
        )
    else:
        violated_directive = _clean_optional_str(
            report.get("violated-directive"),
            field_name="violated-directive",
            max_len=MAX_DIRECTIVE_LEN,
        )
        effective_directive = _clean_optional_str(
            report.get("effective-directive"),
            field_name="effective-directive",
            max_len=MAX_DIRECTIVE_LEN,
        )
        blocked_raw = _clean_optional_str(
            report.get("blocked-uri"),
            field_name="blocked-uri",
            max_len=MAX_RAW_URI_LEN,
        )
        document_raw = _clean_optional_str(
            report.get("document-uri"),
            field_name="document-uri",
            max_len=MAX_RAW_URI_LEN,
        )

    disposition_raw = _clean_optional_str(
        report.get("disposition"),
        field_name="disposition",
        max_len=32,
    ).lower()
    disposition = disposition_raw if disposition_raw in _VALID_DISPOSITIONS else ""

    blocked_uri = _strip_query(blocked_raw)[:MAX_URI_LEN]
    document_uri = _strip_query(document_raw)[:MAX_URI_LEN]

    if not any((violated_directive, effective_directive, blocked_uri)):
        raise HTTPException(
            status_code=400,
            detail="CSP report must include a directive or blocked URI",
        )

    return {
        "violated_directive": violated_directive,
        "effective_directive": effective_directive,
        "blocked_uri": blocked_uri,
        "document_uri": document_uri,
        "disposition": disposition,
        "received_at": datetime.now(timezone.utc).isoformat(),
    }


def _extract_reports(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        report = payload.get("csp-report")
        if not isinstance(report, dict):
            raise HTTPException(status_code=400, detail="Missing 'csp-report' object")
        return [_normalize_report(report, reporting_api=False)]

    if isinstance(payload, list):
        if not payload:
            raise HTTPException(status_code=400, detail="Empty CSP report batch")
        if len(payload) > MAX_BATCH_REPORTS:
            raise HTTPException(
                status_code=400,
                detail=f"CSP report batch exceeds {MAX_BATCH_REPORTS} entries",
            )

        extracted: list[dict[str, Any]] = []
        for entry in payload:
            if not isinstance(entry, dict):
                raise HTTPException(
                    status_code=400,
                    detail="Each Reporting API entry must be an object",
                )
            if entry.get("type") != "csp-violation":
                continue
            body = entry.get("body")
            if not isinstance(body, dict):
                raise HTTPException(
                    status_code=400,
                    detail="Reporting API csp-violation entry is missing 'body' object",
                )
            extracted.append(_normalize_report(body, reporting_api=True))

        if not extracted:
            raise HTTPException(
                status_code=400,
                detail="No 'csp-violation' entries found in report batch",
            )
        return extracted

    raise HTTPException(status_code=400, detail="Invalid CSP report payload")


def reset_reports() -> None:
    """Clear in-memory CSP reports (intended for isolated tests)."""
    with _lock:
        _reports.clear()


@router.post("")
async def ingest_csp_report(request: Request):
    raw = await _read_bounded_body(request)
    if not raw.strip():
        raise HTTPException(status_code=400, detail="Empty CSP report payload")

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON CSP report") from exc

    sanitized_entries = _extract_reports(payload)
    with _lock:
        _reports.extend(sanitized_entries)
    return {"accepted": True, "ingested": len(sanitized_entries)}


@router.get("")
def list_csp_reports(
    limit: int = Query(default=50, ge=1, le=MAX_STORED_REPORTS),
    _principal: Principal = Depends(require_principal_roles("admin")),
):
    with _lock:
        recent = list(_reports)[-limit:]
        return {
            "count": len(_reports),
            "reports": [deepcopy(entry) for entry in recent],
        }