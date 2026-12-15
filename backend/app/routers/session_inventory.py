"""API router for authenticated session inventory and remote session revocation."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException

from app.services.session_inventory import session_inventory_service

router = APIRouter(prefix="/api/auth/sessions", tags=["Session Inventory"])


@router.get("")
def list_active_sessions(
    x_actor_id: str = Header(...),
    x_session_id: str | None = Header(default=None),
):
    return {
        "sessions": session_inventory_service.list_sessions(
            principal_id=x_actor_id,
            current_session_id=x_session_id,
        )
    }


@router.post("/{session_id}/revoke")
def revoke_session(
    session_id: str,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(default="user"),
):
    try:
        return session_inventory_service.revoke_session(
            session_id=session_id,
            actor_id=x_actor_id,
            actor_role=x_actor_role,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/revoke-others")
def revoke_other_sessions(
    x_actor_id: str = Header(...),
    x_session_id: str = Header(...),
):
    return session_inventory_service.revoke_other_sessions(
        principal_id=x_actor_id,
        current_session_id=x_session_id,
    )
