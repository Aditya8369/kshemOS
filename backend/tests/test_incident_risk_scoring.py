import pytest

from app.services.incident_risk_scoring import (
    score_incident,
    severity_for_score,
    update_config,
)


@pytest.fixture(autouse=True)
def reset_config():
    from app.services import incident_risk_scoring as scoring

    scoring.CONFIG["thresholds"] = dict(scoring.DEFAULT_THRESHOLDS)
    scoring.CONFIG["weights"] = {
        key: dict(value)
        for key, value in scoring.DEFAULT_WEIGHTS.items()
    }
    yield


def test_low_risk_incident():
    result = score_incident(
        {"category": "other", "status": "new"},
        {
            "financial_impact": 10,
            "exposure": 10,
            "recurrence": 10,
            "threat_confidence": 10,
        },
    )
    assert result["risk_score"] == 10
    assert result["calculated_severity"] == "low"


def test_high_risk_incident():
    result = score_incident(
        {"category": "other", "status": "new"},
        {
            "financial_impact": 100,
            "exposure": 80,
            "recurrence": 90,
            "threat_confidence": 95,
        },
    )
    assert result["risk_score"] >= 75
    assert result["calculated_severity"] == "critical"


def test_incomplete_data_never_produces_critical():
    result = score_incident(
        {"category": "other"},
        {"financial_impact": 100},
    )
    assert result["data_complete"] is False
    assert result["calculated_severity"] != "critical"
    assert len(result["missing_factors"]) == 3


def test_missing_all_factors_is_not_critical():
    result = score_incident({"category": "other"})
    assert result["risk_score"] == 0
    assert result["calculated_severity"] == "low"
    assert result["data_complete"] is False


def test_category_specific_weights():
    result = score_incident(
        {"category": "financial_fraud"},
        {
            "financial_impact": 100,
            "exposure": 0,
            "recurrence": 0,
            "threat_confidence": 0,
        },
    )
    assert result["risk_score"] == 40


def test_invalid_numeric_values_are_missing():
    result = score_incident(
        {"category": "other"},
        {
            "financial_impact": float("nan"),
            "exposure": float("inf"),
            "recurrence": -10,
            "threat_confidence": 50,
        },
    )
    assert result["factors"]["financial_impact"] is None
    assert result["factors"]["exposure"] is None
    assert result["factors"]["recurrence"] == 0
    assert result["data_complete"] is False


def test_age_changes_priority_not_threat_severity():
    incident = {
        "category": "other",
        "status": "new",
        "opened_at": 1_000_000,
    }
    factors = {
        "financial_impact": 40,
        "exposure": 40,
        "recurrence": 40,
        "threat_confidence": 40,
    }

    result = score_incident(
        incident, factors, now_ms=1_000_000 + 12 * 3_600_000
    )
    assert result["risk_score"] == 40
    assert result["priority_score"] > result["risk_score"]


def test_resolved_incident_has_no_age_priority():
    result = score_incident(
        {
            "category": "other",
            "status": "resolved",
            "opened_at": 1_000_000,
        },
        {
            "financial_impact": 40,
            "exposure": 40,
            "recurrence": 40,
            "threat_confidence": 40,
        },
        now_ms=1_000_000 + 48 * 3_600_000,
    )
    assert result["priority_score"] == 40
    assert result["is_resolved"] is True


def test_threshold_boundaries():
    assert severity_for_score(24.99) == "low"
    assert severity_for_score(25) == "medium"
    assert severity_for_score(50) == "high"
    assert severity_for_score(75) == "high"
    assert severity_for_score(90) == "critical"


def test_threshold_configuration_validation():
    config = update_config(
        thresholds={
            "low": 20,
            "medium": 45,
            "high": 70,
            "critical": 85,
        }
    )
    assert config["thresholds"]["critical"] == 85

    with pytest.raises(ValueError):
        update_config(
            thresholds={
                "low": 80,
                "medium": 50,
                "high": 70,
                "critical": 90,
            }
        )
def test_threshold_boundaries():
    assert severity_for_score(24.99) == "low"
    assert severity_for_score(25) == "low"
    assert severity_for_score(49.99) == "low"
    assert severity_for_score(50) == "medium"
    assert severity_for_score(74.99) == "medium"
    assert severity_for_score(75) == "high"
    assert severity_for_score(89.99) == "high"
    assert severity_for_score(90) == "critical"
