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
