import pytest

from app.services.custom_detection_rules import RuleEngine, validate_pattern


@pytest.fixture
def engine():
    return RuleEngine()


def make_rule(**overrides):
    data = {
        "name": "Urgent payment demand",
        "match_type": "phrase",
        "pattern": "send money immediately",
        "severity": "high",
        "confidence": 0.95,
        "priority": 10,
        "enabled": True,
        "incident_categories": ["digital_arrest"],
    }
    data.update(overrides)
    return data


def test_phrase_rule_matches_case_insensitively(engine):
    rule = engine.create_rule(make_rule(), "admin")
    result = engine.test_rule(rule.id, "Please SEND MONEY IMMEDIATELY")
    assert result["matched"] is True


def test_keyword_uses_word_boundaries(engine):
    rule = engine.create_rule(
        make_rule(match_type="keyword", pattern="bank"), "admin"
    )
    assert engine.test_rule(rule.id, "bank transfer")["matched"]
    assert not engine.test_rule(rule.id, "banking transfer")["matched"]


def test_regex_rule_matches(engine):
    rule = engine.create_rule(
        make_rule(match_type="regex", pattern=r"account\s+blocked"),
        "admin",
    )
    assert engine.test_rule(rule.id, "Your account blocked")["matched"]


@pytest.mark.parametrize(
    "pattern",
    [r"(a+)+$", r"(.*)+", r"(a)\\1", r"(?=abc)abc"],
)
def test_unsafe_regex_is_rejected(pattern):
    with pytest.raises(ValueError):
        validate_pattern("regex", pattern)


def test_disabled_rule_does_not_trigger(engine):
    rule = engine.create_rule(make_rule(enabled=False), "admin")
    assert engine.evaluate("send money immediately") == []


def test_priority_order_is_respected(engine):
    engine.create_rule(make_rule(name="Low priority", priority=1), "admin")
    engine.create_rule(make_rule(name="High priority", priority=50), "admin")

    matches = engine.evaluate("send money immediately")
    assert matches[0]["priority"] == 50
    assert matches[1]["priority"] == 1


def test_category_filter_is_respected(engine):
    engine.create_rule(make_rule(), "admin")
    assert engine.evaluate(
        "send money immediately", category="unrelated"
    ) == []


def test_update_creates_new_version(engine):
    rule = engine.create_rule(make_rule(), "admin")
    updated = engine.update_rule(
        rule.id, {"severity": "critical"}, "commander"
    )
    assert updated.version == 2
    assert updated.severity == "critical"


def test_history_and_rollback(engine):
    rule = engine.create_rule(make_rule(), "admin")
    engine.update_rule(rule.id, {"severity": "critical"}, "admin")

    restored = engine.rollback(rule.id, 1, "commander")
    assert restored.severity == "high"
    assert restored.version == 3

    history = engine.get_history(rule.id)
    assert [entry["version"] for entry in history] == [1, 2, 3]
    assert history[-1]["action"] == "rollback_to_1"


def test_enable_validates_rule(engine):
    rule = engine.create_rule(make_rule(enabled=False), "admin")
    enabled = engine.set_enabled(rule.id, True, "admin")
    assert enabled.enabled is True


def test_sample_size_is_limited(engine):
    rule = engine.create_rule(make_rule(), "admin")
    with pytest.raises(ValueError):
        engine.test_rule(rule.id, "x" * 20001)


def test_missing_rule_raises(engine):
    with pytest.raises(KeyError):
        engine.get_rule("missing")
