"""System health and readiness endpoints."""
from fastapi import APIRouter, HTTPException

from app.services.system_health import system_health_service

router = APIRouter(prefix="/health", tags=["System Health"])


@router.get("/live")
def liveness():
    return system_health_service.liveness()


@router.get("/ready")
def readiness():
    result = system_health_service.readiness()
    if result["status"] != "healthy":
        raise HTTPException(status_code=503, detail=result)
    return result


@router.get("")
def diagnostics():
    return system_health_service.diagnostics()
