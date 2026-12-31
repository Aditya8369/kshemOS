from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.certin_reporter import (
    CERTIN_CONTACT_INFO,
    CERTIN_INCIDENT_TYPES,
    draft_certin_report,
)

router = APIRouter(prefix="/api/certin", tags=["CERT-In 6-Hour Incident Reporter"])


class CertinDraftRequest(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=160)
    sector: str = Field(default="BFSI / Fintech", max_length=80)
    reporter_name: str = Field(default="", max_length=120)
    reporter_designation: str = Field(default="CISO / Security Lead", max_length=120)
    reporter_email: str = Field(default="", max_length=140)
    reporter_phone: str = Field(default="", max_length=40)
    detected_at_iso: str = Field(default="", max_length=64)
    incident_type: str = Field(
        default="Identity theft, spoofing, and phishing attacks",
        max_length=160,
    )
    severity: str = Field(default="high", max_length=24)
    affected_systems: str = Field(default="", max_length=1000)
    incident_summary: str = Field(default="", max_length=4000)
    iocs: list[str] | str = Field(default_factory=list)
    remediation_actions: str = Field(default="", max_length=3000)
    logs_preserved_180_days: bool = Field(default=True)
    ntp_synced: bool = Field(default=True)
    rbi_or_sebi_notified: bool = Field(default=False)


@router.get("/schema")
def get_certin_schema():
    return {
        "reporting_window_hours": 6,
        "incident_types": CERTIN_INCIDENT_TYPES,
        "contact": CERTIN_CONTACT_INFO,
    }


@router.post("/draft-report")
def draft_certin_report_endpoint(body: CertinDraftRequest):
    try:
        return draft_certin_report(
            organization_name=body.organization_name,
            sector=body.sector,
            reporter_name=body.reporter_name,
            reporter_designation=body.reporter_designation,
            reporter_email=body.reporter_email,
            reporter_phone=body.reporter_phone,
            detected_at_iso=body.detected_at_iso,
            incident_type=body.incident_type,
            severity=body.severity,
            affected_systems=body.affected_systems,
            incident_summary=body.incident_summary,
            iocs=body.iocs,
            remediation_actions=body.remediation_actions,
            logs_preserved_180_days=body.logs_preserved_180_days,
            ntp_synced=body.ntp_synced,
            rbi_or_sebi_notified=body.rbi_or_sebi_notified,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc