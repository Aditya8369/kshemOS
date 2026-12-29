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
def test_decision_contains_unique_evaluation_trace(tmp_path):
    engine, _ = create_engine(tmp_path)
    subject = PolicySubject("u1", "commander", "t1")

    first = engine.evaluate(subject, "close", "incidents", {
        "tenant_id": "t1",
    }, audit_event=False)

    second = engine.evaluate(subject, "close", "incidents", {
        "tenant_id": "t1",
    }, audit_event=False)

    assert first.evaluation_id
    assert first.evaluation_id != second.evaluation_id
    assert first.trace["evaluation_id"] == first.evaluation_id
    assert first.trace["policy_version"] == "test-1"
    assert first.trace["decision"] == "deny"
    assert first.reason_code == "jurisdiction_mismatch"


def test_trace_records_missing_policy(tmp_path):
    engine, _ = create_engine(tmp_path)

    result = engine.evaluate(
        PolicySubject("u1", "admin"),
        "delete",
        "incidents",
        audit_event=False,
    )

    assert result.allowed is False
    assert result.reason_code == "no_matching_policy"
    assert result.trace["rules_evaluated"]
    assert result.trace["rules_evaluated"][0]["reason_code"] == "operation_mismatch"


def test_trace_records_denial_conditions_without_sensitive_values(tmp_path):
    engine, _ = create_engine(tmp_path)

    result = engine.evaluate(
        PolicySubject("u1", "commander", "tenant-secret"),
        "close",
        "incidents",
        {"tenant_id": "another-secret"},
        audit_event=False,
    )

    assert result.reason_code == "tenant_mismatch"
    assert result.trace["decision"] == "deny"

    trace_text = json.dumps(result.trace)
    assert "tenant-secret" not in trace_text
    assert "another-secret" not in trace_text


def test_higher_priority_conflicting_rule_takes_precedence(tmp_path):
    rules = [
        {
            "resource": "reports",
            "action": "read",
            "roles": ["admin"],
            "priority": 10,
        },
        {
            "resource": "reports",
            "action": "read",
            "roles": ["commander"],
            "priority": 1,
        },
    ]

    engine, _ = create_engine(tmp_path, rules)

    result = engine.evaluate(
        PolicySubject("u1", "commander"),
        "read",
        "reports",
        audit_event=False,
    )

    assert result.allowed is False
    assert result.reason_code == "role_not_allowed"
    assert result.trace["rules_evaluated"][0]["priority"] == 10


def test_trace_is_available_from_engine(tmp_path):
    engine, _ = create_engine(tmp_path)

    result = engine.evaluate(
        PolicySubject("u1", "commander", "t1"),
        "close",
        "incidents",
        {"tenant_id": "t1"},
        audit_event=False,
    )

    assert engine.get_trace(result.evaluation_id) == result.trace

@pytest.mark.parametrize("action", ["read", "update", "delete"])
def test_cross_tenant_access_denied_for_all_actions(tmp_path, action):
    rules = [{
        "resource": "incidents",
        "action": action,
        "roles": ["commander"],
        "same_tenant": True,
    }]
    engine, _ = create_engine(tmp_path, rules)

    subject = PolicySubject("u1", "commander", "tenant-a")

    result = engine.evaluate(
        subject,
        action,
        "incidents",
        {"tenant_id": "tenant-b"},
    )

    assert not result.allowed
    assert result.reason_code == "tenant_mismatch"
