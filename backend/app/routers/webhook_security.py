"""API router for zero-trust webhook ingestion and persistent quarantine management."""

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.security import Principal, get_current_principal
from app.services.webhook_security import (
    WebhookAuthError,
    WebhookQuarantineError,
    WebhookReplayError,
    webhook_gateway,
)

router = APIRouter(prefix="/api/webhooks", tags=["webhook-security"])


@router.post("/ingest")
async def ingest_signed_webhook(
    request: Request,
    x_signature_256: str = Header(default=""),
    x_timestamp: str = Header(default=""),
    x_delivery_id: str = Header(default=""),
) -> dict:
    """Verify HMAC-SHA256 signature, replay window, delivery ID, and payload safety."""
    raw_body = await request.body()
    try:
        return webhook_gateway.ingest(
            raw_body=raw_body,
            signature_header=x_signature_256,
            timestamp_header=x_timestamp,
            delivery_id=x_delivery_id,
        )
    except WebhookAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except WebhookReplayError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except WebhookQuarantineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/quarantine")
def list_quarantined_webhooks(status: str | None = None) -> dict:
    """Inspect quarantined webhook deliveries."""
    return {"items": webhook_gateway.list_quarantined(status_filter=status)}


@router.post("/quarantine/{quarantine_id}/discard")
def discard_quarantined_webhook(
    quarantine_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Discard a quarantined webhook delivery with verified supervisor attribution."""
    try:
        return webhook_gateway.discard_quarantined(quarantine_id, principal.officer_id or principal.subject)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/quarantine/{quarantine_id}/replay")
def replay_quarantined_webhook(
    quarantine_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Validate and mark a quarantined webhook delivery as replayed."""
    try:
        return webhook_gateway.replay_quarantined(quarantine_id, principal.officer_id or principal.subject)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WebhookQuarantineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
