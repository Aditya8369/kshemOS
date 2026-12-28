"""Regression #807: SIM-Swap/ATO events and alerts must persist across restarts."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from app.services.sim_swap_warning_service import (
    ingest_security_event,
    list_user_alerts,
    list_user_events,
    reset_sim_swap_store,
    run_analysis_and_correlate,
    update_alert_status,
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sswap.db'}")
    reset_sim_swap_store()
    yield
    reset_sim_swap_store()


def test_events_and_alerts_survive_restart():
    ingest_security_event(
        "USER-1",
        event_type="sim_replacement_reported",
        timestamp="2026-12-27T09:00:00Z",
    )
    ingest_security_event(
        "USER-1",
        event_type="password_reset_request",
        timestamp="2026-12-27T09:10:00Z",
    )

    res = run_analysis_and_correlate("USER-1")
    assert len(res["alerts"]) == 1
    alert_id = res["alerts"][0]["alert_id"]

    # "Restart": all reads go through a fresh session against the same DB file.
    events = list_user_events("USER-1")
    assert len(events) == 2
    alerts = list_user_alerts("USER-1")
    assert len(alerts) == 1
    assert alerts[0]["alert_id"] == alert_id
    assert alerts[0]["status"] == "new"

    # Update alert status persists too.
    got = update_alert_status(alert_id, "USER-1", status="acknowledged")
    assert got["status"] == "acknowledged"
    assert list_user_alerts("USER-1")[0]["status"] == "acknowledged"

    # Cross-user isolation.
    ingest_security_event("USER-2", event_type="auth_failure", timestamp="2026-12-27T10:00:00Z")
    assert len(list_user_events("USER-2")) == 1
    assert len(list_user_events("USER-1")) == 2

    reset_sim_swap_store()
    assert list_user_events("USER-1") == []
    assert list_user_alerts("USER-1") == []
