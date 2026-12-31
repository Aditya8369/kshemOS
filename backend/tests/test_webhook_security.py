"""Tests for zero-trust webhook HMAC verification, replay window, and quarantine."""

import json

import pytest

from app.services.webhook_security import (
    WebhookAuthError,
    WebhookQuarantineError,
    WebhookReplayError,
    WebhookSecurityGateway,
)


def test_valid_webhook_and_replay_deduplication():
    gw = WebhookSecurityGateway(secret="test-secret")
    body = json.dumps({"event": "scam_forward", "phone": "+919876543210"}).encode("utf-8")
    sig = gw.compute_signature(1000, body)

    res = gw.ingest(
        raw_body=body,
        signature_header=sig,
        timestamp_header="1000",
        delivery_id="deliv-1",
        now=1050,
    )
    assert res["accepted"] is True

    with pytest.raises(WebhookReplayError):
        gw.ingest(
            raw_body=body,
            signature_header=sig,
            timestamp_header="1000",
            delivery_id="deliv-1",
            now=1060,
        )


def test_stale_timestamp_and_invalid_sig_rejected():
    gw = WebhookSecurityGateway(secret="test-secret")
    body = b'{"ok":true}'
    sig = gw.compute_signature(1000, body)

    with pytest.raises(WebhookAuthError, match="replay window"):
        gw.ingest(
            raw_body=body,
            signature_header=sig,
            timestamp_header="1000",
            delivery_id="deliv-2",
            now=1400,
        )

    with pytest.raises(WebhookAuthError, match="Invalid X-Signature-256"):
        gw.ingest(
            raw_body=body,
            signature_header="sha256=deadbeef",
            timestamp_header="1000",
            delivery_id="deliv-3",
            now=1005,
        )


def test_deeply_nested_payload_is_quarantined():
    gw = WebhookSecurityGateway(secret="test-secret", max_depth=3)
    nested = {"a": {"b": {"c": {"d": 1}}}}
    body = json.dumps(nested).encode("utf-8")
    sig = gw.compute_signature(1000, body)

    with pytest.raises(WebhookQuarantineError):
        gw.ingest(
            raw_body=body,
            signature_header=sig,
            timestamp_header="1000",
            delivery_id="deliv-deep",
            now=1001,
        )
    assert len(gw.list_quarantined()) == 1
    assert gw.list_quarantined()[0]["delivery_id"] == "deliv-deep"
import hashlib
import hmac
import json
import time

import pytest

from app.services.webhook_security import (
    WebhookAuthError,
    WebhookReplayError,
    WebhookSecurityGateway,
)


def test_previous_secret_remains_valid_during_rotation():
    old_secret = "previous-webhook-secret-123456"
    new_secret = "current-webhook-secret-123456"

    gateway = WebhookSecurityGateway(
        secret=new_secret,
        previous_secrets=[old_secret],
    )

    body = json.dumps({"event": "rotation"}).encode()
    timestamp = int(time.time())
    signature = hmac.new(
        old_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    result = gateway.verify_provider_webhook(
        raw_body=body,
        headers={
            "x-hub-signature-256": f"sha256={signature}",
            "x-timestamp": str(timestamp),
            "x-delivery-id": "rotation-old-secret-1",
        },
    )

    assert result["accepted"] is True


def test_current_secret_valid_after_rotation():
    gateway = WebhookSecurityGateway(
        secret="current-webhook-secret-123456",
        previous_secrets=["previous-webhook-secret-123456"],
    )

    body = b'{"event":"current"}'
    timestamp = int(time.time())
    signature = hmac.new(
        gateway._secret,
        body,
        hashlib.sha256,
    ).hexdigest()

    result = gateway.verify_provider_webhook(
        raw_body=body,
        headers={
            "x-hub-signature-256": f"sha256={signature}",
            "x-timestamp": str(timestamp),
            "x-delivery-id": "rotation-current-secret-1",
        },
    )

    assert result["accepted"] is True


def test_expired_provider_webhook_is_rejected():
    gateway = WebhookSecurityGateway(secret="timestamp-secret-123456")

    body = b'{"event":"expired"}'
    old_timestamp = int(time.time()) - 600
    signature = hmac.new(
        gateway._secret,
        body,
        hashlib.sha256,
    ).hexdigest()

    with pytest.raises(WebhookAuthError):
        gateway.verify_provider_webhook(
            raw_body=body,
            headers={
                "x-hub-signature-256": f"sha256={signature}",
                "x-timestamp": str(old_timestamp),
                "x-delivery-id": "expired-delivery-1",
            },
        )


def test_provider_webhook_requires_timestamp():
    gateway = WebhookSecurityGateway(secret="timestamp-secret-123456")
    body = b'{"event":"missing-timestamp"}'
    signature = hmac.new(
        gateway._secret,
        body,
        hashlib.sha256,
    ).hexdigest()

    with pytest.raises(WebhookAuthError):
        gateway.verify_provider_webhook(
            raw_body=body,
            headers={
                "x-hub-signature-256": f"sha256={signature}",
                "x-delivery-id": "missing-timestamp-1",
            },
        )


def test_provider_webhook_requires_delivery_identifier():
    gateway = WebhookSecurityGateway(secret="delivery-secret-123456")
    body = b'{"event":"missing-id"}'
    timestamp = int(time.time())
    signature = hmac.new(
        gateway._secret,
        body,
        hashlib.sha256,
    ).hexdigest()

    with pytest.raises(WebhookAuthError):
        gateway.verify_provider_webhook(
            raw_body=body,
            headers={
                "x-hub-signature-256": f"sha256={signature}",
                "x-timestamp": str(timestamp),
            },
        )


def test_provider_webhook_rejects_duplicate_delivery():
    gateway = WebhookSecurityGateway(secret="replay-secret-123456")
    body = b'{"event":"duplicate"}'
    timestamp = int(time.time())
    signature = hmac.new(
        gateway._secret,
        body,
        hashlib.sha256,
    ).hexdigest()

    headers = {
        "x-hub-signature-256": f"sha256={signature}",
        "x-timestamp": str(timestamp),
        "x-delivery-id": "duplicate-delivery-1",
    }

    gateway.verify_provider_webhook(raw_body=body, headers=headers)

    with pytest.raises(WebhookReplayError):
        gateway.verify_provider_webhook(raw_body=body, headers=headers)
