import pytest

from app.services.custom_detection_rules_ledger import CustomDetectionRulesLedger, RuleConflictError


def test_custom_rules_versioning_cas_and_restart(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'cdr.db'}"
    l1 = CustomDetectionRulesLedger(database_url=db_url)
    v1 = l1.publish_version(rule_id="R-1", pattern="digital arrest", severity="critical", actor_id="cmd-1")
    v2 = l1.publish_version(rule_id="R-1", pattern="cbi warrant", severity="high", actor_id="cmd-1")
    assert v1["version"] == 1
    assert v2["version"] == 2

    act = l1.activate_version(rule_id="R-1", target_version=2, expected_cas_epoch=1)
    assert act["active_version"] == 2
    with pytest.raises(RuleConflictError):
        l1.activate_version(rule_id="R-1", target_version=1, expected_cas_epoch=1)

    l2 = CustomDetectionRulesLedger(database_url=db_url)
    assert l2.get_active("R-1")["active_version"] == 2
    assert l2.verify_integrity("R-1", 2) is True
