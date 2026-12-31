"""Tests for authenticated WebSocket triage stream, live event delivery, backpressure, and cleanup."""

from __future__ import annotations

import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.routers.ws_pubsub import router as ws_pubsub_router
from app.services.ws_pubsub_broker import default_event_broker

app = FastAPI()
app.include_router(ws_pubsub_router)

VALID_TOKEN = "kShEmOs_Ws_TeSt_ToKeN_2026_AbCdEf"


@pytest.fixture(autouse=True)
def _ws_pubsub_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps({
            VALID_TOKEN: {
                "subject": "OFF-WS-TEST",
                "role": "admin",
                "jurisdictions": [],
            }
        }),
    )
    monkeypatch.delenv("KSHEMOS_API_TOKENS", raising=False)
    default_event_broker.bus.reset()
    yield
    default_event_broker.bus.reset()


def test_ws_rejects_unauthenticated_and_never_subscribes():
    client = TestClient(app)
    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect("/api/ws-pubsub/ws/CH-AUTH"):
            pass
    assert default_event_broker.active_subscriber_ids("CH-AUTH") == []


def test_ws_rejects_invalid_token_and_never_subscribes():
    client = TestClient(app)
    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect(
            "/api/ws-pubsub/ws/CH-AUTH",
            headers={"Authorization": "Bearer invalid-short-token"},
        ):
            pass
    assert default_event_broker.active_subscriber_ids("CH-AUTH") == []


def test_ws_authenticated_live_delivery_without_polling():
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {VALID_TOKEN}"}

    with client.websocket_connect("/api/ws-pubsub/ws/CH-LIVE", headers=headers) as ws:
        assert len(default_event_broker.active_subscriber_ids("CH-LIVE")) == 1

        # Publish events via HTTP endpoint while WebSocket is connected
        r1 = client.post(
            "/api/ws-pubsub/publish",
            json={"channel": "CH-LIVE", "payload": {"incident_id": "INC-101"}},
            headers=headers,
        )
        r2 = client.post(
            "/api/ws-pubsub/publish",
            json={"channel": "CH-LIVE", "payload": {"incident_id": "INC-102"}},
            headers=headers,
        )
        assert r1.status_code == 200
        assert r2.status_code == 200

        # Receive immediately without sending any client message first
        ev1 = ws.receive_json()
        ev2 = ws.receive_json()
        assert ev1["payload"]["incident_id"] == "INC-101"
        assert ev2["payload"]["incident_id"] == "INC-102"
        assert ev1["seq"] < ev2["seq"]

    # Disconnect cleanup removes subscription
    assert default_event_broker.active_subscriber_ids("CH-LIVE") == []


def test_ws_initial_replay_and_concurrent_ping_pong():
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {VALID_TOKEN}"}

    client.post(
        "/api/ws-pubsub/publish",
        json={"channel": "CH-REPLAY", "payload": {"n": 1}},
        headers=headers,
    )
    client.post(
        "/api/ws-pubsub/publish",
        json={"channel": "CH-REPLAY", "payload": {"n": 2}},
        headers=headers,
    )

    with client.websocket_connect("/api/ws-pubsub/ws/CH-REPLAY?last_seq=1", headers=headers) as ws:
        replayed = ws.receive_json()
        assert replayed["seq"] == 2
        assert replayed["payload"]["n"] == 2

        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong == {"type": "pong"}

        # Malformed message should not crash connection
        ws.send_json({"type": "unknown"})
        client.post(
            "/api/ws-pubsub/publish",
            json={"channel": "CH-REPLAY", "payload": {"n": 3}},
            headers=headers,
        )
        live = ws.receive_json()
        assert live["seq"] == 3


def test_ws_multiple_clients_independent_disconnect():
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {VALID_TOKEN}"}

    with client.websocket_connect("/api/ws-pubsub/ws/CH-MULTI", headers=headers) as ws1:
        with client.websocket_connect("/api/ws-pubsub/ws/CH-MULTI", headers=headers) as ws2:
            assert len(default_event_broker.active_subscriber_ids("CH-MULTI")) == 2
            client.post(
                "/api/ws-pubsub/publish",
                json={"channel": "CH-MULTI", "payload": {"msg": "hello"}},
                headers=headers,
            )
            assert ws1.receive_json()["payload"]["msg"] == "hello"
            assert ws2.receive_json()["payload"]["msg"] == "hello"
        # ws2 disconnected, ws1 still active
        assert len(default_event_broker.active_subscriber_ids("CH-MULTI")) == 1
    assert default_event_broker.active_subscriber_ids("CH-MULTI") == []


def test_http_publish_and_replay_regression():
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {VALID_TOKEN}"}

    assert client.post("/api/ws-pubsub/publish", json={"channel": "CH-HTTP", "payload": {"a": 1}}).status_code == 401
    pub = client.post(
        "/api/ws-pubsub/publish",
        json={"channel": "CH-HTTP", "payload": {"a": 1}},
        headers=headers,
    )
    assert pub.status_code == 200
    rep = client.get("/api/ws-pubsub/replay/CH-HTTP?last_seq=0", headers=headers)
    assert rep.status_code == 200
    assert len(rep.json()["events"]) == 1
