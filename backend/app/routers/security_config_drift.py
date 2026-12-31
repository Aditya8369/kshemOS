"""Admin-only security configuration drift APIs."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.routers.policy_admin import require_policy_admin
from app.services import security_config_drift as drift
from app.services.config_drift_remediation import generate_remediation_diff


router = APIRouter(
    prefix="/api/security-config",
    tags=["security-configuration-drift"],
)


class BaselineRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class DetectionRequest(BaseModel):
    baseline_id: str = Field(min_length=1)


class ClassificationRequest(BaseModel):
    classification: str
    note: str | None = Field(default=None, max_length=500)


class RemediationDiffRequest(BaseModel):
    baseline: dict = Field(default_factory=dict)
    live: dict = Field(default_factory=dict)


@router.post("/drift/remediation-diff")
def compute_remediation_diff(
    payload: RemediationDiffRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Compute a deterministic baseline-vs-live security config remediation diff (secrets redacted)."""
    require_policy_admin(principal)
    return generate_remediation_diff(payload.baseline, payload.live)


@router.post("/baselines", status_code=201)
def create_baseline(
    payload: BaselineRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    return drift.create_baseline(
        name=payload.name.strip(),
        description=payload.description,
        actor_id=principal.subject or "unknown",
        actor_role=principal.role,
    )


@router.get("/baselines")
def get_baselines(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    return {"baselines": drift.list_baselines()}


@router.get("/baselines/{baseline_id}")
def get_baseline(
    baseline_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    baseline = drift.get_baseline(baseline_id)
    if baseline is None:
        raise HTTPException(status_code=404, detail="Baseline not found")
    return baseline


@router.post("/drift/detect")
def detect_drift(
    payload: DetectionRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    report = drift.detect_drift(
        baseline_id=payload.baseline_id,
        actor_id=principal.subject or "unknown",
        actor_role=principal.role,
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Baseline not found")
    return report


@router.get("/drift/reports")
def get_reports(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    return {"reports": drift.list_reports()}


@router.get("/drift/{report_id}")
def get_report(
    report_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    report = drift.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Drift report not found")
    return report


@router.post("/drift/{report_id}/classify")
def classify_report(
    report_id: str,
    payload: ClassificationRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    try:
        report = drift.classify_report(
            report_id=report_id,
            classification=payload.classification,
            note=payload.note,
            actor_id=principal.subject or "unknown",
            actor_role=principal.role,
        )
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Classification must be approved or unexpected",
        )
    if report is None:
        raise HTTPException(status_code=404, detail="Drift report not found")
    return report



@router.post("/health")
def assess_security_health(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    return drift.assess_security_configuration()


@router.get("/health/history")
def get_security_health_history(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    require_policy_admin(principal)
    return {"assessments": drift.list_security_assessments()}
