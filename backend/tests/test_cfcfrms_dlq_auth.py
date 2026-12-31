"""Regression #1043 (narrowed): DLQ list/replay must be supervisor-gated with actor attribution."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture(autouse=True)
def _clean_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def _seed_dead_letter():
    from app.routers import cfcfrms_outbox as router_mod

    def failing_sender(payload):
        raise ConnectionError("gateway down")

    rec = router_mod._outbox.submit_or_deduplicate(
        incident_id="INC-1043",
        utr_number="UTR10430001",
        beneficiary_ifsc="SBIN0000001",
        payload={"amount": 1000},
        sender=failing_sender,
    )
    return rec["outbox_id"]


def test_citizen_cannot_list_dlq():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="citizen", subject="CIT-1", officer_id="CIT-1"
    )
    client = TestClient(app)
    assert client.get("/api/cfcfrms/dlq").status_code == 403


def test_officer_cannot_list_or_replay_dlq():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    assert client.get("/api/cfcfrms/dlq").status_code == 403
    oid = _seed_dead_letter()
    assert client.post(f"/api/cfcfrms/dlq/{oid}/replay").status_code == 403


def test_supervisor_replay_records_actor():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="supervisor", subject="SUP-VERIFIED", officer_id="SUP-VERIFIED"
    )
    client = TestClient(app)
    oid = _seed_dead_letter()
    listed = client.get("/api/cfcfrms/dlq")
    assert listed.status_code == 200

    def ok_sender(payload):
        return "ACK-REPLAY-1043"

    from app.routers import cfcfrms_outbox as router_mod

    result = router_mod._outbox.replay_dlq_item(oid, sender=ok_sender, actor_id="SUP-VERIFIED")
    assert result["status"] in {"SUBMITTED", "ACKNOWLEDGED", "QUEUED"}
    assert result.get("last_replayed_by") == "SUP-VERIFIED"
