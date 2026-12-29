"""Unit and API tests for signed advisory webhook verification & replay protection (#1007)."""

from __future__ import annotations

import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import advisory_subscriptions
from app.services.advisory_webhook_security import (
    AdvisoryWebhookVerifier,
    WebhookVerificationError,
)


def test_webhook_verifier_accepts_valid_and_rejects_forged_expired_and_replayed():
    verifier = AdvisoryWebhookVerifier(max_skew_seconds=300)
    secret = "test-webhook-secret-xyz"
    verifier.register_secret("sub-1", secret)
    now = 1_700_000_000.0
    body = b'{"advisory_id":"ADV-1"}'
    ts = str(int(now))
    nonce = "nonce-001"
    sig = verifier.compute_signature(secret, ts, nonce, body)

    ok = verifier.verify_delivery(
        subscriber_id="sub-1",
        raw_body=body,
        signature=f"sha256={sig}",
        timestamp=ts,
        nonce=nonce,
        now_ts=now,
    )
    assert ok["verified"] is True

    # Replayed nonce -> rejected
    with pytest.raises(WebhookVerificationError) as exc_replay:
        verifier.verify_delivery(
            subscriber_id="sub-1",
            raw_body=body,
            signature=sig,
            timestamp=ts,
            nonce=nonce,
            now_ts=now + 10,
        )
    assert exc_replay.value.code == "nonce_replay"

    # Modified body -> invalid signature
    with pytest.raises(WebhookVerificationError) as exc_sig:
        verifier.verify_delivery(
            subscriber_id="sub-1",
            raw_body=b'{"advisory_id":"TAMPERED"}',
            signature=sig,
            timestamp=ts,
            nonce="nonce-002",
            now_ts=now,
        )
    assert exc_sig.value.code == "invalid_signature"

    # Expired timestamp -> rejected
    old_ts = str(int(now - 301))
    old_sig = verifier.compute_signature(secret, old_ts, "nonce-003", body)
    with pytest.raises(WebhookVerificationError) as exc_ts:
        verifier.verify_delivery(
            subscriber_id="sub-1",
            raw_body=body,
            signature=old_sig,
            timestamp=old_ts,
            nonce="nonce-003",
            now_ts=now,
        )
    assert exc_ts.value.code == "timestamp_out_of_window"

    # Missing header -> rejected
    with pytest.raises(WebhookVerificationError) as exc_miss:
        verifier.verify_delivery(
            subscriber_id="sub-1",
            raw_body=body,
            signature=None,
            timestamp=ts,
            nonce="nonce-004",
            now_ts=now,
        )
    assert exc_miss.value.code == "missing_headers"
    # Secret must never appear in audit trail
    assert secret not in str(verifier.get_audit_log())


def test_webhook_verify_api_endpoint(monkeypatch):
    verifier = AdvisoryWebhookVerifier(max_skew_seconds=300)
    secret = "api-sub-secret"
    verifier.register_secret("sub-api", secret)
    monkeypatch.setattr(advisory_subscriptions, "advisory_webhook_verifier", verifier)

    test_app = FastAPI()
    test_app.include_router(advisory_subscriptions.router)
    client = TestClient(test_app)

    body = b'{"event":"advisory_published"}'
    ts = str(int(time.time()))
    nonce = "api-nonce-1"
    sig = verifier.compute_signature(secret, ts, nonce, body)

    headers = {
        "X-KshemOS-Subscriber-Id": "sub-api",
        "X-KshemOS-Timestamp": ts,
        "X-KshemOS-Nonce": nonce,
        "X-KshemOS-Signature": sig,
    }
    assert client.post("/api/advisory-subscriptions/webhook/verify", content=body, headers=headers).status_code == 200
    assert client.post("/api/advisory-subscriptions/webhook/verify", content=body, headers=headers).status_code == 403
    bad_headers = {**headers, "X-KshemOS-Nonce": "api-nonce-2", "X-KshemOS-Signature": "deadbeef"}
    assert client.post("/api/advisory-subscriptions/webhook/verify", content=body, headers=bad_headers).status_code == 401
