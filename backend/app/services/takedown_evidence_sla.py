"""Deterministic takedown evidence packaging and registrar SLA escalation tracker.

Never represents a submitted request as a completed takedown and preserves
original evidence references with canonical SHA-256 integrity digests.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

TERMINAL_STATUSES = {"resolved", "withdrawn", "suspended"}


def _parse_iso(raw: Any, fallback: datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return fallback
    return fallback


def _canonical_sha256(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_takedown_evidence_package(
    *,
    request_id: str,
    domain: str,
    phishing_urls: list[str],
    whois_snapshot: dict[str, Any] | None = None,
    dns_records: list[dict[str, Any]] | None = None,
    abuse_contacts: list[str] | None = None,
    evidence_refs: list[str] | None = None,
    sla_hours: float = 24.0,
    submitted_at: datetime | None = None,
) -> dict[str, Any]:
    """Package WHOIS/DNS snapshots, phishing URLs, and abuse contacts with a SHA-256 digest."""
    req_id = (request_id or "").strip()
    dom = (domain or "").strip().lower()
    urls = sorted({u.strip() for u in (phishing_urls or []) if isinstance(u, str) and u.strip()})
    contacts = sorted({c.strip().lower() for c in (abuse_contacts or []) if isinstance(c, str) and c.strip()})
    refs = sorted({r.strip() for r in (evidence_refs or []) if isinstance(r, str) and r.strip()})

    if not req_id:
        raise ValueError("request_id is required.")
    if not dom or "." not in dom:
        raise ValueError("A valid domain is required.")
    if not urls:
        raise ValueError("At least one phishing_url is required to build an evidence package.")
    if sla_hours <= 0:
        raise ValueError("sla_hours must be positive.")

    sub_dt = submitted_at or datetime.now(timezone.utc)
    if sub_dt.tzinfo is None:
        sub_dt = sub_dt.replace(tzinfo=timezone.utc)
    deadline_dt = sub_dt + timedelta(hours=sla_hours)

    package_body = {
        "request_id": req_id,
        "domain": dom,
        "phishing_urls": urls,
        "whois_snapshot": whois_snapshot or {},
        "dns_records": dns_records or [],
        "abuse_contacts": contacts,
        "evidence_refs": refs,
        "submitted_at": sub_dt.isoformat(),
        "sla_deadline": deadline_dt.isoformat(),
        "sla_hours": sla_hours,
    }
    digest = _canonical_sha256(package_body)

    return {
        **package_body,
        "status": "submitted",
        "takedown_confirmed": False,
        "package_sha256": digest,
    }


def evaluate_takedown_sla(
    requests: list[dict[str, Any]],
    *,
    default_sla_hours: float = 24.0,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Flag overdue takedown requests past their registrar SLA window and transition to `escalated`."""
    if default_sla_hours <= 0:
        raise ValueError("default_sla_hours must be positive.")

    ref_dt = reference_time or datetime.now(timezone.utc)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)

    results: list[dict[str, Any]] = []
    escalated_count = 0
    already_escalated = 0

    for item in requests or []:
        if not isinstance(item, dict):
            continue
        req_id = str(item.get("request_id") or "").strip()
        if not req_id:
            continue
        current_status = str(item.get("status") or "submitted").strip().lower()
        sla_hours = float(item.get("sla_hours") or default_sla_hours)
        submitted_at = _parse_iso(item.get("submitted_at"), ref_dt)
        deadline = _parse_iso(item.get("sla_deadline"), submitted_at + timedelta(hours=sla_hours))
        overdue_hours = round((ref_dt - deadline).total_seconds() / 3600.0, 2)
        is_overdue = overdue_hours > 0

        new_status = current_status
        transition_reason = None
        if current_status in TERMINAL_STATUSES:
            transition_reason = "terminal_status"
        elif current_status == "escalated":
            already_escalated += 1
            transition_reason = "already_escalated"
        elif is_overdue:
            new_status = "escalated"
            escalated_count += 1
            transition_reason = "sla_window_exceeded"

        results.append(
            {
                "request_id": req_id,
                "domain": item.get("domain"),
                "previous_status": current_status,
                "status": new_status,
                "is_overdue": is_overdue and current_status not in TERMINAL_STATUSES,
                "overdue_hours": max(0.0, overdue_hours),
                "sla_deadline": deadline.isoformat(),
                "transition_reason": transition_reason,
            }
        )

    return {
        "evaluated_count": len(results),
        "escalated_count": escalated_count,
        "already_escalated_count": already_escalated,
        "requests": results,
    }
