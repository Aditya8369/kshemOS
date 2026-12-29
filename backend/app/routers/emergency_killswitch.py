"""
FastAPI Router for Emergency Financial Kill-Switch & Aadhaar Biometric Lock.

Endpoints:
- GET /api/emergency-killswitch/banks: List all supported Indian banks with emergency syntaxes.
- GET /api/emergency-killswitch/banks/{bank_id}: Get detailed kill-switch details for a bank.
- GET /api/emergency-killswitch/aadhaar-guide: Official walkthrough and SMS codes for Aadhaar biometric lock.
- POST /api/emergency-killswitch/generate-receipt: Generate certified RBI Zero-Liability mitigation receipt.
- GET /api/emergency-killswitch/receipts/{receipt_id}: Retrieve an existing mitigation receipt.
- POST /api/emergency-killswitch/reset: Reset receipt store (for tests).
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.models import (
    AadhaarBiometricLockGuide,
    EmergencyKillSwitchBankInfo,
    EmergencyMitigationReceipt,
    EmergencyMitigationReceiptRequest,
)
from app.security import Principal, require_principal_roles
from app.services import audit
from app.services import emergency_killswitch as service
from app.services.emergency_killswitch_guard import (
    KillswitchConflictError,
    SelfApprovalForbiddenError,
    emergency_killswitch_guard,
)

router = APIRouter(prefix="/api/emergency-killswitch", tags=["Emergency Kill-Switch"])


@router.get("/banks", response_model=List[EmergencyKillSwitchBankInfo])
def list_banks():
    """Retrieve verified USSD and SMS emergency freeze instructions for all supported banks."""
    return service.get_all_banks()


@router.get("/banks/{bank_id}", response_model=EmergencyKillSwitchBankInfo)
def get_bank_details(bank_id: str):
    """Retrieve detailed kill-switch instructions for a specific bank."""
    bank = service.get_bank_by_id(bank_id)
    if not bank:
        raise HTTPException(status_code=404, detail=f"Bank not found: {bank_id}")
    return bank


@router.get("/aadhaar-guide", response_model=AadhaarBiometricLockGuide)
def get_aadhaar_guide():
    """Retrieve official step-by-step guidance to lock Aadhaar biometrics against AePS fraud."""
    return service.get_aadhaar_guide()


@router.post("/generate-receipt", response_model=EmergencyMitigationReceipt, status_code=201)
def generate_receipt(req: EmergencyMitigationReceiptRequest):
    """
    Generate an SHA-256 sealed Emergency Mitigation Receipt documenting prompt account freeze actions
    for RBI Zero-Liability compliance.
    """
    return service.generate_mitigation_receipt(req)


@router.get("/receipts/{receipt_id}", response_model=EmergencyMitigationReceipt)
def get_receipt(receipt_id: str):
    """Retrieve an existing emergency mitigation receipt by ID."""
    receipt = service.get_receipt_by_id(receipt_id)
    if not receipt:
        raise HTTPException(status_code=404, detail=f"Mitigation receipt not found: {receipt_id}")
    return receipt


@router.post("/reset", response_model=dict)
def reset_receipts(
    principal: Principal = Depends(require_principal_roles("admin")),
):
    """Reset the mitigation receipts store (for testing)."""
    service.reset_receipt_store()
    audit.record_event(
        actor_id=principal.officer_id or principal.subject or "unknown",
        actor_role=principal.role,
        action="emergency_killswitch.reset",
        resource_type="emergency_killswitch",
        resource_id="receipts",
        outcome="success",
        source="emergency_killswitch",
    )
    return {"status": "reset_successful"}


class KillswitchActionRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=256)
    expected_version: int | None = None


@router.get("/guard/{switch_id}")
def get_killswitch_guard_state(switch_id: str):
    return emergency_killswitch_guard.get_state(switch_id)


@router.post("/guard/{switch_id}/activate")
def activate_killswitch_guard(
    switch_id: str,
    body: KillswitchActionRequest,
    principal: Principal = Depends(require_principal_roles(
        "officer", "supervisor", "commander", "command_officer", "admin"
    )),
):
    try:
        result = emergency_killswitch_guard.activate(
            switch_id=switch_id,
            actor_id=principal.officer_id or principal.subject,
            reason=body.reason,
            expected_version=body.expected_version,
        )
        audit.record_event(
            actor_id=principal.officer_id or principal.subject or "unknown",
            actor_role=principal.role,
            action="emergency_killswitch.activate",
            resource_type="emergency_killswitch",
            resource_id=switch_id,
            outcome="success",
            source="emergency_killswitch",
            metadata={"reason": body.reason},
        )
        return result
    except KillswitchConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/guard/{switch_id}/request-release")
def request_killswitch_release(
    switch_id: str,
    body: KillswitchActionRequest,
    principal: Principal = Depends(require_principal_roles(
        "officer", "supervisor", "commander", "command_officer", "admin"
    )),
):
    try:
        result = emergency_killswitch_guard.request_release(
            switch_id=switch_id,
            actor_id=principal.officer_id or principal.subject,
            reason=body.reason,
        )
        audit.record_event(
            actor_id=principal.officer_id or principal.subject or "unknown",
            actor_role=principal.role,
            action="emergency_killswitch.request_release",
            resource_type="emergency_killswitch",
            resource_id=switch_id,
            outcome="success",
            source="emergency_killswitch",
            metadata={"reason": body.reason},
        )
        return result
    except KillswitchConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/guard/{switch_id}/approve-release")
def approve_killswitch_release(
    switch_id: str,
    principal: Principal = Depends(require_principal_roles(
        "officer", "supervisor", "commander", "command_officer", "admin"
    )),
):
    try:
        result = emergency_killswitch_guard.approve_release(
            switch_id=switch_id,
            approver_id=principal.officer_id or principal.subject,
        )
        audit.record_event(
            actor_id=principal.officer_id or principal.subject or "unknown",
            actor_role=principal.role,
            action="emergency_killswitch.approve_release",
            resource_type="emergency_killswitch",
            resource_id=switch_id,
            outcome="success",
            source="emergency_killswitch",
        )
        return result
    except SelfApprovalForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KillswitchConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/guard/{switch_id}/audit-verify")
def verify_killswitch_audit_chain(switch_id: str):
    return emergency_killswitch_guard.verify_audit_chain(switch_id)
