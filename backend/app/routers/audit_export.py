from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services.audit_chain import (
    append_audit_event,
    build_interagency_dossier,
    get_incident_audit_chain,
    verify_hash_chain,
)

router = APIRouter(prefix="/api/audit", tags=["Inter-Agency Audit & Export"])

_READ_ROLES = ("officer", "supervisor", "commander", "command_officer", "admin")
_EXPORT_ROLES = ("supervisor", "commander", "command_officer", "admin")


class AuditEventCreateRequest(BaseModel):
    action: str = Field(..., min_length=1, max_length=80)
    from_state: str = Field(..., min_length=1, max_length=60)
    to_state: str = Field(..., min_length=1, max_length=60)
    metadata: dict = Field(default_factory=dict)


class DossierExportRequest(BaseModel):
    target_agency: str = Field(
        default="State Cyber Crime Nodal Cell / I4C", max_length=140
    )
    exported_by: str = Field(
        default="Duty Officer — KshemOS Command Center", max_length=120
    )
    case_notes: str = Field(default="", max_length=1000)


class ChainVerifyRequest(BaseModel):
    entries: list[dict] = Field(default_factory=list)


@router.get("/{incident_id}")
def fetch_audit_trail(
    incident_id: str,
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
):
    try:
        return get_incident_audit_chain(incident_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{incident_id}/events")
def record_audit_transition(
    incident_id: str,
    body: AuditEventCreateRequest,
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
):
    # Actor identity comes from the verified principal, never the request body.
    try:
        entry = append_audit_event(
            incident_id=incident_id,
            actor=principal.officer_id or principal.subject or "unknown",
            actor_role=principal.role,
            action=body.action,
            from_state=body.from_state,
            to_state=body.to_state,
            metadata=body.metadata,
        )
        chain = get_incident_audit_chain(incident_id)
        return {"entry": entry, "verification": chain["verification"]}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{incident_id}/export")
def export_incident_dossier(
    incident_id: str,
    body: DossierExportRequest,
    principal: Principal = Depends(require_principal_roles(*_EXPORT_ROLES)),
):
    try:
        return build_interagency_dossier(
            incident_id=incident_id,
            target_agency=body.target_agency,
            exported_by=principal.officer_id or principal.subject or body.exported_by,
            case_notes=body.case_notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/verify-bundle")
def verify_external_bundle(
    body: ChainVerifyRequest,
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
):
    return verify_hash_chain(body.entries)
