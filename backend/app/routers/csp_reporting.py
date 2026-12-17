"""Bounded, privacy-safe Content Security Policy (CSP) violation reporting endpoint."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/security/csp-report", tags=["Security Headers & CSP"])

MAX_REPORT_BYTES = 8192
_lock = threading.RLock()
_reports: list[dict[str, Any]] = []


def _strip_query(uri: str) -> str:
    if not uri:
        return ""
    parts = urlsplit(uri)
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.scheme and parts.netloc else parts.path


@router.post("")
async def ingest_csp_report(request: Request):
    raw = await request.body()
    if len(raw) > MAX_REPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSP report payload exceeds 8KB limit")
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON CSP report") from exc

    report = payload.get("csp-report") if isinstance(payload, dict) else None
    if not isinstance(report, dict):
        raise HTTPException(status_code=400, detail="Missing 'csp-report' object")

    sanitized = {
        "violated_directive": str(report.get("violated-directive") or "")[:128],
        "effective_directive": str(report.get("effective-directive") or "")[:128],
        "blocked_uri": _strip_query(str(report.get("blocked-uri") or ""))[:256],
        "document_uri": _strip_query(str(report.get("document-uri") or ""))[:256],
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    with _lock:
        _reports.append(sanitized)
        if len(_reports) > 500:
            del _reports[: len(_reports) - 500]
    return {"accepted": True}


@router.get("")
def list_csp_reports():
    with _lock:
        return {"count": len(_reports), "reports": list(_reports[-50:])}
