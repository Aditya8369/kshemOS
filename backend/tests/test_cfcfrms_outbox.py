"""Tests for CFCFRMS durable outbox idempotency, circuit breaker, and DLQ replay."""

from app.services.cfcfrms_outbox import CFCFRMSOutboxService, CircuitBreaker


def test_idempotency_deduplication(tmp_path):
    svc = CFCFRMSOutboxService(db_path=tmp_path / "outbox.db")
    calls = 0

    def sender(payload):
        nonlocal calls
        calls += 1
        return "ACK-1930-001"

    r1 = svc.submit_or_deduplicate("INC-1", "433812345678", "SBIN0001234", {"amt": 5000}, sender=sender)
    r2 = svc.submit_or_deduplicate("INC-1", "433812345678", "SBIN0001234", {"amt": 5000}, sender=sender)
    assert r1["status"] == "SUBMITTED"
    assert r2["deduplicated"] is True
    assert r2["outbox_id"] == r1["outbox_id"]
    assert calls == 1


def test_circuit_breaker_trips_and_recovers():
    cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=5.0)
    assert cb.allow_request(now=0.0) is True
    cb.record_failure(now=1.0)
    assert cb.state == "CLOSED"
    cb.record_failure(now=2.0)
    assert cb.state == "OPEN"
    assert cb.allow_request(now=4.0) is False
    # After cooldown expires, transitions to HALF_OPEN for a single probe
    assert cb.allow_request(now=8.0) is True
    assert cb.state == "HALF_OPEN"
    assert cb.allow_request(now=8.1) is False
    cb.record_success()
    assert cb.state == "CLOSED"


def test_dlq_transition_and_replay(tmp_path):
    cb = CircuitBreaker(failure_threshold=10, cooldown_seconds=1.0)
    svc = CFCFRMSOutboxService(db_path=tmp_path / "dlq.db", max_attempts=2, circuit_breaker=cb)

    def failing_sender(_):
        raise RuntimeError("503 upstream unavailable")

    r1 = svc.submit_or_deduplicate("INC-9", "999888777666", "HDFC0000123", {"amt": 1000}, sender=failing_sender)
    assert r1["status"] == "RETRYING"
    r2 = svc.replay_dlq_item(r1["outbox_id"], sender=failing_sender)
    assert r2["status"] == "DEAD_LETTER"
    assert len(svc.list_dlq()) == 1

    r3 = svc.replay_dlq_item(r1["outbox_id"], sender=lambda _: "ACK-RECOVERED")
    assert r3["status"] == "SUBMITTED"
    assert r3["acknowledgement_no"] == "ACK-RECOVERED"
    assert svc.list_dlq() == []
