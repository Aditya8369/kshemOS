import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.playbook_branching_engine import (  # noqa: E402
    evaluate_playbook_branches,
    record_step_execution_audit,
)


def test_high_loss_cross_jurisdiction_incident_includes_freeze_and_coordination_steps():
    result = evaluate_playbook_branches(
        {
            "incident_id": "INC-900",
            "severity": "critical",
            "loss_inr": 250000,
            "origin_jurisdiction": "MH",
            "jurisdiction": "DL",
        }
    )
    step_ids = {s["step_id"] for s in result["selected_steps"]}
    assert "bank_nodal_freeze_notice" in step_ids
    assert "ncrp_1930_escalation" in step_ids
    assert "interstate_nodal_coordination" in step_ids
    assert result["skipped_count"] == 0


def test_low_loss_same_jurisdiction_skips_freeze_and_interstate_steps():
    result = evaluate_playbook_branches(
        {
            "incident_id": "INC-901",
            "severity": "low",
            "loss_inr": 1500,
            "origin_jurisdiction": "KA",
            "jurisdiction": "KA",
        }
    )
    selected = {s["step_id"] for s in result["selected_steps"]}
    skipped = {s["step_id"] for s in result["skipped_steps"]}
    assert "intake_triage" in selected
    assert "evidence_preservation" in selected
    assert "bank_nodal_freeze_notice" in skipped
    assert "ncrp_1930_escalation" in skipped
    assert "interstate_nodal_coordination" in skipped


def test_step_audit_records_actor_timestamp_and_rejects_duplicate_steps():
    log: list[dict] = []
    ts = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    entry = record_step_execution_audit(
        log,
        execution_id="EXE-1",
        step_id="bank_nodal_freeze_notice",
        actor_id="officer-7",
        status="completed",
        notes="Notice emailed to bank nodal desk.",
        timestamp=ts,
    )
    assert len(log) == 1
    assert entry["actor_id"] == "officer-7"
    assert entry["timestamp"] == ts.isoformat()
    assert entry["status"] == "completed"

    with pytest.raises(ValueError, match="Duplicate"):
        evaluate_playbook_branches(
            {},
            rules=[
                {"step_id": "dup", "title": "A"},
                {"step_id": "dup", "title": "B"},
            ],
        )
