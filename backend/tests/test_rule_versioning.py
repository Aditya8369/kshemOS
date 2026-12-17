"""Tests for deterministic rule-bundle versioning, shadow eval, gated promotion, and rollback."""

import pytest

from app.services.rule_versioning import RuleVersionRegistry


def test_shadow_eval_gated_promotion_and_rollback():
    reg = RuleVersionRegistry()
    assert reg.active_version() == "v1"

    # Bad bundle with 0 weights fails promotion gate
    reg.register_bundle("v2-bad", weights={"bill": 100}, threshold=50)
    with pytest.raises(ValueError, match="Promotion gate failed"):
        reg.promote("v2-bad", min_f1=0.8)
    assert reg.active_version() == "v1"

    # Good bundle passes gate and promotes
    reg.register_bundle(
        "v2-good",
        weights={"digital arrest": 70, "customs": 60, "kyc": 60},
        threshold=50,
    )
    promo = reg.promote("v2-good", min_f1=0.9, max_fpr=0.1)
    assert promo["promoted"] is True
    assert reg.active_version() == "v2-good"

    # Rollback restores v1 atomically
    rb = reg.rollback()
    assert rb["active_version"] == "v1"
    assert reg.active_version() == "v1"
