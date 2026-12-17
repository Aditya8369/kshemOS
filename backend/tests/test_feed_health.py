import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.feed_health import FeedHealthService


def test_feed_health_states_and_isolation():
    svc = FeedHealthService()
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
