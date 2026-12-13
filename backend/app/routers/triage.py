from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.models import SeverityOverrideRequest, TriageScoreRequest
from app.security import Principal, get_current_principal, require_principal_roles
from app.services import incident_event_bridge, incidents

router = APIRouter(prefix="/api/triage", tags=["Triage System"])

triage_store = {}
_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def calculate_severity(payload: TriageScoreRequest) -> str:
    factors = payload.factors or {}
    incident_type = str(factors.get("incident_type", "")).lower()
    caller_claims_authority = bool(factors.get("caller_claims_authority", False))
    financial_loss_imminent = bool(factors.get("financial_loss_imminent", False))
    urgency_level = str(factors.get("urgency_level", "")).lower()

    if incident_type == "digital_arrest" and caller_claims_authority:
        return "critical"
    if financial_loss_imminent or urgency_level == "critical":
        return "critical"
    if incident_type == "fraud_ring" or urgency_level == "high":
        return "high"
    if urgency_level == "medium":
        return "medium"
    return "low"


@router.post("/score")
def score_incident(
    payload: TriageScoreRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    auto_sev = calculate_severity(payload)
    actor = principal.officer_id or principal.subject or "SYSTEM_TRIAGE_ENGINE"
    factors = payload.factors or {}
    rationale = [
        f"Evaluated incident type: {factors.get('incident_type', 'unspecified')}",
        f"Urgency level: {factors.get('urgency_level', 'normal')}",
    ]

    entry = {
        "timestamp": now,
        "previous_severity": None,
        "new_severity": auto_sev,
        "updated_by": actor,
        "action_type": "AUTOMATED_TRIAGE",
        "reason": "; ".join(rationale),
    }

    triage_record = {
        "incident_id": payload.incident_id,
        "calculated_severity": auto_sev,
        "current_severity": auto_sev,
        "auto_calculated_severity": auto_sev,
        "confidence": 0.9 if auto_sev == "critical" else 0.78,
        "priority_rank": _SEVERITY_RANK[auto_sev],
        "rationale": rationale,
        "is_overridden": False,
        "history": [entry],
    }

    triage_store[payload.incident_id] = triage_record
    return triage_record


@router.patch("/{incident_id}/override")
def override_severity(
    incident_id: str,
    payload: SeverityOverrideRequest,
    principal: Principal = Depends(
        require_principal_roles("supervisor", "command_officer", "commander", "admin")
    ),
) -> dict:
    record = triage_store.get(incident_id)
    if record is None:
        existing_inc = incidents.get_incident(incident_id)
        if existing_inc is None:
            raise HTTPException(status_code=404, detail="Incident record not found")
        base_sev = existing_inc.get("severity", "medium")
        record = {
            "incident_id": incident_id,
            "calculated_severity": base_sev,
            "current_severity": base_sev,
            "auto_calculated_severity": base_sev,
            "confidence": 0.8,
            "priority_rank": _SEVERITY_RANK.get(base_sev, 2),
            "rationale": [f"Seeded from canonical incident {incident_id}"],
            "is_overridden": False,
            "history": [],
        }
        triage_store[incident_id] = record

    now = datetime.now(timezone.utc).isoformat()
    prev_sev = record["current_severity"]
    verified_supervisor = principal.officer_id or principal.subject or payload.officer_id
    bridge_result = incident_event_bridge.on_triage_overridden(
        incident_id,
        new_severity=payload.new_severity,
        actor=verified_supervisor,
        reason=payload.reason,
    )

    history_entry = {
        "timestamp": now,
        "previous_severity": prev_sev,
        "new_severity": payload.new_severity,
        "updated_by": verified_supervisor,
        "action_type": "SUPERVISOR_OVERRIDE",
        "reason": payload.reason,
    }

    record["current_severity"] = payload.new_severity
    record["calculated_severity"] = payload.new_severity
    record["priority_rank"] = _SEVERITY_RANK[payload.new_severity]
    record["is_overridden"] = True
    record["rationale"] = record["rationale"] + [f"Override ({verified_supervisor}): {payload.reason}"]
    record["history"].append(history_entry)
    record["sla"] = bridge_result.get("sla")

    return record


@router.get("/{incident_id}")
def get_incident_triage(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    if incident_id not in triage_store:
        raise HTTPException(status_code=404, detail="Incident record not found")
    return triage_store[incident_id]