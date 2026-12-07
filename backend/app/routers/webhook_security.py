"""API router for zero-trust webhook ingestion and quarantine inspection."""

from fastapi import APIRouter, Header, HTTPException, Request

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
def list_quarantined_webhooks() -> dict:
    """Inspect quarantined webhook deliveries."""
    return {"items": webhook_gateway.list_quarantined()}
