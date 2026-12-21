"""Admin-only authorization policy administration."""

from fastapi import APIRouter, Depends, HTTPException

from app.security import Principal, get_current_principal
from app.services import audit
from app.services.policy_engine import (
    PolicyValidationError,
    policy_engine,
)

router = APIRouter(
    prefix="/api/security/policies",
    tags=["policy-administration"],
)

PROTECTED_OPERATIONS = (
    ("evidence_export", "preflight"),
    ("evidence_export", "generate"),
    ("rule_bundles", "create"),
    ("rule_bundles", "evaluate"),
    ("rule_bundles", "promote"),
    ("rule_bundles", "rollback"),
    ("incidents", "update"),
    ("incidents", "resolve"),
)


def require_policy_admin(principal: Principal) -> None:
    """Only an authenticated admin may administer authorization policies."""
    if principal.role != "admin":
        audit.record_event(
            actor_id=principal.subject or "unknown",
            actor_role=principal.role,
            action="policy.administration",
            resource_type="authorization_policy",
            outcome="denied",
            source="policy_administration",
            metadata={"reason_code": "admin_role_required"},
        )
        raise HTTPException(
            status_code=403,
            detail="Access forbidden",
        )


def record_admin_event(
    principal: Principal,
    action: str,
    outcome: str,
    *,
    version: str | None = None,
    reason: str | None = None,
) -> None:
    audit.record_event(
        actor_id=principal.subject or "unknown",
        actor_role=principal.role,
        action=f"policy.{action}",
        resource_type="authorization_policy",
        resource_id="active",
        outcome=outcome,
        source="policy_administration",
        metadata={
            "policy_version": version,
            "reason_code": reason,
        },
    )


@router.post("/reload")
def reload_policy(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)

    try:
        version = policy_engine.reload()
    except PolicyValidationError:
        record_admin_event(
            principal,
            "reload",
            "failure",
            reason="policy_validation_failed",
        )
        raise HTTPException(
            status_code=422,
            detail="Policy configuration is invalid",
        )

    record_admin_event(
        principal,
        "reload",
        "success",
        version=version,
    )

    return {
        "status": "reloaded",
        "policy_version": version,
    }


@router.post("/rollback")
def rollback_policy(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)

    try:
        version = policy_engine.rollback()
    except PolicyValidationError:
        record_admin_event(
            principal,
            "rollback",
            "failure",
            reason="previous_policy_unavailable",
        )
        raise HTTPException(
            status_code=409,
            detail="Policy rollback is unavailable",
        )

    record_admin_event(
        principal,
        "rollback",
        "success",
        version=version,
    )

    return {
        "status": "rolled_back",
        "policy_version": version,
    }


@router.get("/coverage")
def policy_coverage(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)

    with policy_engine.lock:
        version = policy_engine.active["version"]
        configured = {
            (rule["resource"], rule["action"])
            for rule in policy_engine.active["rules"]
        }

    covered = [
        {"resource": resource, "action": action}
        for resource, action in PROTECTED_OPERATIONS
        if (resource, action) in configured
    ]

    missing = [
        {"resource": resource, "action": action}
        for resource, action in PROTECTED_OPERATIONS
        if (resource, action) not in configured
    ]

    total = len(PROTECTED_OPERATIONS)

    return {
        "policy_version": version,
        "total_operations": total,
        "covered_operations": len(covered),
        "uncovered_operations": len(missing),
        "coverage_percent": round(
            len(covered) * 100 / total, 2
        ) if total else 100.0,
        "covered": covered,
        "uncovered": missing,
    }

@router.get("/traces/{evaluation_id}")
def get_policy_trace(
    evaluation_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)

    trace = policy_engine.get_trace(evaluation_id)
    if trace is None:
        raise HTTPException(
            status_code=404,
            detail="Policy evaluation trace not found",
        )

    return trace
