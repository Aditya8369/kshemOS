"""Admin API for detection performance metrics and anomaly alerts."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.detection_performance import detection_monitor

router = APIRouter(
    prefix="/api/admin/detection-performance",
    tags=["Detection Performance Monitoring"],
)


class ThresholdUpdate(BaseModel):
    latency_threshold_ms: float | None = Field(default=None, ge=0)
    failure_rate_threshold: float | None = Field(
        default=None, ge=0, le=1
    )
    sensitivity: float | None = Field(default=None, ge=0.1, le=10)


def require_admin(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Administrator access required",
        )
    return principal


@router.get("/metrics")
def get_detection_metrics(
    module: str | None = None,
    _: Principal = Depends(require_admin),
) -> dict:
    return {
        "metrics": detection_monitor.get_metrics(module),
    }


@router.get("/alerts")
def get_detection_alerts(
    status: str | None = None,
    _: Principal = Depends(require_admin),
) -> dict:
    if status not in (None, "open", "acknowledged", "dismissed"):
        raise HTTPException(status_code=400, detail="Invalid alert status")

    return {
        "alerts": detection_monitor.list_alerts(status),
    }


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_detection_alert(
    alert_id: str,
    _: Principal = Depends(require_admin),
) -> dict:
    alert = detection_monitor.acknowledge_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"alert": alert}


@router.post("/alerts/{alert_id}/dismiss")
def dismiss_detection_alert(
    alert_id: str,
    _: Principal = Depends(require_admin),
) -> dict:
    alert = detection_monitor.dismiss_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"alert": alert}


@router.patch("/thresholds")
def update_detection_thresholds(
    payload: ThresholdUpdate,
    _: Principal = Depends(require_admin),
) -> dict:
    detection_monitor.configure(**payload.model_dump(exclude_unset=True))
    return {
        "message": "Detection thresholds updated",
        "latency_threshold_ms": detection_monitor.latency_threshold_ms,
        "failure_rate_threshold": detection_monitor.failure_rate_threshold,
    }
