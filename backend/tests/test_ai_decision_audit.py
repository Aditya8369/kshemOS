import pytest

from app.services import audit


@pytest.fixture(autouse=True)
def clean_audit():
    audit.reset()
    yield
    audit.reset()


def test_records_ai_decision_with_model_metadata():
    event = audit.record_ai_decision(
        actor_id="ai-service",
        resource_id="INC-101",
        model_name="incident-classifier",
        model_version="v2.1",
        prediction="high",
        confidence=0.92,
        explanation={"signals": ["threat", "urgency"]},
    )

    assert event["action"] == "AI_DECISION_RECORDED"
    assert event["metadata"]["model_version"] == "v2.1"
    assert event["metadata"]["confidence"] == 0.92
    assert event["event_hash"]


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), True])
def test_rejects_invalid_confidence(confidence):
    with pytest.raises(ValueError):
        audit.record_ai_decision(
            actor_id="ai-service",
            resource_id="INC-101",
            model_name="classifier",
            model_version="v1",
            prediction="high",
            confidence=confidence,
            explanation={"reason": "test"},
        )


@pytest.mark.parametrize("field", ["model_name", "model_version"])
def test_rejects_missing_model_metadata(field):
    values = {
        "actor_id": "ai-service",
        "resource_id": "INC-101",
        "model_name": "classifier",
        "model_version": "v1",
        "prediction": "high",
        "confidence": 0.8,
        "explanation": {"reason": "test"},
    }
    values[field] = ""

    with pytest.raises(ValueError):
        audit.record_ai_decision(**values)


def test_rejects_invalid_prediction():
    with pytest.raises(ValueError):
        audit.record_ai_decision(
            actor_id="ai-service",
            resource_id="INC-101",
            model_name="classifier",
            model_version="v1",
            prediction="",
            confidence=0.8,
            explanation={"reason": "test"},
        )


def test_tracks_human_override_and_verified_outcome():
    event = audit.record_ai_decision(
        actor_id="ai-service",
        resource_id="INC-101",
        model_name="classifier",
        model_version="v1",
        prediction="high",
        confidence=0.8,
        explanation={"reason": "risk signals"},
        human_override={
            "actor_id": "OFF-101",
            "prediction": "medium",
            "reason": "Manual evidence review",
        },
        verified_outcome="medium",
    )

    assert event["metadata"]["human_override"]["actor_id"] == "OFF-101"
    assert event["metadata"]["verified_outcome"] == "medium"
    assert audit.verify_integrity()["valid"] is True
