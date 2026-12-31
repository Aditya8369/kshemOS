"""Tests for durable DPDP retention TTL enforcer, legal-hold barrier, lease recovery, and tombstones."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.services.dpdp_retention import DPDPRetentionEnforcer


def test_dry_run_and_crypto_shredding_erases_expired_records(tmp_path):
    enforcer = DPDPRetentionEnforcer(database_url=f"sqlite:///{tmp_path / 'dpdp1.db'}")
    old_time = datetime.now(timezone.utc) - timedelta(days=45)
    enforcer.register_record(
        record_id="REC-EXP",
        category="closed_triage",
        pii_payload="Aadhaar:1234-5678-9012",
        legal_hold=False,
        created_at=old_time,
    )
    assert enforcer.reveal_pii("REC-EXP") == "Aadhaar:1234-5678-9012"

    dry = enforcer.sweep(dry_run=True)
    assert dry["candidate_count"] == 1
    assert dry["erased_count"] == 0
    assert enforcer.reveal_pii("REC-EXP") == "Aadhaar:1234-5678-9012"

    executed = enforcer.sweep(dry_run=False)
    assert executed["erased_count"] == 1
    assert len(executed["erasure_receipts"]) == 1
    with pytest.raises(PermissionError, match="cryptographically erased"):
        enforcer.reveal_pii("REC-EXP")

    verified = enforcer.verify_erasure("REC-EXP")
    assert verified["verified"] is True
    assert verified["key_material_present"] is False
    assert "Aadhaar" not in str(verified["tombstone"])


def test_legal_hold_blocks_erasure_regardless_of_age(tmp_path):
    enforcer = DPDPRetentionEnforcer(database_url=f"sqlite:///{tmp_path / 'dpdp2.db'}")
    very_old = datetime.now(timezone.utc) - timedelta(days=500)
    enforcer.register_record(
        record_id="REC-HOLD",
        category="ephemeral_otp",
        pii_payload="Phone:+919876543210",
        legal_hold=True,
        created_at=very_old,
    )

    res = enforcer.sweep(dry_run=False)
    assert res["erased_count"] == 0
    assert "REC-HOLD" in res["skipped_legal_hold"]
    assert enforcer.reveal_pii("REC-HOLD") == "Phone:+919876543210"


def test_durability_across_restart_and_idempotent_sweep(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'dpdp_restart.db'}"
    old_time = datetime.now(timezone.utc) - timedelta(days=40)

    first = DPDPRetentionEnforcer(database_url=db_url)
    first.register_record(
        record_id="REC-PERSIST",
        category="closed_triage",
        pii_payload="PAN:ABCDE1234F",
        created_at=old_time,
    )
    first.sweep(dry_run=False, actor_id="dpo-bot")

    # Simulate process restart by instantiating a brand-new enforcer against the same DB.
    second = DPDPRetentionEnforcer(database_url=db_url)
    verify = second.verify_erasure("REC-PERSIST")
    assert verify["verified"] is True
    assert verify["tombstone"]["actor_id"] == "dpo-bot"

    res_again = second.sweep(dry_run=False)
    assert res_again["erased_count"] == 0
    assert len(second.list_tombstones()) == 1


def test_named_legal_holds_and_lease_recovery(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'dpdp_lease.db'}"
    enforcer = DPDPRetentionEnforcer(database_url=db_url)
    old_time = datetime.now(timezone.utc) - timedelta(days=60)
    enforcer.register_record(
        record_id="REC-MULTI",
        category="closed_triage",
        pii_payload="SecretVictimName",
        created_at=old_time,
    )
    enforcer.place_legal_hold(record_id="REC-MULTI", hold_id="H-1", reason="FIR-101")
    enforcer.place_legal_hold(record_id="REC-MULTI", hold_id="H-2", reason="CourtOrder")
    assert enforcer.sweep(dry_run=False)["erased_count"] == 0

    # Releasing only one hold must keep legal_hold active.
    rel1 = enforcer.release_legal_hold(record_id="REC-MULTI", hold_id="H-1")
    assert rel1["legal_hold"] is True
    assert enforcer.sweep(dry_run=False)["erased_count"] == 0

    # Releasing the final hold allows lease claiming and erasure recovery after expiry.
    rel2 = enforcer.release_legal_hold(record_id="REC-MULTI", hold_id="H-2")
    assert rel2["legal_hold"] is False

    t0 = datetime.now(timezone.utc)
    assert enforcer.claim_erasure_job(record_id="REC-MULTI", lease_owner="worker-a", lease_seconds=5, now=t0) is True
    assert enforcer.claim_erasure_job(record_id="REC-MULTI", lease_owner="worker-b", lease_seconds=5, now=t0) is False
    # After lease expires, worker-b can safely recover and complete erasure.
    t_after = t0 + timedelta(seconds=10)
    assert enforcer.claim_erasure_job(record_id="REC-MULTI", lease_owner="worker-b", lease_seconds=5, now=t_after) is True
    swept = enforcer.sweep(dry_run=False, now=t_after + timedelta(seconds=10))
    assert swept["erased_count"] == 1


def test_concurrent_hold_vs_sweep_safety(tmp_path):
    enforcer = DPDPRetentionEnforcer(database_url=f"sqlite:///{tmp_path / 'dpdp_race.db'}")
    old_time = datetime.now(timezone.utc) - timedelta(days=90)
    enforcer.register_record(
        record_id="REC-RACE",
        category="closed_triage",
        pii_payload="RacePII",
        created_at=old_time,
    )

    def try_hold():
        try:
            enforcer.place_legal_hold(record_id="REC-RACE", hold_id="H-RACE", reason="urgent")
            return "held"
        except PermissionError:
            return "already_erased"

    def try_sweep():
        return enforcer.sweep(dry_run=False)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(try_hold)
        f2 = pool.submit(try_sweep)
        hold_outcome = f1.result()
        _ = f2.result()

    status = enforcer.verify_erasure("REC-RACE")
    if hold_outcome == "held":
        # If hold won, record must NEVER have been erased.
        assert status["erased"] is False
    else:
        assert status["verified"] is True

def test_configurable_retention_policy_and_dry_run(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'custom_policy.db'}",
        retention_ttl_days={
            "closed_triage": 5,
            "active_fir": 180,
        },
    )

    old_time = datetime.now(timezone.utc) - timedelta(days=10)

    enforcer.register_record(
        record_id="REC-CUSTOM",
        category="closed_triage",
        pii_payload="SensitiveData",
        created_at=old_time,
    )

    assert enforcer.get_retention_policy()["closed_triage"] == 5

    preview = enforcer.sweep(dry_run=True)

    assert preview["candidate_count"] == 1
    assert preview["erased_count"] == 0
    assert enforcer.reveal_pii("REC-CUSTOM") == "SensitiveData"


def test_tenant_retention_policies_are_isolated(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'tenant_policy.db'}"
    )

    enforcer.set_retention_policy("tenant-a", {"closed_triage": 5})
    enforcer.set_retention_policy("tenant-b", {"closed_triage": 90})

    assert enforcer.get_retention_policy("tenant-a")["closed_triage"] == 5
    assert enforcer.get_retention_policy("tenant-b")["closed_triage"] == 90
    assert enforcer.get_retention_policy()["closed_triage"] == 30


def test_tenant_retention_policy_rejects_invalid_ttl(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'tenant_invalid.db'}"
    )

    with pytest.raises(ValueError):
        enforcer.set_retention_policy("tenant-a", {"closed_triage": 0})

    with pytest.raises(ValueError):
        enforcer.set_retention_policy("tenant-a", {"closed_triage": -10})

from datetime import datetime, timedelta, timezone

from app.services.dpdp_retention import DPDPRetentionEnforcer


def test_compliance_report_classifies_upcoming_expired_and_held_records(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'compliance_report.db'}"
    )
    now = datetime.now(timezone.utc)

    enforcer.register_record(
        record_id="REPORT-UPCOMING",
        category="closed_triage",
        pii_payload="upcoming-pii",
        created_at=now - timedelta(days=25),
    )
    enforcer.register_record(
        record_id="REPORT-EXPIRED",
        category="closed_triage",
        pii_payload="expired-pii",
        created_at=now - timedelta(days=40),
    )
    enforcer.register_record(
        record_id="REPORT-HELD",
        category="closed_triage",
        pii_payload="held-pii",
        legal_hold=True,
        created_at=now - timedelta(days=40),
    )

    report = enforcer.get_compliance_report(warning_days=7, now=now)

    assert [r["record_id"] for r in report["upcoming_expirations"]] == [
        "REPORT-UPCOMING"
    ]
    assert [r["record_id"] for r in report["expired_records"]] == [
        "REPORT-EXPIRED"
    ]
    assert [r["record_id"] for r in report["legal_hold_exclusions"]] == [
        "REPORT-HELD"
    ]
    assert report["counts"]["upcoming_expirations"] == 1
    assert report["counts"]["expired_records"] == 1
    assert report["counts"]["legal_hold_exclusions"] == 1

    # Reporting must not itself erase expired records.
    assert enforcer.reveal_pii("REPORT-EXPIRED") == "expired-pii"


def test_compliance_report_includes_exact_expiration_boundary(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'compliance_boundary.db'}"
    )
    now = datetime.now(timezone.utc)
    expiration = now + timedelta(days=7)

    enforcer.register_record(
        record_id="REPORT-BOUNDARY",
        category="closed_triage",
        pii_payload="boundary-pii",
        created_at=expiration - timedelta(days=30),
    )

    report = enforcer.get_compliance_report(warning_days=7, now=now)

    assert report["upcoming_expirations"][0]["record_id"] == "REPORT-BOUNDARY"


def test_compliance_report_rejects_negative_warning_window(tmp_path):
    enforcer = DPDPRetentionEnforcer(
        database_url=f"sqlite:///{tmp_path / 'compliance_invalid.db'}"
    )

    import pytest
    with pytest.raises(ValueError):
        enforcer.get_compliance_report(warning_days=-1)
