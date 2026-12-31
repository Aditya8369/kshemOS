from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.models import SeverityOverrideRequest, TriageScoreRequest
from app.security import Principal, get_current_principal, require_principal_roles
from app.services import incident_event_bridge, incidents
from app.services import incident_risk_scoring as risk_scoring

router = APIRouter(prefix="/api/triage", tags=["Triage System"])

triage_store = {}
_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_record(incident_id: str):
    record = triage_store.get(incident_id)
    if record is not None:
        return record

    incident = incidents.get_incident(incident_id)
    if incident is None:
        return None

    record = incident.get("triage")
    if record:
        triage_store[incident_id] = record
        return record

    return None


def calculate_severity(payload: TriageScoreRequest) -> str:
    """Backward-compatible helper for callers using the former triage API."""
    result = risk_scoring.score_incident(
        {},
        payload.factors,
    )
    return result["calculated_severity"]


@router.post("/score")
def score_incident(
    payload: TriageScoreRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    incident = incidents.get_incident(payload.incident_id) or {}
    previous = _load_record(payload.incident_id) or {}

    result = risk_scoring.score_incident(
        incident,
        payload.factors,
    )

    actor = principal.officer_id or principal.subject or "SYSTEM_TRIAGE_ENGINE"
    previous_severity = previous.get("calculated_severity")
    severity_changed = (
        previous_severity is not None
        and previous_severity != result["calculated_severity"]
    )

    history = list(previous.get("history", []))
    history.append({
        "timestamp": _timestamp(),
        "previous_severity": previous_severity,
        "new_severity": result["calculated_severity"],
        "updated_by": actor,
        "action_type": "AUTOMATED_TRIAGE",
        "reason": "; ".join(result["rationale"]),
        "risk_score": result["risk_score"],
        "severity_changed": severity_changed,
        "change_direction": (
            "escalated"
            if severity_changed and _SEVERITY_RANK[result["calculated_severity"]] > _SEVERITY_RANK[previous_severity]
            else "de-escalated" if severity_changed else "unchanged"
        ),
    })

    is_overridden = previous.get("is_overridden", False)
    current_severity = (
        previous.get("current_severity")
        if is_overridden
        else result["calculated_severity"]
    )

    triage_record = {
        "incident_id": payload.incident_id,
        **result,
        "auto_calculated_severity": result["calculated_severity"],
        "calculated_severity": result["calculated_severity"],
        "current_severity": current_severity,
        "confidence": round(
            (4 - len(result["missing_factors"])) / 4, 2
        ),
        "is_overridden": is_overridden,
        "history": history,
    }

    triage_store[payload.incident_id] = triage_record
    incidents.save_triage_record(payload.incident_id, triage_record)
    return triage_record


@router.patch("/{incident_id}/override")
def override_severity(
    incident_id: str,
    payload: SeverityOverrideRequest,
    principal: Principal = Depends(
        require_principal_roles(
            "supervisor", "command_officer", "commander", "admin"
        )
    ),
) -> dict:
    incident = incidents.get_incident(incident_id)
    record = _load_record(incident_id)

    # A previously scored triage record may exist before canonical incident
    # synchronization. Preserve its override workflow for compatibility.
    if incident is None and record is None:
        raise HTTPException(status_code=404, detail="Incident record not found")

    if record is None:
        assessment = risk_scoring.score_incident(incident)
        record = {
            "incident_id": incident_id,
            **assessment,
            "auto_calculated_severity": assessment["calculated_severity"],
            "calculated_severity": assessment["calculated_severity"],
            "current_severity": incident.get("severity", "medium"),
            "confidence": round(
                (4 - len(assessment["missing_factors"])) / 4, 2
            ),
            "is_overridden": False,
            "history": [],
        }

    actor = principal.officer_id or principal.subject or "SYSTEM"
    previous = record.get("current_severity") or (incident or {}).get("severity", "medium")

    bridge_result = {}
    if incident is not None:
        bridge_result = incident_event_bridge.on_triage_overridden(
            incident_id,
            new_severity=payload.new_severity,
            actor=actor,
            reason=payload.reason,
        )

    record["current_severity"] = payload.new_severity
    record["is_overridden"] = True
    record["priority_rank"] = _SEVERITY_RANK[payload.new_severity]
    record.setdefault("rationale", []).append(
        f"Supervisor override by {actor}: {payload.reason}"
    )
    record.setdefault("history", []).append({
        "timestamp": _timestamp(),
        "previous_severity": previous,
        "new_severity": payload.new_severity,
        "updated_by": actor,
        "action_type": "SUPERVISOR_OVERRIDE",
        "reason": payload.reason,
    })
    record["sla"] = bridge_result.get("sla")

    triage_store[incident_id] = record
    incidents.save_triage_record(incident_id, record)
    return record


@router.get("/{incident_id}")
def get_incident_triage(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    record = _load_record(incident_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Incident record not found")
    return record



@router.get("/config")
def get_scoring_config(
    principal: Principal = Depends(
        require_principal_roles("admin", "command_officer")
    ),
) -> dict:
    """Return the active risk-scoring thresholds and category weights."""
    return risk_scoring.update_config()


@router.patch("/config")
def patch_scoring_config(
    payload: dict,
    principal: Principal = Depends(require_principal_roles("admin")),
) -> dict:
    """Update validated scoring thresholds and category-specific weights."""
    try:
        return risk_scoring.update_config(
            thresholds=payload.get("thresholds"),
            weights=payload.get("weights"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
