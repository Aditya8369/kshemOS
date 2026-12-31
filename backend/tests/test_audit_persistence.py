"""Concurrency, persistence, redaction, and tamper-detection tests for PersistentAuditLedger."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

from app.services.audit_ledger_db import PersistentAuditLedger


def test_persistence_across_restarts_and_checkpoints(tmp_path):
    db_file = tmp_path / "audit.db"
    ledger1 = PersistentAuditLedger(db_path=db_file, checkpoint_interval=2)
    e1 = ledger1.append_event(
        actor_id="off-1",
        actor_role="officer",
        action="reveal",
        resource_type="dpdp",
        metadata={"aadhaar": "1234-5678-9012", "case_id": "CASE-1"},
    )
    assert e1["metadata"]["aadhaar"] == "[REDACTED]"

    # Simulate process restart with new instance pointing at same DB
    ledger2 = PersistentAuditLedger(db_path=db_file, checkpoint_interval=2)
    e2 = ledger2.append_event(
        actor_id="off-2",
        actor_role="supervisor",
        action="approve",
        resource_type="dpdp",
        metadata={"case_id": "CASE-1"},
    )
    assert e2["sequence_id"] == 2
    assert e2["prev_hash"] == e1["event_hash"]

    verify = ledger2.verify_chain()
    assert verify["valid"] is True
    assert verify["checked_count"] == 2
    assert len(ledger2.list_checkpoints()) == 1


def test_concurrent_writers_linearize_without_forking(tmp_path):
    db_file = tmp_path / "concurrent_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file, checkpoint_interval=10)

    def worker(i: int):
        return ledger.append_event(
            actor_id=f"worker-{i}",
            actor_role="officer",
            action="sync",
            resource_type="incidents",
            metadata={"idx": i},
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(24)))

    assert len({r["sequence_id"] for r in results}) == 24
    verify = ledger.verify_chain()
    assert verify["valid"] is True
    assert verify["checked_count"] == 24


def test_tamper_detection_identifies_exact_sequence(tmp_path):
    db_file = tmp_path / "tamper_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file)
    for i in range(3):
        ledger.append_event(
            actor_id=f"u-{i}",
            actor_role="officer",
            action="create",
            resource_type="incidents",
        )

    conn = sqlite3.connect(db_file)
    conn.execute("UPDATE audit_events SET actor_id = 'evil' WHERE sequence_id = 2;")
    conn.commit()
    conn.close()

    verify = ledger.verify_chain()
    assert verify["valid"] is False
    assert verify["failed_at"] == 2
    assert verify["reason"] == "hash_mismatch"


def test_integrity_report_detects_missing_trailing_events(tmp_path):
    db_file = tmp_path / "missing_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file, checkpoint_interval=2)

    for i in range(4):
        ledger.append_event(
            actor_id=f"user-{i}",
            actor_role="officer",
            action="create",
            resource_type="incident",
        )

    conn = sqlite3.connect(db_file)
    conn.execute("DELETE FROM audit_events WHERE sequence_id = 4")
    conn.commit()
    conn.close()

    report = ledger.verify_integrity_report()
    assert report["valid"] is False
    assert any(
        issue["type"] == "missing_trailing_records"
        for issue in report["issues"]
    )
    assert report["historical_records_modified"] is False


def test_integrity_report_detects_checkpoint_signature_tampering(tmp_path):
    db_file = tmp_path / "checkpoint_tamper.db"
    ledger = PersistentAuditLedger(
        db_path=db_file,
        checkpoint_interval=1,
        hmac_secret="test-secret",
    )

    ledger.append_event(
        actor_id="user-1",
        actor_role="officer",
        action="create",
        resource_type="incident",
    )

    conn = sqlite3.connect(db_file)
    conn.execute(
        conn.execute("DROP TRIGGER IF EXISTS prevent_audit_checkpoint_update")
        "UPDATE audit_checkpoints SET hmac_signature = ?",
        ("invalid-signature",),
    )
    conn.commit()
    conn.close()

    report = ledger.verify_integrity_report()
    assert report["valid"] is False
    assert any(
        issue["type"] == "checkpoint_signature_mismatch"
        for issue in report["issues"]
    )


def test_integrity_report_is_read_only(tmp_path):
    db_file = tmp_path / "readonly_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file)

    ledger.append_event(
        actor_id="user-1",
        actor_role="officer",
        action="create",
        resource_type="incident",
    )

    before = ledger.verify_chain()
    ledger.verify_integrity_report()
    after = ledger.verify_chain()

    assert before == after


def test_integrity_report_detects_reordered_events(tmp_path):
    db_file = tmp_path / "reordered_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file)

    for i in range(3):
        ledger.append_event(
            actor_id=f"user-{i}",
            actor_role="officer",
            action="create",
            resource_type="incident",
        )

    conn = sqlite3.connect(db_file)
    conn.execute(
        "UPDATE audit_events SET sequence_id = -1 WHERE sequence_id = 2"
    )
    conn.execute(
        "UPDATE audit_events SET sequence_id = 2 WHERE sequence_id = 3"
    )
    conn.execute(
        "UPDATE audit_events SET sequence_id = 3 WHERE sequence_id = -1"
    )
    conn.commit()
    conn.close()

    report = ledger.verify_integrity_report()
    assert report["valid"] is False
    assert report["issues"]
