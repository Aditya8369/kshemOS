"""API router for thread-safe versioned fraud graph OCC and jurisdiction isolation."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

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
    role: str = Query(default="officer"),
    jurisdictions: str = Query(default=""),
    case_ids: str = Query(default=""),
) -> dict:
    """Return a point-in-time graph snapshot projected to the caller's scope."""
    j_set = {j.strip() for j in jurisdictions.split(",") if j.strip()}
    c_set = {c.strip() for c in case_ids.split(",") if c.strip()}
    return graph_occ_store.project_subgraph(role=role, jurisdictions=j_set, case_ids=c_set)


@router.post("/edges")
def add_edge_with_occ(payload: EdgeMutationRequest) -> dict:
    """Atomically add a fraud-graph edge with optimistic concurrency control."""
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
