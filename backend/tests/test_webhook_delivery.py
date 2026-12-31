"""Focused unit tests for webhook_delivery SSRF validation, lifecycle controls, and signing."""

import pytest

from app.services import webhook_delivery


def test_register_webhook_blocks_ssrf_and_credentials():
    for bad in (
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://169.254.169.254/latest/meta-data",
        "https://user:pass@example.com/hook",
    ):
        with pytest.raises(ValueError):
            webhook_delivery.register_webhook("test", bad, ["incident.created"], "s" * 32)


def test_webhook_lifecycle_and_secret_rotation():
    wh = webhook_delivery.register_webhook(
        "SOC Hook", "https://hooks.example.org/kshemos", ["incident.created"], "a" * 32
    )
    assert "secret" not in wh
    assert "secret_hash" not in wh
    assert len(wh["secret_fingerprint"]) == 12

    rotated = webhook_delivery.rotate_webhook_secret(wh["webhook_id"], "b" * 32)
    assert rotated["secret_fingerprint"] != wh["secret_fingerprint"]

    disabled = webhook_delivery.disable_webhook(wh["webhook_id"])
    assert disabled["active"] is False

    enabled = webhook_delivery.enable_webhook(wh["webhook_id"])
    assert enabled["active"] is True

    assert webhook_delivery.delete_webhook(wh["webhook_id"]) is True


def test_sign_webhook_payload_is_deterministic():
    sig1 = webhook_delivery.sign_webhook_payload("s" * 32, 1700000000, b'{"ok":true}')
    sig2 = webhook_delivery.sign_webhook_payload("s" * 32, 1700000000, b'{"ok":true}')
    assert sig1 == sig2
    assert sig1.startswith("sha256=")
