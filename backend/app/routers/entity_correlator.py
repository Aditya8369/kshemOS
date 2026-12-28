from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.entity_normalizer import correlate_incident_cases

router = APIRouter(prefix="/api/correlator", tags=["Entity Deduplicator & Correlator"])


class IncidentCaseInput(BaseModel):
    case_id: str = Field(..., min_length=1, max_length=40)
    district: str = Field(default="Pune", max_length=64)
    amount_inr: float = Field(default=0.0, ge=0.0)
    typology: str = Field(default="general_fraud", max_length=64)
    phones: list[str] = Field(default_factory=list)
    vpas: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    accounts: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)


class CorrelateRequest(BaseModel):
    cases: list[IncidentCaseInput] = Field(..., min_length=1, max_length=100)


@router.post("/correlate")
def correlate_cases_endpoint(body: CorrelateRequest):
    try:
        return correlate_incident_cases([c.model_dump() for c in body.cases])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc