import json
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services import audit, webhook_delivery

router = APIRouter(prefix="/api/webhooks", tags=["Webhook Management"])
bearer = HTTPBearer(auto_error=False)


def require_webhook_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> str:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Administrator authentication required")

    try:
        configured = json.loads(os.getenv("WEBHOOK_ADMIN_TOKENS", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="Invalid administrator configuration") from exc

    if not isinstance(configured, dict):
        raise HTTPException(status_code=503, detail="Invalid administrator configuration")

    for token, admin_id in configured.items():
        if (
            isinstance(token, str)
            and len(token) >= 32
            and isinstance(admin_id, str)
            and admin_id.strip()
            and secrets.compare_digest(credentials.credentials, token)
        ):
            return admin_id.strip()

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid administrator credentials",
    )


@router.post("", status_code=201)
def create_webhook(payload: dict, admin_id: str = Depends(require_webhook_admin)):
    try:
        result = webhook_delivery.register_webhook(
            name=payload.get("name", ""),
            endpoint=payload.get("endpoint", ""),
            events=payload.get("events", []),
            secret=payload.get("secret", ""),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit.record_event(
        actor_id=admin_id,
        actor_role="admin",
        action="WEBHOOK_REGISTERED",
        resource_type="webhook",
        resource_id=result["webhook_id"],
        metadata={"name": result["name"], "events": result["events"]},
    )
    return result


@router.get("")
def get_webhooks(admin_id: str = Depends(require_webhook_admin)):
    return webhook_delivery.list_webhooks()


@router.post("/{webhook_id}/deliveries")
def add_delivery(
    webhook_id: str,
    payload: dict,
    admin_id: str = Depends(require_webhook_admin),
):
    try:
        result = webhook_delivery.record_delivery(
            webhook_id=webhook_id,
            event_type=payload.get("event_type", ""),
            http_status=payload.get("http_status", 0),
            error=payload.get("error"),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit.record_event(
        actor_id=admin_id,
        actor_role="admin",
        action="WEBHOOK_DELIVERY_RECORDED",
        resource_type="webhook",
        resource_id=webhook_id,
        outcome="success" if result["status"] == "delivered" else "failure",
        metadata={
            "event_type": result["event_type"],
            "http_status": result["http_status"],
            "delivery_status": result["status"],
        },
    )
    return result


@router.get("/deliveries")
def get_deliveries(
    webhook_id: str | None = None,
    failed_only: bool = False,
    limit: int = 100,
    admin_id: str = Depends(require_webhook_admin),
):
    return webhook_delivery.list_deliveries(webhook_id, failed_only, limit)
