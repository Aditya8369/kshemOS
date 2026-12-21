"""Tests for Regional Threat Mesh anti-differencing snapping, privacy budgets, PII gate & lifecycle ledger."""

from datetime import datetime, timedelta, timezone

import pytest

from app.services.regional_threat_mesh_privacy import (
    InvalidAdvisoryTransitionError,
    PIILeakageError,
    PrivacyBudgetExceededError,
    RegionalThreatMeshPrivacyService,
    bucket_complaint_count,
    snap_to_canonical_cell,
    validate_zero_pii,
)


def test_canonical_grid_snapping_defeats_shift_differencing():
    c1 = snap_to_canonical_cell(28.6139, 77.2090)
    c2 = snap_to_canonical_cell(28.6210, 77.2150)
    assert c1 == c2


def test_bucket_complaint_count_suppresses_small_cells():
    assert bucket_complaint_count(0) == "SUPPRESSED"
    assert bucket_complaint_count(2) == "SUPPRESSED"
    assert bucket_complaint_count(3) == "3-5"
    assert bucket_complaint_count(7) == "6-10"
    assert bucket_complaint_count(18) == "10+"


def test_zero_pii_sanitizer_blocks_sensitive_patterns():
    validate_zero_pii("Notice: Electricity bill SMS fraud reported in West District.")
    with pytest.raises(PIILeakageError):
        validate_zero_pii("Contact victim at +919876543210")
    with pytest.raises(PIILeakageError):
        validate_zero_pii("Scammer UPI mule@okaxis")
    with pytest.raises(PIILeakageError):
        validate_zero_pii("PAN ABCDE1234F leaked")


def test_privacy_budget_throttling_and_durable_lifecycle_ledger(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'mesh_privacy.db'}"
    svc1 = RegionalThreatMeshPrivacyService(database_url=db_url)
    t0 = datetime.now(timezone.utc)

    for _ in range(3):
        res = svc1.consume_query_budget(client_id="cli-1", cell_key="CELL:28.60:77.20", max_queries=3, window_seconds=60, now=t0)
    assert res["remaining"] == 0

    with pytest.raises(PrivacyBudgetExceededError):
        svc1.consume_query_budget(client_id="cli-1", cell_key="CELL:28.60:77.20", max_queries=3, window_seconds=60, now=t0 + timedelta(seconds=10))

    svc1.record_advisory_transition(advisory_id="ADV-1", to_status="DRAFTED_PENDING_APPROVAL", actor_id="system", now=t0)
    svc1.record_advisory_transition(advisory_id="ADV-1", to_status="PUBLISHED_ACTIVE", actor_id="cmd-1", expected_from_status="DRAFTED_PENDING_APPROVAL", now=t0 + timedelta(seconds=5))

    with pytest.raises(InvalidAdvisoryTransitionError):
        svc1.record_advisory_transition(advisory_id="ADV-1", to_status="DRAFTED_PENDING_APPROVAL", actor_id="cmd-2")

    # Restart simulation: ledger and budget persist cleanly.
    svc2 = RegionalThreatMeshPrivacyService(database_url=db_url)
    history = svc2.get_advisory_audit("ADV-1")
    assert len(history) == 2
    assert history[-1]["to_status"] == "PUBLISHED_ACTIVE"
    assert history[-1]["actor_id"] == "cmd-1"
