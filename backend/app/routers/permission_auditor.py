"""API router for Android Permission Abuse & Spyware Risk Auditor (/api/permission-auditor)."""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials

from app.security import Principal, bearer_scheme, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.least_privilege_drift import (
    detect_least_privilege_drift,
    export_role_matrix,
)
from app.services.permission_auditor_service import (
    COMBINATION_RULES,
    MAX_REPORT_BYTES,
    PERMISSION_CATALOG,
    analyze_permission_report,
    delete_analysis_by_id,
    get_analysis_by_id,
    list_analysis_history,
)

router = APIRouter(prefix="/api/permission-auditor", tags=["Android Permission Auditor"])

auditor_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("PERMISSION_AUDITOR_RATE_LIMIT_MAX", "30")),
    window_seconds=int(os.getenv("PERMISSION_AUDITOR_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(request: Request, principal: Principal | None) -> None:
    if principal is not None and principal.subject:
        key = f"permaud:user:{principal.subject}"
    else:
        host = request.client.host if request.client and request.client.host else "unknown"
        key = f"permaud:ip:{host}"
    allowed, _, retry_after = auditor_rate_limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal | None:
    if credentials is None:
        return None
    return get_current_principal(credentials)


@router.get("/rules")
def get_auditor_rules() -> dict:
    """Return permission classification catalog and suspicious combination rules."""
    return {
        "permissions": PERMISSION_CATALOG,
        "combination_rules": COMBINATION_RULES,
    }


@router.post("/analyze")
async def analyze_report_upload(
    request: Request,
    file: UploadFile = File(...),
    principal: Principal | None = Depends(_optional_principal),
) -> dict:
    """Upload and analyze an exported Android JSON permission report."""
    _enforce_rate_limit(request, principal)
    filename = os.path.basename(file.filename or "")
    if not filename.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Only .json Android permission reports are supported.")

    raw_bytes = await file.read(MAX_REPORT_BYTES + 1)
    try:
        return analyze_permission_report(
            raw_bytes,
            user_subject=principal.subject if principal else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history")
def get_history(principal: Principal = Depends(get_current_principal)) -> dict:
    """Retrieve permission analysis history owned by the authenticated user."""
    items = list_analysis_history(principal.subject)
    return {"items": items, "total": len(items)}


@router.get("/{analysis_id}")
def get_analysis_detail(
    analysis_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Retrieve a specific owned permission analysis result."""
    rec = get_analysis_by_id(analysis_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    return rec


@router.delete("/{analysis_id}")
def delete_analysis(
    analysis_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Delete a specific owned permission analysis result."""
    if not delete_analysis_by_id(analysis_id, principal.subject):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    return {"deleted": True, "analysis_id": analysis_id}


@router.post("/drift")
def run_least_privilege_drift_audit(
    payload: dict,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Compare principal granted scopes and sessions against approved role baselines."""
    try:
        return detect_least_privilege_drift(
            principals=payload.get("principals", []),
            role_baselines=payload.get("role_baselines", {}),
            sessions=payload.get("sessions", []),
            stale_session_hours=float(payload.get("stale_session_hours", 24.0)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/role-matrix")
def get_role_matrix_export(
    payload: dict,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Export a deterministic role-to-scope compliance matrix."""
    try:
        return export_role_matrix(payload.get("role_baselines", {}))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
