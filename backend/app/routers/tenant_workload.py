"""Tenant workload quota and operator endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services.tenant_workload import workload_manager

router = APIRouter(prefix="/api/workloads", tags=["Tenant Workload Isolation"])


class AdmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workload: str = Field(default="batch", pattern="^(batch|critical)$")
    idempotency_key: str = Field(min_length=1, max_length=128)


def authenticated_tenant(principal: Principal) -> str:
    tenant = principal.tenant_id
    if not isinstance(tenant, str) or not tenant.strip():
        raise HTTPException(status_code=403, detail="Verified tenant identity required")
    return tenant.strip()


@router.post("/admit")
def admit_workload(
    body: AdmissionRequest,
    principal: Principal = Depends(get_current_principal),
):
    tenant = authenticated_tenant(principal)
    decision = workload_manager.admit(
        tenant,
        workload=body.workload,
        idempotency_key=body.idempotency_key,
    )
    status_code = {
        "allow": 202,
        "defer": 429,
        "reject": 503,
    }[decision.outcome]
    if decision.outcome != "allow":
        raise HTTPException(
            status_code=status_code,
            detail=decision.as_dict(),
            headers={"Retry-After": str(decision.retry_after or 5)},
        )
    return decision.as_dict()


@router.get("/usage")
def tenant_usage(principal: Principal = Depends(get_current_principal)):
    return workload_manager.usage(authenticated_tenant(principal))


@router.get("/operator")
def operator_usage(
    principal: Principal = Depends(require_principal_roles("admin")),
):
    return workload_manager.operator_status()


@router.post("/{job_id}/complete")
def complete_workload(
    job_id: str,
    principal: Principal = Depends(get_current_principal),
):
    tenant = authenticated_tenant(principal)
    result = workload_manager.complete(tenant, job_id)
    if not result["completed"]:
        raise HTTPException(status_code=404, detail="Active tenant job not found")
    return result
