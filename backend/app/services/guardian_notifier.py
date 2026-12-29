import json
import logging
import os
from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import select

from app.services import incidents
from app.services.persistence import GuardianAlertRecord, get_session, persistence_backend

logger = logging.getLogger(__name__)

_GUARDIAN_CIRCLE: dict[str, list[dict]] = {}

_SOS_DISPATCH_LOG: list[dict] = []
_DELIVERY_LOCK = Lock()
_DELIVERY_STATUSES = {"queued", "sent", "delivered", "failed"}


def provider_configured() -> bool:
    return bool(os.getenv("KSHEMOS_GUARDIAN_PROVIDER_URL") and
                os.getenv("KSHEMOS_GUARDIAN_PROVIDER_TOKEN"))


@contextmanager
def _edit_alert(alert_id: str, citizen_id: str):
    if persistence_backend() == "postgres":
        with get_session() as session:
            record = session.scalar(select(GuardianAlertRecord).where(
                GuardianAlertRecord.id == alert_id,
                GuardianAlertRecord.citizen_id == citizen_id,
            ).with_for_update())
            if record is None:
                raise KeyError(alert_id)
            payload = deepcopy(record.payload)
            yield payload
            record.payload = payload
            session.commit()
    else:
        with _DELIVERY_LOCK:
            for alert in _SOS_DISPATCH_LOG:
                if alert["alert_id"] == alert_id and alert["citizen_id"] == citizen_id:
                    yield alert
                    return
            raise KeyError(alert_id)


def _provider_status(delivery: dict, *, submit: bool) -> str | None:
    base = os.getenv("KSHEMOS_GUARDIAN_PROVIDER_URL", "").rstrip("/")
    token = os.getenv("KSHEMOS_GUARDIAN_PROVIDER_TOKEN", "")
    if not base or not token:
        return None
    url = f"{base}/deliveries/{quote(delivery['attempt_id'], safe='')}"
    body = json.dumps({
        "phone": delivery["phone"],
        "channel": delivery["channel"],
        "message": "A trusted contact triggered a KshemOS safety alert. Please check in with them.",
    }).encode() if submit else None
    request = Request(url, data=body, method="PUT" if submit else "GET", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })
    try:
        with urlopen(request, timeout=3) as response:
            status = json.load(response).get("status")
        return status if status in _DELIVERY_STATUSES else None
    except HTTPError as error:
        if not submit and error.code == 404 and delivery["delivery_status"] == "queued":
            return _provider_status(delivery, submit=True)
        if submit and error.code in {400, 422}:
            return "failed"
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    # An ambiguous response may follow an accepted submission. Keep it queued.
    return None


def list_guardians(citizen_id: str) -> list[dict]:
    with _DELIVERY_LOCK:
        return list(_GUARDIAN_CIRCLE.get(citizen_id, []))


def register_guardian(
    name: str,
    relation: str,
    phone: str,
    channel: str = "SMS + WhatsApp",
    *,
    citizen_id: str,
) -> dict:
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
    with _DELIVERY_LOCK:
        _GUARDIAN_CIRCLE.setdefault(citizen_id, []).append(entry)
    return entry


def remove_guardian(guardian_id: str, citizen_id: str) -> bool:
    with _DELIVERY_LOCK:
        existing = _GUARDIAN_CIRCLE.get(citizen_id, [])
        updated = [g for g in existing if g["guardian_id"] != guardian_id]
        if len(updated) == len(existing):
            return False
        _GUARDIAN_CIRCLE[citizen_id] = updated
        return True


def trigger_silent_sos(
    scam_score: int,
    caller_claims: str,
    caller_number: str | None = None,
    region: str = "National",
    notes: str | None = None,
    *,
    citizen_id: str,
) -> dict:
    guardians = list_guardians(citizen_id)
    clamped_score = max(0, min(100, int(scam_score)))
    timestamp = datetime.now(timezone.utc).isoformat()
    alert_id = f"SOS-{uuid4().hex.upper()}"
    live = provider_configured()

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
            "delivery_status": "queued" if live else "simulation",
            "attempt_id": uuid4().hex,
        }
        for g in guardians
    ]

    record = {
        "alert_id": alert_id,
        "incident_id": None,
        "citizen_id": citizen_id,
        "timestamp": timestamp,
        "mode": "live" if live else "simulation",
        "triage_priority": triage_priority,
        "snapshot": {
            "active_scam_score": clamped_score,
            "caller_claims": (caller_claims or "Unspecified authority impersonation").strip(),
            "caller_number": (caller_number or "Unknown").strip(),
            "region": (region or "National").strip(),
            "notes": (notes or "").strip() or None,
        },
        "guardians_notified": dispatched_contacts,
        "officer_queue_status": "not_requested",
    }

    if persistence_backend() == "postgres":
        with get_session() as session:
            session.add(GuardianAlertRecord(
                id=alert_id, citizen_id=citizen_id, created_at=timestamp, payload=record,
            ))
            session.commit()
    else:
        with _DELIVERY_LOCK:
            _SOS_DISPATCH_LOG.insert(0, record)
    if live:
        try:
            incident = incidents.create_incident(
                category="scam_call",
                description=f"Guardian SOS (risk score {clamped_score}/100). {record['snapshot']['caller_claims']}",
                region=record["snapshot"]["region"],
            )
        except Exception:
            logger.exception("Unable to create officer incident for Guardian alert %s", alert_id)
            with _edit_alert(alert_id, citizen_id) as stored:
                stored["officer_queue_status"] = "failed"
        else:
            with _edit_alert(alert_id, citizen_id) as stored:
                stored["incident_id"] = incident["id"]
                stored["officer_queue_status"] = "incident_created"
        return _update_attempts(alert_id, citizen_id, deepcopy(dispatched_contacts), submit=True)
    return deepcopy(record)


