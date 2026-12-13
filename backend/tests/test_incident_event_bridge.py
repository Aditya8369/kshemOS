"""Integration tests for transactional incident outbox, SLA coupling, CRDT convergence, and WebSocket replay."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import incident_event_bridge, incidents, officer_copilot
from app.services.jwt_auth_ratelimit import jwt_auth_service
from app.services.sla_escalation import sla_engine
from app.services.store import save_report
from app.services.ws_pubsub_broker import default_event_broker

client = TestClient(app)


def _auth_headers(role: str, subject: str, jurisdictions: list[str] | None = None) -> dict[str, str]:
    """Create a real signed test JWT instead of relying on spoofable role headers."""
    token = jwt_auth_service.issue_token(
        subject=subject,
        role=role,
        jurisdictions=jurisdictions or [],
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def clean_runtime_stores(monkeypatch, tmp_path):
    incidents.reset()
    officer_copilot.reset()
    default_event_broker.bus.reset()
    yield
    incidents.reset()
    officer_copilot.reset()
    default_event_broker.bus.reset()


def test_incident_lifecycle_couples_sla_and_ws_outbox():
    sub = default_event_broker.subscribe("region:Central Zone", "officer-live-1")

    inc = incidents.create_incident(
        category="digital_arrest",
        description="Caller posing as CBI officer demanded urgent transfer.",
        region="Central Zone",
        linked_account="ACC-1002",
        now=1_700_000_000_000,
    )
    inc_id = inc["id"]

    sla_info = sla_engine.get_incident(inc_id)
    assert sla_info is not None
    assert sla_info["severity"] == "P0" if inc["severity"] == "critical" else sla_info["severity"] in {"P0", "P1", "P2"}

    # Update status to resolved -> pauses/acks SLA and emits incident.updated
    incidents.update_incident(inc_id, {"status": "resolved", "assigned_to": "OFF-101"}, now=1_700_000_060_000)
    sla_after = sla_engine.get_incident(inc_id)
    assert sla_after["paused"] is True
    assert sla_after["acknowledged"] is True

    events = sub.drain()
    event_types = [ev["payload"]["event_type"] for ev in events]
    assert "incident.created" in event_types
    assert "incident.updated" in event_types
    assert [ev["seq"] for ev in events] == sorted(ev["seq"] for ev in events)


def test_triage_override_updates_canonical_incident_sla_and_broadcasts():
    inc = incidents.create_incident(
        category="smishing",
        description="Routine verification SMS check.",
        region="West Zone",
    )
    inc_id = inc["id"]
    sub = default_event_broker.subscribe("West Zone", "sup-1")

    res = client.patch(
        f"/api/triage/{inc_id}/override",
        json={"new_severity": "critical", "officer_id": "SUP-WEST-9", "reason": "Confirmed active coercion"},
        headers=_auth_headers("supervisor", "SUP-WEST-9", ["West Zone"]),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["current_severity"] == "critical"
    assert sla_engine.get_incident(inc_id)["severity"] == "P0"

    canonical = incidents.get_incident(inc_id)
    assert canonical is not None
    assert canonical["severity"] == "critical"
    assert any("TRIAGE OVERRIDE" in note for note in canonical["notes"])

    stream_events = sub.drain()
    assert any(ev["payload"]["event_type"] == "triage.overridden" for ev in stream_events)


def test_crdt_sync_reconciles_to_canonical_incident_and_records_conflicts():
    inc = incidents.create_incident(
        category="digital_arrest",
        description="Offline triage convergence check",
        region="East Zone",
    )
    inc_id = inc["id"]
    headers = _auth_headers("officer", "OFF-EAST-1", ["East Zone"])

    res = client.post(
        "/api/incidents/crdt-sync",
        headers=headers,
        json={
            "operations": [
                {
                    "operation_id": "op-east-1",
                    "incident_id": inc_id,
                    "actor_id": "OFF-A",
                    "lamport_clock": 1,
                    "fields": {"status": "triaged", "disputed_amount_inr": 45000},
                },
                {
                    "operation_id": "op-east-2",
                    "incident_id": inc_id,
                    "actor_id": "OFF-B",
                    "lamport_clock": 2,
                    "fields": {"status": "escalated", "disputed_amount_inr": 90000, "suspect_vpa": "scam@ybl"},
                },
            ]
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["converged_to_incidents"][inc_id] is True

    canonical = incidents.get_incident(inc_id)
    assert canonical["status"] == "escalated"
    assert canonical["disputed_amount_inr"] == 90000
    assert canonical["suspect_vpa"] == "scam@ybl"
    assert len(canonical["open_conflicts"]) == 2

    # Replay same batch idempotently -> 0 newly applied operations
    replay = client.post(
        "/api/incidents/crdt-sync",
        headers=headers,
        json={
            "operations": [
                {
                    "operation_id": "op-east-1",
                    "incident_id": inc_id,
                    "actor_id": "OFF-A",
                    "lamport_clock": 1,
                    "fields": {"status": "triaged", "disputed_amount_inr": 45000},
                },
            ]
        },
    )
    assert replay.status_code == 200
    assert replay.json()["applied"] == 0
    assert replay.json()["deduplicated"] == 1


def test_sqlite_persistence_parity_for_outbox_and_officer_copilot(monkeypatch, tmp_path):
    db_path = tmp_path / "kshemos_bridge.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "postgres")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")

    from app.services.persistence import init_db
    init_db()
    incidents.reset()

    rpt_id = save_report({
        "reporter_name": "Meera Nair",
        "category": "digital_arrest",
        "description": "CBI video arrest threat demanding transfer to ACC-1002",
        "region": "South Zone",
    })
    inc = incidents.create_incident(
        category="digital_arrest",
        description="CBI video arrest threat demanding transfer to ACC-1002",
        region="South Zone",
        report_id=rpt_id,
        linked_account="ACC-1002",
    )

    # Simulate _incidents dict empty while DB holds the incident
    incidents._incidents.clear()

    analysis = officer_copilot.generate_grounded_copilot_analysis(inc["id"])
    assert analysis["has_sufficient_evidence"] is True
    assert analysis["priority"] in {"critical", "high"}

    outbox = incident_event_bridge.list_outbox_events(inc["id"])
    assert len(outbox) >= 1
    assert outbox[0]["event_type"] == "incident.created"


def test_sla_sweep_deduplicates_same_level_escalations():
    inc = incidents.create_incident(
        category="digital_arrest",
        description="Fake warrant coercion demanding immediate RTGS.",
        region="North Zone",
    )
    inc_id = inc["id"]
    sla_engine.register_incident(incident_id=inc_id, severity="P0", assigned_officer="OFF-N1")
    created_at = sla_engine._incidents[inc_id].created_at

    first = incident_event_bridge.evaluate_sla_and_broadcast(now=created_at + timedelta(minutes=12))
    assert len(first["newly_broadcast"]) == 1
    assert first["newly_broadcast"][0]["escalation_level"] == 1

    # Duplicate tick at same escalation level emits 0 new broadcasts
    dup = incident_event_bridge.evaluate_sla_and_broadcast(now=created_at + timedelta(minutes=13))
    assert len(dup["newly_broadcast"]) == 0

    # Advancing into level 2 (+15m past due) emits level 2 escalation
    second = incident_event_bridge.evaluate_sla_and_broadcast(now=created_at + timedelta(minutes=30))
    assert len(second["newly_broadcast"]) == 1
    assert second["newly_broadcast"][0]["escalation_level"] == 2
