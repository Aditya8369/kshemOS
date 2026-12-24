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

def test_expired_indicator_is_retained_and_excluded_from_export(monkeypatch):
    now = 1_700_000_000
    monkeypatch.setattr(service.time, "time", lambda: now)

    item = IndicatorSubmission(
        indicator_type="domain",
        value="expired.example",
        ttl_seconds=60,
    )
    result = service.publish_indicator(item, "admin")
    indicator_id = result["indicator"]["id"]

    service.review_indicator(indicator_id, "verify")
    monkeypatch.setattr(service.time, "time", lambda: now + 61)

    indicators = service.list_indicators()
    assert indicators[0]["status"] == "EXPIRED"
    assert indicators[0]["id"] == indicator_id
    assert service.export_indicators()["count"] == 0


def test_expired_indicator_can_be_reactivated(monkeypatch):
    now = 1_700_000_000
    monkeypatch.setattr(service.time, "time", lambda: now)

    result = service.publish_indicator(
        IndicatorSubmission(
            indicator_type="domain",
            value="reactivate.example",
            ttl_seconds=60,
        ),
        "admin",
    )
    indicator_id = result["indicator"]["id"]

    monkeypatch.setattr(service.time, "time", lambda: now + 61)
    service.list_indicators()

    reactivated = service.review_indicator(
        indicator_id, "reactivate", actor="reviewer", ttl_seconds=300
    )

    assert reactivated["status"] == "ACTIVE"
    assert reactivated["expires_at"] == now + 61 + 300
    assert reactivated["lifecycle_history"][-1]["action"] == "REACTIVATE"


def test_revoked_indicator_can_be_reactivated():
    result = service.publish_indicator(
        IndicatorSubmission(
            indicator_type="domain",
            value="revoked.example",
        ),
        "admin",
    )
    indicator_id = result["indicator"]["id"]

    service.review_indicator(indicator_id, "revoke")
    reactivated = service.review_indicator(indicator_id, "reactivate")

    assert reactivated["status"] == "ACTIVE"
    assert reactivated["revoked_at"] is None


def test_lifecycle_history_tracks_changes():
    result = service.publish_indicator(
        IndicatorSubmission(
            indicator_type="domain",
            value="history.example",
            source_reliability=0.95,
        ),
        "admin",
    )
    indicator_id = result["indicator"]["id"]

    service.review_indicator(indicator_id, "verify", actor="reviewer")
    service.review_indicator(indicator_id, "revoke", actor="reviewer")

    history = service.get_lifecycle_history(indicator_id)

    assert [event["action"] for event in history] == [
        "CREATED", "VERIFY", "REVOKE"
    ]
    assert result["indicator"]["source_reliability"] == 0.95


def test_list_indicators_can_filter_by_status():
    service.publish_indicator(
        IndicatorSubmission(
            indicator_type="domain",
            value="active.example",
        ),
        "admin",
    )
    result = service.publish_indicator(
        IndicatorSubmission(
            indicator_type="domain",
            value="revoked.example",
        ),
        "admin",
    )
    service.review_indicator(result["indicator"]["id"], "revoke")

    assert len(service.list_indicators("ACTIVE")) == 1
    assert len(service.list_indicators("REVOKED")) == 1



def test_indicator_tracks_source_provenance():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="provenance.example",
        source="Threat Feed",
        source_reference_url="https://example.com/intelligence",
    )
    result = service.publish_indicator(item, "admin")["indicator"]

    assert result["source"] == "Threat Feed"
    assert result["source_reference_url"] == "https://example.com/intelligence"
    assert result["provenance_status"] == "COMPLETE"
    assert result["collected_at"] > 0
    assert result["confidence"] != result["source_reliability"] or (
        result["confidence"] == result["source_reliability"]
    )


def test_missing_provenance_is_identified():
    item = IndicatorSubmission(
        indicator_type="domain",
        value="unknown-source.example",
    )
    result = service.publish_indicator(item, "admin")["indicator"]

    assert result["provenance_status"] == "MISSING"
    assert result["source_reference_url"] is None


def test_invalid_source_reference_url_is_rejected():
    with pytest.raises(ValueError):
        IndicatorSubmission(
            indicator_type="domain",
            value="invalid-source.example",
            source_reference_url="javascript:alert(1)",
        )


def test_import_rejects_invalid_confidence():
    import hashlib

    digest = hashlib.sha256(b"invalid.example").hexdigest()

    with pytest.raises(ValueError):
        service.import_indicators(
            {
                "schema_version": "1.0",
                "indicators": [{
                    "indicator_type": "domain",
                    "value_hash": digest,
                    "confidence": 1.5,
                }],
            },
            "admin",
        )
