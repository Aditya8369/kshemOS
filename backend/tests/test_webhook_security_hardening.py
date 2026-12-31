"""Focused unit tests for webhook_security iterative depth guard, redaction, and nonce pruning."""

import pytest

from app.services.webhook_security import (
    WebhookSecurityGateway,
    _measure_json_depth,
    _redact_quarantine_preview,
)


def test_iterative_depth_measurement_handles_deep_nesting():
    nested = "leaf"
    for _ in range(1500):
        nested = {"a": nested}
    assert _measure_json_depth(nested, max_depth=8) > 8


def test_redact_quarantine_preview_strips_control_chars_and_secrets():
    raw = "Authorization: Bearer supersecrettoken123\x00\x07 id=123456789012"
    redacted = _redact_quarantine_preview(raw)
    assert "\x00" not in redacted
    assert "supersecrettoken123" not in redacted
    assert "[REDACTED]" in redacted
    assert "123456789012" not in redacted


def test_constructor_rejects_invalid_bounds():
    with pytest.raises(ValueError):
        WebhookSecurityGateway(secret="x" * 32, replay_window_seconds=0)
    with pytest.raises(ValueError):
        WebhookSecurityGateway(secret="x" * 32, max_bytes=0)
    with pytest.raises(ValueError):
        WebhookSecurityGateway(secret="x" * 32, max_depth=0)


def test_prune_expired_deliveries_returns_count():
    gw = WebhookSecurityGateway(secret="x" * 32, db_path=":memory:")
    conn = gw._connect()
    conn.execute(
        "INSERT INTO webhook_deliveries (provider, delivery_id, payload_sha256, seen_at, expires_at) VALUES (?, ?, ?, ?, ?);",
        ("prov", "old-1", "abc", 10.0, 50.0),
    )
    conn.execute(
        "INSERT INTO webhook_deliveries (provider, delivery_id, payload_sha256, seen_at, expires_at) VALUES (?, ?, ?, ?, ?);",
        ("prov", "new-1", "def", 100.0, 500.0),
    )
    removed = gw.prune_expired_deliveries(now=100.0)
    assert removed == 1
