"""API router for transactional OCC fraud graph mutations, time-travel snapshots, and delta logs."""

from fastapi import APIRouter, Depends, HTTPException, Query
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
    as_of_version: int | None = Query(default=None, ge=0),
    max_nodes: int | None = Query(default=None, ge=1, le=5000),
    max_edges: int | None = Query(default=None, ge=1, le=10000),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Return a bounded point-in-time graph snapshot projected strictly to the caller's scope."""
    allowed_jurisdictions = set(principal.jurisdictions) | set(principal.regions)
    return graph_occ_store.project_subgraph(
        role=principal.role,
        jurisdictions=allowed_jurisdictions,
        case_ids=set(principal.case_ids),
        as_of_version=as_of_version,
        max_nodes=max_nodes,
        max_edges=max_edges,
    )


@router.get("/deltas")
def list_graph_deltas(
    since_version: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Return append-only graph mutation deltas for forensic replay (admin only)."""
    if principal.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required to read raw graph delta log")
    return {"deltas": graph_occ_store.list_deltas(since_version=since_version, limit=limit)}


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
