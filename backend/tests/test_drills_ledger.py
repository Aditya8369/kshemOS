"""Tests for durable command drill ledger, idempotent scoring replay & after-action receipts."""

from app.services.drills_ledger import DrillsLedger


def test_drill_idempotent_actions_replay_and_receipt_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'drills.db'}"
    d1 = DrillsLedger(database_url=db_url)
    sess = d1.start_session(scenario_id="digital_arrest_01", participant_id="off-7")
    sid = sess["session_id"]

    r1 = d1.record_action(session_id=sid, idempotency_key="act-1", action_code="FREEZE_MULE", points=40)
    r2 = d1.record_action(session_id=sid, idempotency_key="act-1", action_code="FREEZE_MULE", points=40)
    assert r1["duplicate"] is False
    assert r2["duplicate"] is True

    d1.record_action(session_id=sid, idempotency_key="act-2", action_code="PRESERVE_CDR", points=60)
    receipt = d1.finalize_session(sid)
    assert receipt["total_score"] == 100
    assert receipt["action_count"] == 2

    # Restart simulation: deterministic replay matches stored receipt SHA-256.
    d2 = DrillsLedger(database_url=db_url)
    verified = d2.verify_receipt(sid)
    assert verified["verified"] is True
    assert d2.replay_score(sid)["receipt_sha256"] == receipt["receipt_sha256"]
