"""Regression #804: syndicate webhook must not fall back to a hardcoded public secret."""
import hashlib
import hmac as hmac_mod
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

# Import under default (dev) env; strict env is applied per-test below.
from app.services import syndicate_triage  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("WEBHOOK_HMAC_SECRET", raising=False)
    monkeypatch.delenv("KSHEMOS_STRICT_AUTH_CONFIG", raising=False)
    monkeypatch.delenv("KSHEMOS_ENV", raising=False)
    yield


def test_inbound_webhook_fails_closed_in_strict_mode(monkeypatch):
    monkeypatch.setenv("KSHEMOS_STRICT_AUTH_CONFIG", "1")
    with pytest.raises(ValueError):
        syndicate_triage.process_inbound_webhook(
            {"message_text": "hello"}, raw_body=b"{}", headers={}
        )


def test_inbound_webhook_uses_configured_secret(monkeypatch):
    monkeypatch.setenv("KSHEMOS_STRICT_AUTH_CONFIG", "1")
    monkeypatch.setenv("WEBHOOK_HMAC_SECRET", "real-webhook-secret-32-bytes-ok!!")

    body = json.dumps({"platform": "telegram", "message_text": "test msg"}).encode()
    sig = hmac_mod.new(b"real-webhook-secret-32-bytes-ok!!", body, hashlib.sha256).hexdigest()
    client = TestClient(app)
    r = client.post(
        "/api/syndicate-triage/webhook/inbound",
        content=body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": "sha256=" + sig},
    )
    assert r.status_code == 200

    # Old public constant must no longer authenticate.
    forged = hmac_mod.new(
        b"kshemos_syndicate_webhook_secret_2026", body, hashlib.sha256
    ).hexdigest()
    r2 = client.post(
        "/api/syndicate-triage/webhook/inbound",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": "sha256=" + forged,
            "X-Delivery-ID": "forged-2",
        },
    )
    assert r2.status_code == 401
