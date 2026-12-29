"""Deterministic SIM-swap & silent call-forwarding (*21#/*401#) risk correlation engine."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

_FORWARDING_CODE_RE = re.compile(r"(?:\*{1,2}(?:21|61|62|67|401|402)(?:\*[^#]+)?#?)")


def _parse_utc(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def correlate_sim_and_forwarding(
    events: list[dict[str, Any]],
    *,
    window_minutes: int = 120,
) -> dict[str, Any]:
    """Correlate SIM-swap, USSD call-forwarding, and banking/OTP events within a UTC time window."""
    if window_minutes < 1:
        raise ValueError("window_minutes must be >= 1")

    seen_ids: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for idx, ev in enumerate(events or []):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("event_id") or f"ev-{idx}")
        if eid in seen_ids:
            continue
        seen_ids.add(eid)
        ev_type = str(ev.get("event_type") or "").strip().lower()
        code = str(ev.get("ussd_code") or ev.get("code") or "").strip()
        ts = _parse_utc(ev.get("timestamp"))
        normalized.append({"event_id": eid, "event_type": ev_type, "code": code, "timestamp": ts})

    sim_events = [e for e in normalized if e["event_type"] in {"sim_swap", "sim_change", "esim_transfer", "network_drop"}]
    fwd_events = [
        e
        for e in normalized
        if e["event_type"] in {"call_forwarding", "ussd_forwarding"} or bool(_FORWARDING_CODE_RE.search(e["code"]))
    ]
    banking_events = [
        e for e in normalized if e["event_type"] in {"otp_interception", "otp_failure", "high_value_transfer", "banking_login"}
    ]

    score = 0
    reasons: list[str] = []
    if sim_events:
        score += 35
        reasons.append("sim_swap_indicator")
    if fwd_events:
        score += 35
        reasons.append("silent_call_forwarding_indicator")
    if banking_events:
        score += 20
        reasons.append("banking_or_otp_anomaly")

    correlated_pair = False
    if sim_events and fwd_events:
        window_s = window_minutes * 60.0
        for s in sim_events:
            for f in fwd_events:
                if s["timestamp"] is None or f["timestamp"] is None:
                    correlated_pair = True
                elif abs((f["timestamp"] - s["timestamp"]).total_seconds()) <= window_s:
                    correlated_pair = True
        if correlated_pair:
            score += 25
            reasons.append("temporal_sim_swap_plus_forwarding")

    risk_score = min(100, score)
    if risk_score >= 70:
        severity = "critical"
        remediation = [
            "Dial ##002# (GSM) or *413 (Jio) immediately to cancel all call forwarding.",
            "Contact telecom provider to verify SIM status and place a temporary SIM-swap lock.",
            "Alert your bank to freeze outbound UPI/netbanking until verified.",
        ]
    elif risk_score >= 40:
        severity = "high"
        remediation = [
            "Check active call forwarding using *#21#.",
            "Confirm recent SIM or eSIM changes directly with your carrier.",
        ]
    else:
        severity = "low"
        remediation = ["Continue monitoring carrier alerts and OTP notifications."]

    return {
        "risk_score": risk_score,
        "severity": severity,
        "correlated_pair": correlated_pair,
        "event_counts": {
            "sim_events": len(sim_events),
            "forwarding_events": len(fwd_events),
            "banking_events": len(banking_events),
        },
        "window_minutes": window_minutes,
        "reasons": reasons,
        "remediation_steps": remediation,
        "uncertainty_note": "Risk correlation indicator only; an individual signal does not prove account compromise.",
    }
