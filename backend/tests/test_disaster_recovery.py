import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.disaster_recovery import DisasterRecoveryService


def test_cross_store_backup_consistency_and_isolated_restore():
    svc = DisasterRecoveryService()
    b_rel = svc.create_backup_manifest(
        store_id="relational",
        schema_version="2026.1",
        dependencies=[],
        record_count=100,
        payload_digest_input={"rows": 100},
        actor_id="op-1",
        actor_role="operator",
    )
    b_ev = svc.create_backup_manifest(
        store_id="evidence",
        schema_version="2026.1",
        dependencies=["relational"],
        record_count=25,
        payload_digest_input={"objects": 25},
        actor_id="op-1",
        actor_role="operator",
    )
    bad = svc.execute_isolated_restore(
        backup_ids=[b_ev["backup_id"]],
        operator_id="op-1",
        operator_role="operator",
        approved_by="cmd-1",
    )
    assert bad["status"] == "failed"

    good = svc.execute_isolated_restore(
        backup_ids=[b_rel["backup_id"], b_ev["backup_id"]],
        operator_id="op-1",
        operator_role="operator",
        approved_by="cmd-1",
    )
    assert good["status"] == "verified"

 feat/1308-backup-integrity

def test_backup_integrity_verification():
    svc = DisasterRecoveryService()

def test_corrupted_backup_is_rejected_before_restore():
    svc = DisasterRecoveryService()


    backup = svc.create_backup_manifest(
        store_id="relational",
        schema_version="2026.1",
        dependencies=[],
 feat/1308-backup-integrity
        record_count=10,
        payload_digest_input={"rows": 10},

        record_count=100,
        payload_digest_input={"rows": 100},

        actor_id="op-1",
        actor_role="operator",
    )

    backup_id = backup["backup_id"]

 feat/1308-backup-integrity
    valid = svc.verify_backup_integrity(
        backup_id=backup_id,
        payload_digest_input={"rows": 10},
    )
    assert valid["status"] == "valid"
    assert valid["expected_checksum"] == valid["actual_checksum"]

    corrupted = svc.verify_backup_integrity(
        backup_id=backup_id,
        payload_digest_input={"rows": 99},
    )
    assert corrupted["status"] == "corrupted"

    missing = svc.verify_backup_integrity(backup_id="BKP-MISSING")
    assert missing["status"] == "missing"

    report = svc.get_verification_report(backup_id)
    assert report["status"] == "corrupted"

    # Simulate corruption of the stored backup manifest.
    svc._manifests[backup_id].checksum = "corrupted-checksum"

    import pytest

    with pytest.raises(ValueError, match="Backup integrity validation failed"):
        svc.execute_isolated_restore(
            backup_ids=[backup_id],
            operator_id="op-1",
            operator_role="operator",
            approved_by="cmd-1",
        )

