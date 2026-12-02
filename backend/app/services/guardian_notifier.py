from datetime import datetime, timezone
from uuid import uuid4

_GUARDIAN_CIRCLE: dict[str, list[dict]] = {
    "default": [
        {
            "guardian_id": "GRD-1001",
            "name": "Aarav Sharma",
            "relation": "Spouse",
            "phone": "+91-9820112233",
            "channel": "SMS + WhatsApp",
        }
    ]
}

_SOS_DISPATCH_LOG: list[dict] = []


def list_guardians(citizen_id: str = "default") -> list[dict]:
    key = (citizen_id or "default").strip() or "default"
    return list(_GUARDIAN_CIRCLE.get(key, []))


def register_guardian(
    name: str,
    relation: str,
    phone: str,
    channel: str = "SMS + WhatsApp",
    citizen_id: str = "default",
) -> dict:
    key = (citizen_id or "default").strip() or "default"
    cleaned_name = name.strip()
    cleaned_phone = phone.strip()
    if not cleaned_name or not cleaned_phone:
        raise ValueError("Guardian name and phone number are required")

    entry = {
        "guardian_id": f"GRD-{uuid4().hex[:6].upper()}",
        "name": cleaned_name,
        "relation": (relation or "Family").strip(),
        "phone": cleaned_phone,
        "channel": (channel or "SMS + WhatsApp").strip(),
    }
    _GUARDIAN_CIRCLE.setdefault(key, []).append(entry)
    return entry


def remove_guardian(guardian_id: str, citizen_id: str = "default") -> bool:
    key = (citizen_id or "default").strip() or "default"
    existing = _GUARDIAN_CIRCLE.get(key, [])
    updated = [g for g in existing if g["guardian_id"] != guardian_id]
    if len(updated) == len(existing):
        return False
    _GUARDIAN_CIRCLE[key] = updated
    return True


def trigger_silent_sos(
    scam_score: int,
    caller_claims: str,
    caller_number: str | None = None,
    region: str = "National",
    notes: str | None = None,
    citizen_id: str = "default",
) -> dict:
    key = (citizen_id or "default").strip() or "default"
    guardians = _GUARDIAN_CIRCLE.get(key, [])
    clamped_score = max(0, min(100, int(scam_score)))
    timestamp = datetime.now(timezone.utc).isoformat()
    alert_id = f"SOS-{uuid4().hex[:6].upper()}"
    incident_id = f"INC-{uuid4().hex[:4].upper()}"

    if clamped_score >= 70:
        triage_priority = "critical"
    elif clamped_score >= 40:
        triage_priority = "high"
    else:
        triage_priority = "elevated"

    dispatched_contacts = [
        {
            "guardian_id": g["guardian_id"],
            "name": g["name"],
            "phone": g["phone"],
            "channel": g["channel"],
            "delivery_status": "dispatched",
        }
        for g in guardians
    ]

    record = {
        "alert_id": alert_id,
        "incident_id": incident_id,
        "citizen_id": key,
        "timestamp": timestamp,
        "triage_priority": triage_priority,
        "snapshot": {
            "active_scam_score": clamped_score,
            "caller_claims": (caller_claims or "Unspecified authority impersonation").strip(),
            "caller_number": (caller_number or "Unknown").strip(),
            "region": (region or "National").strip(),
            "notes": (notes or "").strip() or None,
        },
        "guardians_notified": dispatched_contacts,
        "officer_queue_status": "escalated_for_immediate_callback",
    }

    _SOS_DISPATCH_LOG.insert(0, record)
    return record


def list_sos_alerts(limit: int = 25) -> list[dict]:
    return _SOS_DISPATCH_LOG[: max(1, limit)]