"""REST API endpoints for centralized, privacy-aware audit logging."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.audit_models import AuditEventListResponse, AuditIntegrityResponse
from app.security import Principal, require_principal_roles
from app.services import audit

router = APIRouter(prefix="/api/audit", tags=["Audit & Compliance"])


@router.get("/events", response_model=AuditEventListResponse)
def search_audit_events(
    request: Request,
    principal: Principal = Depends(require_principal_roles("admin")),
    actor_id: Optional[str] = Query(None, max_length=128),
    action: Optional[str] = Query(None, max_length=160),
    resource_type: Optional[str] = Query(None, max_length=80),
    resource_id: Optional[str] = Query(None, max_length=256),
    outcome: Optional[Literal["success", "failure", "denied"]] = None,
    sensitive: Optional[bool] = None,
    unusual: Optional[bool] = None,
    from_ms: Optional[int] = Query(None, ge=0),
    to_ms: Optional[int] = Query(None, ge=0),
    search: Optional[str] = Query(None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """Search audit events. Restricted to verified administrators."""

    if from_ms is not None and to_ms is not None and from_ms > to_ms:
        raise HTTPException(
            status_code=422,
            detail="from_ms cannot be greater than to_ms.",
        )

    result = audit.list_events(
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        sensitive=sensitive,
        unusual=unusual,
        from_ms=from_ms,
        to_ms=to_ms,
        search=search,
        page=page,
        page_size=page_size,
    )

    audit.record_event(
        actor_id=principal.officer_id or principal.subject,
        actor_role=principal.role,
        action="AUDIT_LOG_SEARCHED",
        resource_type="audit",
        outcome="success",
        metadata={
            "request_id": request.headers.get("X-Request-ID", ""),
            "result_count": result["total"],
            "page": page,
        },
        source="audit_api",
    )

    return result


@router.get("/integrity", response_model=AuditIntegrityResponse)
def verify_audit_integrity(
    request: Request,
    principal: Principal = Depends(require_principal_roles("admin")),
):
    """Verify audit hash-chain integrity. Admin access required."""

    result = audit.verify_integrity()

    audit.record_event(
        actor_id=principal.officer_id or principal.subject,
        actor_role=principal.role,
        action="AUDIT_INTEGRITY_VERIFIED",
        resource_type="audit",
        outcome="success" if result["valid"] else "failure",
        metadata={
            "request_id": request.headers.get("X-Request-ID", ""),
            "valid": result["valid"],
            "event_count": result["event_count"],
        },
        source="audit_api",
    )

    return result
