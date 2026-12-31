"""
FastAPI Router for Cross-Jurisdiction Mutual Aid & Dynamic Resource Rebalancing.
"""
from __future__ import annotations

from typing import Any, Optional
from fastapi import APIRouter, HTTPException, Query

from app.models import (
    CreateJointTaskforceRequest,
    DeclareMutualAidRequest,
    DelegateGuestUnitRequest,
    LogGuestActionRequest,
    MutualAidDeclaration,
    RebalanceEvaluationResponse,
    RevokeGuestUnitRequest,
)
from app.services import mutual_aid as mutual_aid_service
from app.services import mutual_aid_escalation
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/mutual-aid", tags=["Cross-Jurisdiction Mutual Aid & Rebalancing"])


class MutualAidSlaRequestItem(BaseModel):
    request_id: str = Field(..., min_length=1)
    primary_station_id: str = Field(..., min_length=1)
    status: str = Field(default="pending")
    sla_deadline_ms: int
    escalation_tier: int = Field(default=1, ge=1)
    requested_units_count: int = Field(default=1, ge=1)


class SlaEscalationEvaluateRequest(BaseModel):
    requests: list[MutualAidSlaRequestItem] = Field(default_factory=list)
    now_ms: Optional[int] = None
    stations: Optional[list[dict[str, Any]]] = None


# ---------- Mutual Aid Declarations ----------

@router.get("/declarations")
def list_declarations(status: Optional[str] = None):
    return mutual_aid_service.list_declarations(status=status)


@router.post("/declarations", status_code=201)
def declare_mutual_aid(req: DeclareMutualAidRequest):
    try:
        return mutual_aid_service.declare_mutual_aid(
            service_area_id=req.service_area_id,
            declared_by=req.declared_by,
            requested_units_count=req.requested_units_count,
            target_neighbor_jurisdictions=req.target_neighbor_jurisdictions,
            notes=req.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/declarations/{declaration_id}/deescalate")
def deescalate_declaration(declaration_id: str, reason: str = Query("Workload normalized below threshold")):
    try:
        return mutual_aid_service.deescalate_declaration(declaration_id=declaration_id, reason=reason)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ---------- Temporary Guest Unit Access Delegation ----------

@router.get("/guest-delegations")
def list_guest_delegations(status: Optional[str] = None):
    return mutual_aid_service.list_guest_delegations(status=status)


@router.post("/guest-delegations", status_code=201)
def delegate_guest_unit(req: DelegateGuestUnitRequest):
    try:
        return mutual_aid_service.delegate_guest_unit(
            guest_officer_id=req.guest_officer_id,
            home_jurisdiction_id=req.home_jurisdiction_id,
            borrowing_jurisdiction_id=req.borrowing_jurisdiction_id,
            target_service_area_id=req.target_service_area_id,
            authorized_by=req.authorized_by,
            duration_hours=req.duration_hours,
            permissions=req.permissions,
            declaration_id=req.declaration_id,
            notes=req.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/guest-delegations/{delegation_id}/revoke")
def revoke_guest_delegation(delegation_id: str, req: RevokeGuestUnitRequest):
    try:
        return mutual_aid_service.revoke_guest_delegation(
            delegation_id=delegation_id,
            revoked_by=req.revoked_by,
            reason=req.reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ---------- Master Audit Trail & Guest Actions ----------

@router.post("/guest-action", status_code=201)
def log_guest_action(req: LogGuestActionRequest):
    return mutual_aid_service.log_guest_action(
        guest_officer_id=req.guest_officer_id,
        incident_id=req.incident_id,
        action_type=req.action_type,
        details=req.details,
    )


@router.get("/guest-action-audit")
def get_guest_action_audit(officer_id: Optional[str] = None):
    return mutual_aid_service.get_guest_action_audit_log(guest_officer_id=officer_id)


@router.get("/sunset-audit")
def get_sunset_audit():
    return mutual_aid_service.get_sunset_audit_log()


# ---------- Joint Taskforce Workspaces ----------

@router.get("/joint-taskforces")
def list_joint_taskforces():
    return mutual_aid_service.list_joint_taskforces()


@router.post("/joint-taskforces", status_code=201)
def create_joint_taskforce(req: CreateJointTaskforceRequest):
    return mutual_aid_service.create_joint_taskforce(
        name=req.name,
        lead_jurisdiction_id=req.lead_jurisdiction_id,
        participating_jurisdiction_ids=req.participating_jurisdiction_ids,
        monitored_regions=req.monitored_regions,
        active_taskforce_officers=req.active_taskforce_officers,
        target_syndicate_tags=req.target_syndicate_tags,
        created_by=req.created_by,
        notes=req.notes,
    )


@router.get("/joint-taskforces/{taskforce_id}/workspace")
def get_joint_taskforce_workspace(taskforce_id: str):
    try:
        return mutual_aid_service.get_joint_taskforce_workspace(taskforce_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ---------- Dynamic Resource Rebalancing Evaluator ----------

@router.get("/rebalance-evaluation", response_model=RebalanceEvaluationResponse)
def evaluate_dynamic_rebalancing():
    return mutual_aid_service.evaluate_dynamic_rebalancing()


# ---------- SLA Breach Escalation & Nodal Fallback Matrix ----------

@router.get("/fallback-matrix")
def get_fallback_matrix(
    primary_station_id: str = Query(..., min_length=1),
    required_capacity: int = Query(default=1, ge=1),
):
    """Return deterministically ranked backup nodal stations for a primary station."""
    try:
        ranked = mutual_aid_escalation.rank_fallback_stations(
            primary_station_id=primary_station_id,
            required_capacity=required_capacity,
        )
        return {
            "primary_station_id": primary_station_id.strip().upper(),
            "required_capacity": required_capacity,
            "eligible_fallbacks": ranked,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sla-escalations/evaluate")
def evaluate_mutual_aid_sla_escalations(req: SlaEscalationEvaluateRequest):
    """Evaluate unacknowledged mutual-aid requests past SLA deadlines and assign fallback routing."""
    try:
        return mutual_aid_escalation.evaluate_sla_escalations(
            [item.model_dump() for item in req.requests],
            now_ms=req.now_ms,
            stations=req.stations,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/sla-escalations/audit")
def list_sla_escalation_audit():
    """Return recorded SLA breach escalation audit entries."""
    return {"entries": mutual_aid_escalation.get_escalation_audit_log()}

