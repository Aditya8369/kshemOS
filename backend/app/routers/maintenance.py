from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services import audit
from app.services.maintenance import maintenance_store

router = APIRouter(prefix="/api/maintenance", tags=["System Maintenance"])


class MaintenanceUpdate(BaseModel):
    enabled: bool
    announcement: str = Field(default="", max_length=500)


@router.get("/status")
def get_maintenance_status():
    return maintenance_store.get_state()


@router.put("/mode")
def update_maintenance_mode(
    payload: MaintenanceUpdate,
    principal: Principal = Depends(require_principal_roles("admin")),
):
    actor = principal.officer_id or principal.subject
    previous = maintenance_store.get_state()

    state = maintenance_store.set_state(
        enabled=payload.enabled,
        announcement=payload.announcement.strip(),
        actor=actor,
    )

    audit.record_event(
        actor_id=actor,
        actor_role=principal.role,
        action="MAINTENANCE_MODE_ENABLED" if payload.enabled else "MAINTENANCE_MODE_DISABLED",
        resource_type="system_maintenance",
        outcome="success",
        metadata={
            "previous_enabled": previous["enabled"],
            "enabled": state["enabled"],
            "announcement": state["announcement"],
        },
        source="maintenance_api",
    )

    return state
