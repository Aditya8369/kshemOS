"""SIM-Swap & Account Takeover Early Warning Center service."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

VALID_EVENT_TYPES = {
    "auth_success",
    "auth_failure",
    "password_reset_request",
    "password_change",
    "account_recovery_attempt",
    "recovery_phone_change",
    "recovery_email_change",
    "new_device_login",
    "session_created",
    "session_revoked",
    "mfa_change",
    "sim_replacement_reported",
    "network_loss_reported",
    "carrier_porting_verified",
    "carrier_sim_replacement_verified",
}

VALID_VERIFICATION_STATUSES = {"user_reported", "application_generated", "verified_external"}

SIM_EVENT_TYPES = {
    "sim_replacement_reported",
    "network_loss_reported",
    "carrier_porting_verified",
    "carrier_sim_replacement_verified",
}

SENSITIVE_CHANGE_TYPES = {
    "password_change",
    "recovery_phone_change",
    "recovery_email_change",
    "mfa_change",
}

VALID_ALERT_STATUSES = {"new", "acknowledged", "under_investigation", "resolved", "dismissed"}

_LOCK = Lock()
_EVENTS: list[dict[str, Any]] = []
_EVENT_FINGERPRINTS: set[str] = set()
_ALERTS: dict[str, dict[str, Any]] = {}
_ALERT_DEDUP_KEYS: set[str] = set()


def _parse_ts(raw_ts: str | None) -> datetime:
    if not raw_ts:
        return datetime.now(timezone.utc)
    cleaned = raw_ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def reset_sim_swap_store() -> None:
    with _LOCK:
        _EVENTS.clear()
        _EVENT_FINGERPRINTS.clear()
        _ALERTS.clear()
        _ALERT_DEDUP_KEYS.clear()


def _recommendations_for_category(category: str) -> list[str]:
    if category in {"sim_swap_recovery", "connectivity_loss_login"}:
        return [
            "Contact your mobile carrier immediately through its official support channel to verify SIM replacement or porting requests.",
            "Ask your carrier to secure the mobile number and avoid sharing OTPs, SIM PINs, or passwords with anyone.",
            "Use a trusted device to review recent account logins and revoke unrecognized sessions.",
        ]
    if category in {"recovery_contact_session", "multiple_security_changes", "failures_then_new_login"}:
        return [
            "Change passwords on affected accounts immediately from a trusted device.",
            "Verify recovery phone numbers and email addresses, and review MFA settings.",
            "Revoke unrecognized active sessions and contact the service provider through official support channels.",
        ]
    return [
        "Monitor your account activity and report any unauthorized access through official channels.",
    ]


def ingest_security_event(
    user_subject: str,
    *,
    event_type: str,
    event_source: str = "user_portal",
    timestamp: str | None = None,
    verification_status: str = "user_reported",
    metadata: dict[str, Any] | None = None,
    external_ref: str | None = None,
    investigation_id: str | None = None,
) -> dict[str, Any]:
    etype = (event_type or "").strip().lower()
    if etype not in VALID_EVENT_TYPES:
        raise ValueError(f"Unsupported security event_type '{event_type}'.")
    vstatus = (verification_status or "user_reported").strip().lower()
    if vstatus not in VALID_VERIFICATION_STATUSES:
        raise ValueError(f"Unsupported verification_status '{verification_status}'.")

    dt = _parse_ts(timestamp)
    ts_iso = dt.isoformat()
    meta = dict(metadata or {})
    # Never store OTPs, SIM PINs, or passwords even if passed accidentally
    for forbidden in ("otp", "pin", "sim_pin", "password", "passwd", "secret", "cvv"):
        meta.pop(forbidden, None)

    fp_raw = f"{user_subject}|{etype}|{event_source}|{ts_iso}|{external_ref or ''}"
    fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()

    with _LOCK:
        if fingerprint in _EVENT_FINGERPRINTS:
            for existing in _EVENTS:
                if existing["fingerprint"] == fingerprint:
                    return {**deepcopy(existing), "duplicate": True}
        event_id = f"seve-{uuid4().hex[:12]}"
        record = {
            "event_id": event_id,
            "user_subject": user_subject,
            "event_type": etype,
            "event_source": event_source.strip() or "user_portal",
            "verification_status": vstatus,
            "timestamp": ts_iso,
            "metadata": meta,
            "external_ref": external_ref,
            "investigation_id": investigation_id,
            "fingerprint": fingerprint,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        _EVENTS.append(record)
        _EVENT_FINGERPRINTS.add(fingerprint)
        return {**deepcopy(record), "duplicate": False}


def list_user_events(
    user_subject: str,
    *,
    event_type: str | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    with _LOCK:
        items = [deepcopy(e) for e in _EVENTS if e["user_subject"] == user_subject]
    if event_type:
        items = [e for e in items if e["event_type"] == event_type]
    if category == "sim_swap":
        items = [e for e in items if e["event_type"] in SIM_EVENT_TYPES]
    items.sort(key=lambda e: e["timestamp"], reverse=True)
    for item in items:
        item.pop("fingerprint", None)
    return items


def run_analysis_and_correlate(
    user_subject: str,
    *,
    correlation_window_minutes: int = 120,
    failure_threshold: int = 3,
) -> dict[str, Any]:
    """Run anomaly detection and multi-event correlation, generating deduplicated early-warning alerts."""
    with _LOCK:
        events = sorted(
            [deepcopy(e) for e in _EVENTS if e["user_subject"] == user_subject],
            key=lambda e: e["timestamp"],
        )

    anomalies: list[dict[str, Any]] = []
    correlations: list[dict[str, Any]] = []

    def emit_alert(
        category: str,
        risk_level: str,
        explanation: str,
        event_ids: list[str],
    ) -> None:
        dedup_key = f"{user_subject}|{category}|{'|'.join(sorted(event_ids))}"
        with _LOCK:
            if dedup_key in _ALERT_DEDUP_KEYS:
                return
            alert_id = f"ato-{uuid4().hex[:12]}"
            alert = {
                "alert_id": alert_id,
                "user_subject": user_subject,
                "category": category,
                "risk_level": risk_level,
                "explanation": explanation,
                "supporting_event_ids": event_ids,
                "recommendations": _recommendations_for_category(category),
                "status": "new",
                "investigation_id": None,
                "detected_at": datetime.now(timezone.utc).isoformat(),
            }
            _ALERTS[alert_id] = alert
            _ALERT_DEDUP_KEYS.add(dedup_key)

    def within_window(e1: dict[str, Any], e2: dict[str, Any]) -> bool:
        t1 = _parse_ts(e1["timestamp"])
        t2 = _parse_ts(e2["timestamp"])
        diff = (t2 - t1).total_seconds() / 60.0
        return 0 <= diff <= correlation_window_minutes

    # Anomaly: Repeated authentication failures
    failures = [e for e in events if e["event_type"] == "auth_failure"]
    if len(failures) >= failure_threshold:
        anomalies.append(
            {
                "rule": "repeated_auth_failures",
                "severity": "medium",
                "detail": f"{len(failures)} authentication failures recorded (threshold: {failure_threshold}).",
                "event_ids": [e["event_id"] for e in failures],
            }
        )

    # Anomaly: Unrecognized device login
    new_devices = [e for e in events if e["event_type"] == "new_device_login"]
    if new_devices:
        anomalies.append(
            {
                "rule": "unrecognized_device_login",
                "severity": "medium",
                "detail": f"{len(new_devices)} login(s) from previously unseen device(s).",
                "event_ids": [e["event_id"] for e in new_devices],
            }
        )

    # Correlation 1: SIM replacement/porting followed by account recovery/reset
    sim_events = [e for e in events if e["event_type"] in {"sim_replacement_reported", "carrier_sim_replacement_verified", "carrier_porting_verified"}]
    recovery_events = [e for e in events if e["event_type"] in {"account_recovery_attempt", "password_reset_request"}]
    for s_ev in sim_events:
        for r_ev in recovery_events:
            if within_window(s_ev, r_ev):
                desc = "SIM-related change followed by account recovery or password reset within correlation window."
                correlations.append({"pattern": "sim_swap_recovery", "events": [s_ev["event_id"], r_ev["event_id"]], "explanation": desc})
                emit_alert("sim_swap_recovery", "Critical", desc, [s_ev["event_id"], r_ev["event_id"]])

    # Correlation 2: Connectivity loss followed by suspicious login
    net_loss = [e for e in events if e["event_type"] == "network_loss_reported"]
    for n_ev in net_loss:
        for l_ev in new_devices:
            if within_window(n_ev, l_ev):
                desc = "Reported mobile network connectivity loss followed by a login from a new device."
                correlations.append({"pattern": "connectivity_loss_login", "events": [n_ev["event_id"], l_ev["event_id"]], "explanation": desc})
                emit_alert("connectivity_loss_login", "High", desc, [n_ev["event_id"], l_ev["event_id"]])

    # Correlation 3: Recovery contact modification followed by session creation
    contact_changes = [e for e in events if e["event_type"] in {"recovery_phone_change", "recovery_email_change"}]
    sessions = [e for e in events if e["event_type"] == "session_created"]
    for c_ev in contact_changes:
        for s_ev in sessions:
            if within_window(c_ev, s_ev):
                desc = "Recovery contact modification followed by new session creation."
                correlations.append({"pattern": "recovery_contact_session", "events": [c_ev["event_id"], s_ev["event_id"]], "explanation": desc})
                emit_alert("recovery_contact_session", "High", desc, [c_ev["event_id"], s_ev["event_id"]])

    # Correlation 4: Multiple sensitive account changes
    sens = [e for e in events if e["event_type"] in SENSITIVE_CHANGE_TYPES]
    if len(sens) >= 2 and within_window(sens[0], sens[-1]):
        ids = [e["event_id"] for e in sens]
        desc = f"{len(sens)} sensitive account security changes occurred within {correlation_window_minutes} minutes."
        correlations.append({"pattern": "multiple_security_changes", "events": ids, "explanation": desc})
        emit_alert("multiple_security_changes", "High", desc, ids)

    # Correlation 5: Repeated failures followed by new device login
    if len(failures) >= failure_threshold and new_devices:
        for l_ev in new_devices:
            if within_window(failures[-1], l_ev):
                ids = [e["event_id"] for e in failures[-failure_threshold:]] + [l_ev["event_id"]]
                desc = "Repeated authentication failures followed by successful login from an unfamiliar device."
                correlations.append({"pattern": "failures_then_new_login", "events": ids, "explanation": desc})
                emit_alert("failures_then_new_login", "High", desc, ids)

    return {
        "anomalies": anomalies,
        "correlations": correlations,
        "alerts": list_user_alerts(user_subject),
        "note": (
            "Correlations indicate potentially related sequences of events, not proof of causation or confirmed compromise. "
            "KshemOS cannot directly inspect SIM cards or carrier signaling without an authorized telecom integration."
        ),
    }


def list_user_alerts(user_subject: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [deepcopy(a) for a in _ALERTS.values() if a["user_subject"] == user_subject]
    items.sort(key=lambda a: a["detected_at"], reverse=True)
    return items


def update_alert_status(
    alert_id: str,
    user_subject: str,
    *,
    status: str | None = None,
    investigation_id: str | None = None,
) -> dict[str, Any] | None:
    if status is not None and status not in VALID_ALERT_STATUSES:
        raise ValueError(f"Invalid alert status '{status}'.")
    with _LOCK:
        alert = _ALERTS.get(alert_id)
        if not alert or alert["user_subject"] != user_subject:
            return None
        if status is not None:
            alert["status"] = status
        if investigation_id is not None:
            alert["investigation_id"] = investigation_id
        return deepcopy(alert)


def get_account_security_overview(user_subject: str) -> dict[str, Any]:
    events = list_user_events(user_subject)
    alerts = list_user_alerts(user_subject)
    open_alerts = [a for a in alerts if a["status"] in {"new", "acknowledged", "under_investigation"}]
    high_risk_alerts = [a for a in open_alerts if a["risk_level"] in {"High", "Critical"}]
    sim_indicators = [e for e in events if e["event_type"] in SIM_EVENT_TYPES]
    return {
        "stats": {
            "total_events": len(events),
            "open_alerts": len(open_alerts),
            "high_risk_alerts": len(high_risk_alerts),
            "sim_indicators": len(sim_indicators),
        },
        "recent_events": events[:10],
        "open_alerts": open_alerts[:10],
        "carrier_integration_status": "not_configured",
        "carrier_note": "Live carrier/telecom signaling requires an authorized carrier integration; user-reported events are supported.",
    }
