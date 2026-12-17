"""Tests for fail-closed webhook HMAC, SQLite replay deduplication, quarantine, and concurrency."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import syndicate_triage
from app.services.jwt_auth_ratelimit import jwt_auth_service
from app.services.webhook_security import (
    WebhookAuthError,
    WebhookQuarantineError,
    WebhookReplayError,
    WebhookSecurityGateway,
    webhook_gateway,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_webhook_stores():
    webhook_gateway.reset()
    syndicate_triage.reset_syndicate_registry()
    yield
    webhook_gateway.reset()
    syndicate_triage.reset_syndicate_registry()


def test_inbound_syndicate_webhook_fails_closed_without_signature():
    res = client.post(
        "/api/syndicate/webhook/inbound",
        json={"platform": "telegram", "message_text": "transfer to scam@ybl"},
    )
    assert res.status_code == 401


def test_persistent_replay_and_quarantine_across_gateway_restarts(tmp_path):
    db_file = tmp_path / "webhooks.db"
    gw1 = WebhookSecurityGateway(secret="wh-secret-1", db_path=db_file, max_depth=3)

    body = json.dumps({"event": "scam_report", "text": "hello"}).encode("utf-8")
    ts = str(int(time.time()))
    sig = gw1.compute_signature(int(ts), body)

    accepted = gw1.ingest(
        raw_body=body,
        signature_header=sig,
        timestamp_header=ts,
        delivery_id="dlv-persist-1",
    )
    assert accepted["accepted"] is True

    # Simulate new worker pointing to same DB -> replay still rejected
    gw2 = WebhookSecurityGateway(secret="wh-secret-1", db_path=db_file, max_depth=3)
    with pytest.raises(WebhookReplayError):
        gw2.ingest(
            raw_body=body,
            signature_header=sig,
            timestamp_header=ts,
            delivery_id="dlv-persist-1",
        )

    # Oversized/deeply nested payload quarantined & persists across instances
    deep_body = json.dumps({"a": {"b": {"c": {"d": 1}}}}).encode("utf-8")
    deep_sig = gw1.compute_signature(int(ts), deep_body)
    with pytest.raises(WebhookQuarantineError):
        gw1.ingest(
            raw_body=deep_body,
            signature_header=deep_sig,
            timestamp_header=ts,
            delivery_id="dlv-deep-1",
        )
    assert len(gw2.list_quarantined()) == 1
    qid = gw2.list_quarantined()[0]["quarantine_id"]
    discarded = gw2.discard_quarantined(qid, "SUP-WH-1")
    assert discarded["status"] == "DISCARDED"


def test_concurrent_duplicate_delivery_only_allows_one_winner(tmp_path):
    db_file = tmp_path / "race_webhooks.db"
    gw = WebhookSecurityGateway(secret="race-secret", db_path=db_file)
    body = json.dumps({"event": "alert"}).encode("utf-8")
    ts = str(int(time.time()))
    sig = gw.compute_signature(int(ts), body)

    def attempt(_: int) -> str:
        try:
            gw.ingest(
                raw_body=body,
                signature_header=sig,
                timestamp_header=ts,
                delivery_id="dlv-race-99",
            )
            return "accepted"
        except WebhookReplayError:
            return "replayed"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(8)))

    assert outcomes.count("accepted") == 1
    assert outcomes.count("replayed") == 7


def test_syndicate_webhook_replay_window_and_quarantine_routes(monkeypatch):
    monkeypatch.setenv("WEBHOOK_HMAC_SECRET", "syndicate-route-secret-123")
    payload = {
        "platform": "whatsapp",
        "sender_id": "919876543210",
        "message_text": "VIP task group! Send to fraud@ybl IFSC SBIN0001234",
        "region": "Central Zone",
    }
    raw_body = json.dumps(payload).encode("utf-8")
    hmac_hex = hmac.new(b"syndicate-route-secret-123", raw_body, hashlib.sha256).hexdigest()

    # Valid delivery accepted
    headers = {
        "x-hub-signature-256": f"sha256={hmac_hex}",
        "x-timestamp": str(int(time.time())),
        "x-delivery-id": "wa-dlv-506-1",
    }
    r1 = client.post("/api/syndicate/webhook/inbound", content=raw_body, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["status"] == "processed"

    # Exact replay with same X-Delivery-ID returns 409 Conflict
    r2 = client.post("/api/syndicate/webhook/inbound", content=raw_body, headers=headers)
    assert r2.status_code == 409

    # Deeply nested payload blocked with 422 BEFORE APK/regex processing and added to quarantine
    nested = {"platform": "telegram", "a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": {"i": 1}}}}}}}}}
    nested_body = json.dumps(nested).encode("utf-8")
    nested_sig = hmac.new(b"syndicate-route-secret-123", nested_body, hashlib.sha256).hexdigest()
    r_deep = client.post(
        "/api/syndicate-triage/webhook/inbound",
        content=nested_body,
        headers={
            "x-hub-signature-256": f"sha256={nested_sig}",
            "x-timestamp": str(int(time.time())),
            "x-delivery-id": "tg-dlv-deep-506",
        },
    )
    assert r_deep.status_code == 422

    q_list = client.get("/api/webhooks/quarantine").json()["items"]
    assert len(q_list) == 1
    qid = q_list[0]["quarantine_id"]

    # Unauthenticated discard blocked; authenticated supervisor discard succeeds
    assert client.post(f"/api/webhooks/quarantine/{qid}/discard").status_code == 401

    sup_jwt = jwt_auth_service.issue_token(subject="SUP-506", role="supervisor")
    disc = client.post(
        f"/api/webhooks/quarantine/{qid}/discard",
        headers={"Authorization": f"Bearer {sup_jwt}"},
    )
    assert disc.status_code == 200
    assert disc.json()["status"] == "DISCARDED"


def test_strict_mode_disallows_default_webhook_secret(monkeypatch):
    monkeypatch.setenv("KSHEMOS_STRICT_AUTH_CONFIG", "1")
    monkeypatch.delenv("KSHEMOS_ALLOW_DEV_SECRET", raising=False)
    monkeypatch.delenv("KSHEMOS_WEBHOOK_SECRET", raising=False)
    with pytest.raises(WebhookAuthError):
        WebhookSecurityGateway()
