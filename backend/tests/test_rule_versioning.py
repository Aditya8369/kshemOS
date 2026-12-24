"""Tests for durable rule-bundle versioning, integrity check, shadow diff ledger, and CAS rollback."""

import pytest

from app.services.rule_versioning import RuleVersionConflictError, RuleVersionRegistry


def test_shadow_eval_gated_promotion_and_rollback(tmp_path):
    reg = RuleVersionRegistry(database_url=f"sqlite:///{tmp_path / 'rules1.db'}")
    assert reg.active_version() == "v1"

    reg.register_bundle("v2-bad", weights={"bill": 100}, threshold=50)
    with pytest.raises(ValueError, match="Promotion gate failed"):
        reg.promote("v2-bad", min_f1=0.8)
    assert reg.active_version() == "v1"

    # Zero-PII shadow diffs recorded for divergent verdict.
    diffs = reg.list_shadow_diffs("v2-bad")
    assert len(diffs) >= 1
    assert "bill" not in str(diffs)

    reg.register_bundle(
        "v2-good",
        weights={"digital arrest": 70, "customs": 60, "kyc": 60},
        threshold=50,
    )
    promo = reg.promote("v2-good", min_f1=0.9, max_fpr=0.1)
    assert promo["promoted"] is True
    assert reg.active_version() == "v2-good"

    rb = reg.rollback()
    assert rb["active_version"] == "v1"
    assert reg.active_version() == "v1"


def test_durability_integrity_and_cas_conflict(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'rules_persist.db'}"
    r1 = RuleVersionRegistry(database_url=db_url)
    r1.register_bundle("v2", weights={"digital arrest": 80, "customs": 70, "kyc": 70}, threshold=50)
    promo = r1.promote("v2", min_f1=0.9, max_fpr=0.1, expected_pointer_version=1)
    assert promo["pointer_version"] == 2

    # Simulate restart.
    r2 = RuleVersionRegistry(database_url=db_url)
    assert r2.active_version() == "v2"
    assert r2.verify_bundle_integrity("v2")["verified"] is True

    with pytest.raises(ValueError, match="immutable"):
        r2.register_bundle("v2", weights={"x": 1}, threshold=1)

    with pytest.raises(RuleVersionConflictError):
        r2.rollback(expected_pointer_version=1)
