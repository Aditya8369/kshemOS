"""API router for thread-safe versioned fraud graph OCC and jurisdiction isolation."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_region_access
from app.services.graph_occ_store import GraphVersionConflictError, graph_occ_store

router = APIRouter(prefix="/api/graph-occ", tags=["graph-occ"])


class EdgeMutationRequest(BaseModel):
    source: str = Field(..., min_length=1)
    target: str = Field(..., min_length=1)
    relationship_type: str = Field(default="UPI_TRANSFER")
    jurisdiction: str = Field(..., min_length=2)
    case_id: str = Field(..., min_length=2)
    expected_version: int | None = None


@router.get("/snapshot")
def get_scoped_snapshot(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Return a point-in-time graph snapshot projected strictly to the verified caller's scope."""
    allowed_jurisdictions = set(principal.jurisdictions) | set(principal.regions)
    return graph_occ_store.project_subgraph(
        role=principal.role,
        jurisdictions=allowed_jurisdictions,
        case_ids=set(principal.case_ids),
    )


@router.post("/edges")
def add_edge_with_occ(
    payload: EdgeMutationRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Atomically add a fraud-graph edge with optimistic concurrency control."""
    if principal.role != "admin":
        allowed = set(principal.jurisdictions) | set(principal.regions)
        if principal.jurisdiction_id is not None:
            require_region_access(payload.jurisdiction, principal)
        elif "*" not in allowed and payload.jurisdiction not in allowed:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: edge jurisdiction outside caller scope",
            )

    try:
        snap = graph_occ_store.add_edge_occ(**payload.model_dump())
        return {
            "version": snap.version,
            "node_count": len(snap.nodes),
            "edge_count": len(snap.edges),
        }
    except GraphVersionConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "graph_version_conflict",
                "expected_version": exc.expected_version,
                "actual_version": exc.actual_version,
            },
        ) from exc