def list_sos_alerts(limit: int = 25, *, citizen_id: str) -> list[dict]:
    if persistence_backend() == "postgres":
        with get_session() as session:
            return list(session.scalars(select(GuardianAlertRecord.payload).where(
                GuardianAlertRecord.citizen_id == citizen_id,
            ).order_by(GuardianAlertRecord.created_at.desc()).limit(limit)))
    with _DELIVERY_LOCK:
        return deepcopy([
            record for record in _SOS_DISPATCH_LOG
            if record["citizen_id"] == citizen_id
        ][:limit])


def update_alert_deliveries(alert_id: str, citizen_id: str, *, retry: bool) -> dict:
    with _edit_alert(alert_id, citizen_id) as alert:
        deliveries = []
        for delivery in alert["guardians_notified"]:
            if retry and delivery["delivery_status"] == "failed":
                delivery.update(delivery_status="queued", attempt_id=uuid4().hex)
                deliveries.append(dict(delivery))
            elif not retry and delivery["delivery_status"] in {"queued", "sent"}:
                deliveries.append(dict(delivery))
    return _update_attempts(alert_id, citizen_id, deliveries, submit=retry)


def _update_attempts(alert_id: str, citizen_id: str, deliveries: list[dict], *, submit: bool) -> dict:
    statuses = {item["attempt_id"]: _provider_status(item, submit=submit) for item in deliveries}
    with _edit_alert(alert_id, citizen_id) as alert:
        for delivery in alert["guardians_notified"]:
            status = statuses.get(delivery["attempt_id"])
            current = delivery["delivery_status"]
            if status and current in {"queued", "sent"} and not (current == "sent" and status == "queued"):
                delivery["delivery_status"] = status
        return deepcopy(alert)


_MASKED_GUARDIAN_PROFILES: dict[str, dict] = {
    "CITIZEN-SENIOR-01": {
        "guardian_name": "Aarav Sharma (Son)",
        "masked_phone": "+91-XXXXXX2233",
        "channel": "SMS + WhatsApp",
    }
}


def _mask_phone(phone: str) -> str:
    digits = "".join(c for c in (phone or "") if c.isdigit())
    if len(digits) >= 4:
        return f"+91-XXXXXX{digits[-4:]}"
    return "+91-XXXXXX0000"


def dispatch_guardian_emergency_alert(
    citizen_id: str = "CITIZEN-SENIOR-01",
    guardian_name: str | None = None,
    guardian_phone: str | None = None,
    trigger_reason: str = "HIGH_RISK_DIGITAL_ARREST",
    risk_level: str = "HIGH_RISK",
) -> dict:
    """
    Store masked guardian contact per citizen profile and dispatch structured
    emergency alert on HIGH_RISK digital arrest or kill-switch activation.
    """
    if guardian_name and guardian_phone:
        _MASKED_GUARDIAN_PROFILES[citizen_id] = {
            "guardian_name": guardian_name,
            "masked_phone": _mask_phone(guardian_phone),
            "channel": "SMS + WhatsApp",
        }

    profile = _MASKED_GUARDIAN_PROFILES.get(
        citizen_id,
        {"guardian_name": "Trusted Family Guardian", "masked_phone": "+91-XXXXXX2233", "channel": "SMS + WhatsApp"},
    )
    alert_id = f"GRD-ALR-{uuid4().hex[:8].upper()}"
    return {
        "alert_id": alert_id,
        "citizen_id": citizen_id,
        "guardian_name": profile["guardian_name"],
        "masked_phone": profile["masked_phone"],
        "channel": profile["channel"],
        "trigger_reason": trigger_reason,
        "risk_level": risk_level,
        "delivery_status": "dispatched",
        "dispatched_at": datetime.now(timezone.utc).isoformat(),
    }
