"""Tests for durable adaptive SLA escalation, idempotent breach dedup, and shift-handoff ledger."""

from datetime import datetime, timedelta, timezone

from app.services.sla_escalation import SLAEscalationEngine


def test_sla_breach_escalation_and_shift_handoff(tmp_path):
    engine = SLAEscalationEngine(database_url=f"sqlite:///{tmp_path / 'sla1.db'}")
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    engine.register_incident(incident_id="INC-P0", severity="P0", assigned_officer="off-1", created_at=t0)
    engine.register_incident(incident_id="INC-P2", severity="P2", assigned_officer="off-1", created_at=t0)

    res = engine.evaluate_escalations(now=t0 + timedelta(minutes=30))
    assert res["escalated_count"] == 1
    assert res["escalations"][0]["incident_id"] == "INC-P0"
    assert res["escalations"][0]["target_role"] == "commander"

    # Second sweep at same tier must be deduplicated cleanly.
    res_dup = engine.evaluate_escalations(now=t0 + timedelta(minutes=35))
    assert res_dup["escalated_count"] == 0

    handoff = engine.generate_shift_handoff("off-1", now=t0 + timedelta(minutes=30))
    assert handoff["open_count"] == 2
    assert handoff["breached_count"] == 1
    assert handoff["cases"][0]["incident_id"] == "INC-P0"


def test_sla_restart_durability_and_handoff_ack(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'sla_persist.db'}"
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    e1 = SLAEscalationEngine(database_url=db_url)
    e1.register_incident(incident_id="INC-R", severity="P0", assigned_officer="off-a", created_at=t0)
    e1.evaluate_escalations(now=t0 + timedelta(minutes=12))
    ho = e1.generate_shift_handoff("off-a", now=t0 + timedelta(minutes=12))
    assert ho["status"] == "PENDING"

    # Simulate process restart.
    e2 = SLAEscalationEngine(database_url=db_url)
    assert len(e2.list_escalation_events("INC-R")) == 1
    ack = e2.acknowledge_handoff(handoff_id=ho["handoff_id"], incoming_officer="off-b")
    assert ack["status"] == "ACKNOWLEDGED"
    assert ack["incoming_officer"] == "off-b"
from app.services.sla_escalation_models import SLATrackerRow


def test_repeated_acknowledgment_does_not_increment_version(tmp_path):
    engine = SLAEscalationEngine(
        database_url=f"sqlite:///{tmp_path / 'ack_idempotency.db'}"
    )
    engine.register_incident(
        incident_id="INC-ACK",
        severity="P1",
        assigned_officer="off-1",
    )

    first = engine.acknowledge("INC-ACK")

    with engine._open_session() as session:
        first_version = session.get(SLATrackerRow, "INC-ACK").version

    second = engine.acknowledge("INC-ACK")

    with engine._open_session() as session:
        second_version = session.get(SLATrackerRow, "INC-ACK").version

    assert first["acknowledged"] is True
    assert second["acknowledged"] is True
    assert first_version == second_version
