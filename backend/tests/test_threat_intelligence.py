import pytest

from app.services import threat_intelligence as service
from app.services.threat_intelligence import IndicatorSubmission


@pytest.fixture(autouse=True)
def clean_state():
    service.reset_state()
    yield
    service.reset_state()


def test_indicator_validation():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="MALICIOUS.EXAMPLE",
    )
    assert item.value == "malicious.example"


def test_invalid_phone_is_rejected():
    with pytest.raises(ValueError):
        IndicatorSubmission(
            indicator_type="phone",
            value="not-a-phone",
        )


def test_duplicate_indicator_is_detected():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="bad.example",
    )
    first = service.publish_indicator(item, "admin")
    second = service.publish_indicator(item, "admin")
    assert first["duplicate"] is False
    assert second["duplicate"] is True


def test_private_indicator_value_is_not_exported():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="private.example",
    )
    result = service.publish_indicator(item, "admin")
    assert "private.example" not in str(result)
    assert "value_hash" in result["indicator"]


def test_unverified_indicators_are_not_exported():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="bad.example",
    )
    service.publish_indicator(item, "admin")
    assert service.export_indicators()["count"] == 0


def test_verified_indicator_can_be_exported():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="bad.example",
    )
    result = service.publish_indicator(item, "admin")
    service.review_indicator(result["indicator"]["id"], "verify")
    assert service.export_indicators()["count"] == 1


def test_revoked_indicator_is_not_exported():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="bad.example",
    )
    result = service.publish_indicator(item, "admin")
    service.review_indicator(result["indicator"]["id"], "revoke")
    assert service.export_indicators()["count"] == 0


def test_import_rejects_invalid_schema():
    with pytest.raises(ValueError):
        service.import_indicators({"schema_version": "99"}, "admin")


def test_import_accepts_hash_only_records():
    import hashlib

    digest = hashlib.sha256(b"bad.example").hexdigest()
    result = service.import_indicators(
        {
            "schema_version": "1.0",
            "indicators": [{
                "indicator_type": "domain",
                "value_hash": digest,
                "confidence": 0.8,
            }],
        },
        "admin",
    )
    assert result["imported"] == 1
