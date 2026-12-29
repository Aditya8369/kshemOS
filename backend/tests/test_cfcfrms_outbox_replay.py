"""Tests for CFCFRMS outbox idempotency conflict detection and atomic dead-letter replay."""

from __future__ import annotations

import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import cfcfrms_outbox as outbox_router
from app.services.cfcfrms_outbox import CFCFRMSOutboxService

ADMIN_TOKEN = "cFcFrMs_AdMiN_ToKeN_2026_AbCdEfGh"
RESPONDER_TOKEN = "cFcFrMs_ReSpOnDeR_ToKeN_2026_XyZ12"


@pytest.fixture(autouse=True)
def _outbox_auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps({
            ADMIN_TOKEN: {"subject": "ADMIN-1", "role": "admin", "jurisdictions": []},
            RESPONDER_TOKEN: {"subject": "RESP-1", "role": "responder", "jurisdictions": []},
        }),
    )
    monkeypatch.delenv("KSHEMOS_API_TOKENS", raising=False)


def test_idempotency_payload_mismatch_raises():
    svc = CFCFRMSOutboxService(max_attempts=2)
    r1 = svc.submit_or_deduplicate(
        incident_id="INC-100",
        utr_number="UTR12345678",
        beneficiary_ifsc="HDFC0001234",
        payload={"amount": 5000},
        sender=lambda p: "ACK-1",
    )
    assert r1["status"] == "SUBMITTED"

    # Same payload -> deduplicated
    r2 = svc.submit_or_deduplicate(
        incident_id="INC-100",
        utr_number="UTR12345678",
        beneficiary_ifsc="HDFC0001234",
        payload={"amount": 5000},
    )
    assert r2["deduplicated"] is True
    assert r2["outbox_id"] == r1["outbox_id"]

    # Different payload -> conflict
    with pytest.raises(ValueError, match="payload mismatch"):
        svc.submit_or_deduplicate(
            incident_id="INC-100",
            utr_number="UTR12345678",
            beneficiary_ifsc="HDFC0001234",
            payload={"amount": 9999},
        )


def test_replay_rejects_dispatched_and_succeeds_for_dead_letter():
    svc = CFCFRMSOutboxService(max_attempts=1)

    def _fail(_payload):
        raise ConnectionError("gateway timeout")

    res = svc.submit_or_deduplicate(
        incident_id="INC-200",
        utr_number="UTR87654321",
        beneficiary_ifsc="SBIN0004321",
        payload={"amount": 1000},
        sender=_fail,
    )
    assert res["status"] == "DEAD_LETTER"
    outbox_id = res["outbox_id"]

    replayed = svc.replay_dlq_item(outbox_id, sender=lambda p: "ACK-REPLAY")
    assert replayed["status"] == "SUBMITTED"
    assert replayed["outbox_id"] == outbox_id
    assert replayed["acknowledgement_no"] == "ACK-REPLAY"

    # Replaying an already SUBMITTED item must be rejected
    with pytest.raises(RuntimeError, match="cannot replay"):
        svc.replay_dlq_item(outbox_id, sender=lambda p: "ACK-AGAIN")


def test_outbox_router_idempotency_conflict_and_replay_auth(monkeypatch):
    svc = CFCFRMSOutboxService(max_attempts=1)
    monkeypatch.setattr(outbox_router, "_outbox", svc)

    app = FastAPI()
    app.include_router(outbox_router.router)
    client = TestClient(app)

    admin_headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
    resp_headers = {"Authorization": f"Bearer {RESPONDER_TOKEN}"}

    body = {
        "incident_id": "INC-300",
        "utr_number": "UTR99887766",
        "beneficiary_ifsc": "ICIC0001122",
        "payload": {"amount": 2500},
    }
    r1 = client.post("/api/cfcfrms/outbox/submit", json=body, headers=admin_headers)
    assert r1.status_code == 200
    outbox_id = r1.json()["outbox_id"]

    # Payload mismatch -> 409
    conflict_body = {**body, "payload": {"amount": 3000}}
    r_conflict = client.post("/api/cfcfrms/outbox/submit", json=conflict_body, headers=admin_headers)
    assert r_conflict.status_code == 409

    # Unauthorized / insufficient role for replay
    assert client.post(f"/api/cfcfrms/dlq/{outbox_id}/replay").status_code == 401
    assert client.post(f"/api/cfcfrms/dlq/{outbox_id}/replay", headers=resp_headers).status_code == 403

    # Replay of DISPATCHED item -> 409
    assert client.post(f"/api/cfcfrms/dlq/{outbox_id}/replay", headers=admin_headers).status_code == 409
    # Replay of nonexistent item -> 404
    assert client.post("/api/cfcfrms/dlq/nonexistent-id/replay", headers=admin_headers).status_code == 404
