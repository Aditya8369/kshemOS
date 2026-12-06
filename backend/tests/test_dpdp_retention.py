"""Tests for DPDP retention TTL enforcer, legal-hold protection, and crypto-shredding."""

from datetime import datetime, timedelta, timezone

import pytest

from app.services.dpdp_retention import DPDPRetentionEnforcer


def test_dry_run_and_crypto_shredding_erases_expired_records():
    enforcer = DPDPRetentionEnforcer()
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


def test_legal_hold_blocks_erasure_regardless_of_age():
    enforcer = DPDPRetentionEnforcer()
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
