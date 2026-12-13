"""API & WebSocket router for distributed incident triage pub/sub and replay."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.ws_pubsub_broker import default_event_broker

router = APIRouter(prefix="/api/ws-pubsub", tags=["ws-pubsub"])


class PublishEventRequest(BaseModel):
    channel: str = Field(..., min_length=1)
    payload: dict = Field(default_factory=dict)


@router.post("/publish")
def publish_triage_event(
    req: PublishEventRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Publish a sequenced incident triage event across all connected brokers."""
    return default_event_broker.publish(req.channel, req.payload)


@router.get("/replay/{channel}")
def replay_missed_events(
    channel: str,
    last_seq: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Return missed events after last_seq for a channel, signaling resync if ring truncated."""
    resync_required = default_event_broker.bus.needs_resync(channel, last_seq)
    events = default_event_broker.bus.replay_since(channel, last_seq)
    return {
        "channel": channel,
        "last_seq": last_seq,
        "resync_required": resync_required,
        "events": events,
    }


@router.websocket("/ws/{channel}")
async def websocket_triage_stream(websocket: WebSocket, channel: str, last_seq: int | None = None):
    await websocket.accept()
    sub_id = str(uuid.uuid4())
    resync_required = (
        last_seq is not None and default_event_broker.bus.needs_resync(channel, last_seq)
    )
    sub = default_event_broker.subscribe(channel, sub_id, last_seq=last_seq)
    try:
        if resync_required:
            await websocket.send_json({"type": "resync_required", "channel": channel, "last_seq": last_seq})
        for ev in sub.drain():
            await websocket.send_json(ev)
        while True:
            msg = await websocket.receive_json()
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        default_event_broker.unsubscribe(channel, sub_id)