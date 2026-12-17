import json
import pytest

from app.services.policy_engine import (
    PolicyEngine,
    PolicySubject,
    PolicyValidationError,
)


def create_engine(tmp_path, rules=None):
    path = tmp_path / "policies.json"
    path.write_text(json.dumps({
        "version": "test-1",
        "rules": rules if rules is not None else [{
            "resource": "incidents",
            "action": "close",
            "roles": ["commander"],
            "same_tenant": True,
            "jurisdiction_scope": True,
            "case_scope": True,
        }],
    }), encoding="utf-8")
    return PolicyEngine(path), path


def test_explicit_allow(tmp_path):
    engine, _ = create_engine(tmp_path)
    subject = PolicySubject(
        "u1", "commander", "t1",
        frozenset({"north"}), frozenset({"c1"})
    )
    result = engine.evaluate(subject, "close", "incidents", {
        "tenant_id": "t1",
        "jurisdiction": "north",
        "case_id": "c1",
    })
    assert result.allowed


def test_unknown_action_denied(tmp_path):
    engine, _ = create_engine(tmp_path)
    result = engine.evaluate(
        PolicySubject("u1", "admin"), "delete", "incidents"
    )
    assert not result.allowed
    assert result.reason_code == "no_matching_policy"


def test_wrong_role_denied(tmp_path):
    engine, _ = create_engine(tmp_path)
    assert not engine.evaluate(
        PolicySubject("u1", "officer"), "close", "incidents"
    ).allowed


def test_cross_tenant_denied(tmp_path):
    engine, _ = create_engine(tmp_path)
    subject = PolicySubject(
        "u1", "commander", "tenant-a",
        frozenset({"north"}), frozenset({"c1"})
    )
    result = engine.evaluate(subject, "close", "incidents", {
        "tenant_id": "tenant-b",
        "jurisdiction": "north",
        "case_id": "c1",
    })
    assert result.reason_code == "tenant_mismatch"


def test_missing_attributes_denied(tmp_path):
    engine, _ = create_engine(tmp_path)
    subject = PolicySubject("u1", "commander", "t1")
    assert not engine.evaluate(
        subject, "close", "incidents", {"tenant_id": "t1"}
    ).allowed


def test_second_reviewer_must_be_different(tmp_path):
    rules = [{
        "resource": "rules",
        "action": "publish",
        "roles": ["commander"],
        "second_reviewer": True,
    }]
    engine, _ = create_engine(tmp_path, rules)
    subject = PolicySubject("u1", "commander")

    assert not engine.evaluate(
        subject, "publish", "rules",
        context={"second_reviewer_id": "u1"},
    ).allowed

    assert engine.evaluate(
        subject, "publish", "rules",
        context={"second_reviewer_id": "u2"},
    ).allowed


def test_policy_reload_and_rollback(tmp_path):
    engine, path = create_engine(tmp_path)
    path.write_text(json.dumps({
        "version": "test-2",
        "rules": [],
    }), encoding="utf-8")

    assert engine.reload() == "test-2"
    assert engine.rollback() == "test-1"


def test_invalid_reload_preserves_active_policy(tmp_path):
    engine, path = create_engine(tmp_path)
    path.write_text('{"version":"","rules":[]}', encoding="utf-8")

    with pytest.raises(PolicyValidationError):
        engine.reload()

    assert engine.version == "test-1"
from app.services.policy_engine import (
    PolicyEngine,
    PolicySubject,
)


def test_policy_simulation_does_not_emit_enforcement_audit(tmp_path, monkeypatch):
    from app.services import policy_engine as policy_module

    policy_file = tmp_path / "policies.json"
    policy_file.write_text(
        """
        {
            "version": "test-1",
            "rules": [
                {
                    "resource": "reports",
                    "action": "read",
                    "roles": ["admin"]
                }
            ]
        }
        """,
        encoding="utf-8",
    )

    engine = PolicyEngine(policy_file)
    events = []

    monkeypatch.setattr(
        policy_module.audit,
        "record_event",
        lambda **kwargs: events.append(kwargs),
    )

    subject = PolicySubject(id="admin-1", role="admin")

    decision = engine.simulate(
        subject,
        "read",
        "reports",
    )

    assert decision.allowed is True
    assert events == []

    engine.evaluate(subject, "read", "reports")

    assert len(events) == 1


def test_invalid_policy_reload_preserves_active_policy(tmp_path):
    import json
    from app.services.policy_engine import PolicyEngine, PolicyValidationError

    policy_file = tmp_path / "policies.json"
    original = {
        "version": "1.0.0",
        "rules": [
            {
                "resource": "reports",
                "action": "read",
                "roles": ["admin"],
            }
        ],
    }

    policy_file.write_text(json.dumps(original), encoding="utf-8")
    engine = PolicyEngine(policy_file)

    policy_file.write_text(
        '{"version": "", "rules": []}',
        encoding="utf-8",
    )

    with pytest.raises(PolicyValidationError):
        engine.reload()

    assert engine.version == "1.0.0"

@pytest.mark.parametrize(
    "rule",
    [
        {"resource": "reports", "action": "read", "roles": []},
        {"resource": "reports", "action": "read", "roles": [""]},
        {"resource": "reports", "action": "read", "roles": ["admin", "admin"]},
        {
            "resource": "reports",
            "action": "read",
            "roles": ["admin"],
            "unexpected": True,
        },
        {"resource": "reports", "action": "read", "roles": ["admin"],
         "owner_only": "yes"},
    ],
)
def test_policy_validation_rejects_malformed_rules(rule):
    from app.services.policy_engine import PolicyEngine, PolicyValidationError

    with pytest.raises(PolicyValidationError):
        PolicyEngine.validate({
            "version": "1.0.0",
            "rules": [rule],
        })


def test_policy_validation_rejects_unknown_document_fields():
    from app.services.policy_engine import PolicyEngine, PolicyValidationError

    with pytest.raises(PolicyValidationError):
        PolicyEngine.validate({
            "version": "1.0.0",
            "rules": [
                {"resource": "reports", "action": "read", "roles": ["admin"]}
            ],
            "admin_override": True,
        })
