"""Tests for adaptive SLA escalation and shift-handoff digest generation."""

from datetime import datetime, timedelta, timezone

from app.services.sla_escalation import SLAEscalationEngine


def test_sla_breach_escalation_and_shift_handoff():
    engine = SLAEscalationEngine()
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    engine.register_incident(incident_id="INC-P0", severity="P0", assigned_officer="off-1", created_at=t0)
    engine.register_incident(incident_id="INC-P2", severity="P2", assigned_officer="off-1", created_at=t0)

    # 30 minutes later: P0 (10m SLA) breached by 20m -> level 2 commander escalation; P2 (240m) still within SLA
    res = engine.evaluate_escalations(now=t0 + timedelta(minutes=30))
    assert res["escalated_count"] == 1
    assert res["escalations"][0]["incident_id"] == "INC-P0"
    assert res["escalations"][0]["target_role"] == "commander"

    handoff = engine.generate_shift_handoff("off-1", now=t0 + timedelta(minutes=30))
    assert handoff["open_count"] == 2
    assert handoff["breached_count"] == 1
    assert handoff["cases"][0]["incident_id"] == "INC-P0"
