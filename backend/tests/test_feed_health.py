import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.feed_health import FeedHealthService


def test_feed_health_states_and_isolation(tmp_path):
    svc = FeedHealthService(database_url=f"sqlite:///{tmp_path / 'fh1.db'}")
    t0 = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc)
    svc.register_source(source_id="src-1", provider="CERT-In", feed_type="domains", polling_interval_minutes=60)
    svc.register_source(source_id="src-2", provider="NPCI", feed_type="upi", polling_interval_minutes=60)

    h1 = svc.record_fetch_result(source_id="src-1", success=True, counts={"new": 5, "updated": 1, "unchanged": 10, "rejected": 0, "duplicate": 0}, now=t0)
    assert h1["health_state"] == "healthy"

    stale_view = svc.get_source_health(source_id="src-1", now=t0 + timedelta(minutes=150))
    assert stale_view["health_state"] == "stale"

    for _ in range(3):
        svc.record_fetch_result(source_id="src-2", success=False, error_summary="Timeout", now=t0)
    assert svc.get_source_health(source_id="src-2", now=t0)["health_state"] == "failing"


def test_hysteresis_breaker_mttr_and_restart_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'fh_persist.db'}"
    t0 = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc)
    s1 = FeedHealthService(database_url=db_url, failure_threshold=3, recovery_threshold=2)
    s1.register_source(source_id="src-flaky", provider="ISP", feed_type="ip", polling_interval_minutes=30)

    for i in range(3):
        s1.record_fetch_result(source_id="src-flaky", success=False, error_summary="502", now=t0 + timedelta(seconds=i))
    assert s1.get_source_health(source_id="src-flaky", now=t0 + timedelta(seconds=5))["breaker_state"] == "OPEN"

    # Restart simulation: breaker stays OPEN, single success only enters HALF_OPEN.
    s2 = FeedHealthService(database_url=db_url, failure_threshold=3, recovery_threshold=2)
    r1 = s2.record_fetch_result(source_id="src-flaky", success=True, now=t0 + timedelta(seconds=60))
    assert r1["breaker_state"] == "HALF_OPEN"
    assert len(s2.list_outage_episodes("src-flaky")) == 1
    assert s2.list_outage_episodes("src-flaky")[0]["resolved_at"] is None

    # Second consecutive success closes breaker and records MTTR.
    r2 = s2.record_fetch_result(source_id="src-flaky", success=True, now=t0 + timedelta(seconds=120))
    assert r2["breaker_state"] == "CLOSED"
    ep = s2.list_outage_episodes("src-flaky")[0]
    assert ep["resolved_at"] is not None
    assert ep["mttr_seconds"] == 118.0
