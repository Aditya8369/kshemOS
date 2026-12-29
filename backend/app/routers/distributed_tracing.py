"""Tenant-scoped trace search and service dependency health."""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.security import Principal, get_current_principal, has_permission
from app.services import distributed_tracing as tracing

router = APIRouter(prefix="/api/tracing", tags=["Distributed Tracing"])


def _authorize(principal):
    if not (
        has_permission(principal, "incidents", "read")
        or principal.role == "admin"
    ):
        raise HTTPException(status_code=403, detail="Trace access forbidden")


@router.get("/dependencies")
def dependencies(
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    return tracing.dependency_health(tenant_id=principal.tenant_id, is_admin=principal.role == 'admin')


@router.get("/traces")
def traces(
    trace_id: str | None = None,
    service: str | None = None,
    operation: str | None = None,
    status: str | None = Query(None, pattern="^(ok|error)$"),
    limit: int = Query(100, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    return {
        "traces": tracing.search_traces(
            tenant_id=principal.tenant_id,
            is_admin=principal.role == "admin",
            trace_id=trace_id,
            service=service,
            operation=operation,
            status=status,
            limit=limit,
        )
    }


@router.get("/spans")
def export_spans(
    limit: int = Query(100, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
):
    """Export bounded structured JSON span records scoped to the caller's tenant."""
    _authorize(principal)
    spans = tracing.export_spans(
        tenant_id=principal.tenant_id,
        is_admin=principal.role == "admin",
        limit=limit,
    )
    return {"spans": spans, "count": len(spans)}
