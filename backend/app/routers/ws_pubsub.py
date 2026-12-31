"""API & WebSocket router for distributed incident triage pub/sub and replay."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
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


def _extract_ws_bearer_credentials(websocket: WebSocket) -> HTTPAuthorizationCredentials | None:
    auth_header = websocket.headers.get("authorization", "")
    if not auth_header:
        return None
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token.strip())


def _authenticate_websocket(websocket: WebSocket) -> Principal | None:
    credentials = _extract_ws_bearer_credentials(websocket)
    try:
        return get_current_principal(credentials)
    except HTTPException:
        return None


@router.websocket("/ws/{channel}")
async def websocket_triage_stream(websocket: WebSocket, channel: str, last_seq: int | None = None):
    principal = _authenticate_websocket(websocket)
    if principal is None:
        await websocket.close(code=4401, reason="Unauthorized")
        return

    await websocket.accept()
    sub_id = str(uuid.uuid4())
    loop = asyncio.get_running_loop()
    wake_event = asyncio.Event()
    control_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=16)

    resync_required = (
        last_seq is not None and default_event_broker.bus.needs_resync(channel, last_seq)
    )
    sub = default_event_broker.subscribe(channel, sub_id, last_seq=last_seq)
    sub.set_notifier(loop, wake_event)

    async def _sender() -> None:
        if resync_required:
            await websocket.send_json({"type": "resync_required", "channel": channel, "last_seq": last_seq})
        while True:
            while not control_queue.empty():
                ctrl_msg = control_queue.get_nowait()
                await websocket.send_json(ctrl_msg)
            for ev in sub.drain():
                await websocket.send_json(ev)
            if sub.evicted:
                await websocket.close(code=1008, reason="Slow consumer evicted")
                return
            wake_event.clear()
            if not sub.queue and control_queue.empty() and not sub.evicted:
                await wake_event.wait()

    async def _receiver() -> None:
        try:
            while True:
                msg = await websocket.receive_json()
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    try:
                        control_queue.put_nowait({"type": "pong"})
                        wake_event.set()
                    except asyncio.QueueFull:
                        pass
        except WebSocketDisconnect:
            return

    sender_task = asyncio.create_task(_sender())
    receiver_task = asyncio.create_task(_receiver())
    try:
        done, pending = await asyncio.wait(
            {sender_task, receiver_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            exc = task.exception()
            if exc is not None and not isinstance(exc, WebSocketDisconnect):
                raise exc
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        default_event_broker.unsubscribe(channel, sub_id)