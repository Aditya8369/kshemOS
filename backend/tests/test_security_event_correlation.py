import time

import pytest

from app.services import security_event_correlation as service
from app.services.security_event_correlation import SecurityEventCreate


@pytest.fixture(autouse=True)
def clean_state():
    service.reset_state()
    yield
    service.reset_state()


def event(source="sms", indicator="bad.example", offset=0):
    return SecurityEventCreate(
        source=source,
        event_type="suspicious_message",
        occurred_at=int(time.time() * 1000) + offset,
        indicators={"domain": [indicator]},
    )


def test_ingestion_assigns_unique_event_id():
    first = service.ingest_event(event())
    second = service.ingest_event(event(indicator="other.example"))
    assert first["event_id"] != second["event_id"]


def test_duplicate_ingestion_is_idempotent():
    payload = event()
    first = service.ingest_event(payload)
    second = service.ingest_event(payload)
    assert first["event_id"] == second["event_id"]
    assert second["duplicate"] is True


def test_shared_indicator_correlates_events():
    first = service.ingest_event(event())
    second = service.ingest_event(event(source="browser"))
    assert first["campaigns"]
    assert second["campaigns"] == first["campaigns"]


def test_different_indicators_do_not_correlate():
    service.ingest_event(event(indicator="one.example"))
    second = service.ingest_event(event(indicator="two.example"))
    assert len(second["campaigns"]) == 1


def test_campaign_review_and_audit():
    result = service.ingest_event(event())
    campaign_id = result["campaigns"][0]
    reviewed = service.review_campaign(
        campaign_id, "confirm", "admin-test", "Analyst confirmed"
    )
    assert reviewed["status"] == "CONFIRMED"
    assert service.audit_history()[-1]["actor"] == "admin-test"


def test_dismissed_campaign_is_not_reopened():
    result = service.ingest_event(event())
    campaign_id = result["campaigns"][0]
    service.review_campaign(campaign_id, "dismiss", "admin-test")
    with pytest.raises(ValueError):
        service.review_campaign(campaign_id, "confirm", "admin-test")


def test_raw_indicators_are_not_returned():
    service.ingest_event(event(indicator="private.example"))
    campaign = service.list_campaigns()[0]
    assert "private.example" not in str(campaign)

@pytest.fixture
def correlation_database(tmp_path, monkeypatch):
    from app.services import persistence

    db_file = tmp_path / "security_correlation.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    persistence.reset_engine_cache()
    yield db_file
    persistence.reset_engine_cache()


def test_sqlite_event_and_campaign_survive_engine_reset(correlation_database):
    from app.services import persistence
    from app.services import security_event_correlation as correlation

    now = int(time.time() * 1000)
    payload = SecurityEventCreate(
        source="persistence_test",
        event_type="suspicious_sender",
        occurred_at=now,
        indicators={"sender": ["test-sender@example.test"]},
    )

    first = correlation.ingest_event(payload)
    assert first["duplicate"] is False
    assert len(first["campaigns"]) == 1

    persistence.reset_engine_cache()

    campaigns = correlation.list_campaigns()
    assert len(campaigns) == 1
    assert campaigns[0]["campaign_id"] == first["campaigns"][0]
    assert first["event_id"] in campaigns[0]["event_ids"]


def test_sqlite_duplicate_ingestion_is_idempotent(correlation_database):
    from app.services import security_event_correlation as correlation

    payload = SecurityEventCreate(
        source="persistence_test",
        event_type="duplicate_test",
        occurred_at=int(time.time() * 1000),
        indicators={"domain": ["duplicate.example.test"]},
    )

    first = correlation.ingest_event(payload)
    second = correlation.ingest_event(payload)

    assert first["event_id"] == second["event_id"]
    assert second["duplicate"] is True


def test_sqlite_campaign_review_and_audit_survive_engine_reset(correlation_database):
    from app.services import persistence
    from app.services import security_event_correlation as correlation

    payload = SecurityEventCreate(
        source="persistence_test",
        event_type="review_test",
        occurred_at=int(time.time() * 1000),
        indicators={"ip": ["192.0.2.45"]},
    )

    result = correlation.ingest_event(payload)
    campaign_id = result["campaigns"][0]

    reviewed = correlation.review_campaign(
        campaign_id,
        "confirm",
        "test-admin",
        "Confirmed during persistence test",
    )
    assert reviewed["status"] == "CONFIRMED"

    persistence.reset_engine_cache()

    campaigns = correlation.list_campaigns()
    assert campaigns[0]["status"] == "CONFIRMED"

    history = correlation.audit_history()
    assert len(history) == 1
    assert history[0]["campaign_id"] == campaign_id
    assert history[0]["actor"] == "test-admin"
