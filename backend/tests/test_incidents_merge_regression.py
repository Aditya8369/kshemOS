"""Regression tests for #921: incidents.py merge artifact and timestamp units."""
from pathlib import Path
import py_compile

import pytest

from app.security import Principal
from app.services import incidents


@pytest.fixture(autouse=True)
def _clean_incidents_state():
    incidents.reset()
    incidents._handover_records.clear()
    yield
    incidents.reset()
    incidents._handover_records.clear()


def test_incidents_service_compiles_and_exports_top_level_helpers():
    service_path = Path(__file__).resolve().parents[1] / "app" / "services" / "incidents.py"
    py_compile.compile(str(service_path), doraise=True)

    for name in (
        "update_incident_idempotent_authorized",
        "submit_resolution_review",
        "get_incomplete_resolution_reviews",
        "get_resolution_review_statistics",
        "create_shift_handover",
        "acknowledge_shift_handover",
        "get_shift_handovers",
    ):
        assert callable(getattr(incidents, name)), f"Missing callable {name}"


def test_update_incident_idempotent_authorized_executes_restored_body():
    admin = Principal(
        subject="OFF-ADMIN-1",
        role="admin",
        jurisdiction_id="JUR-TEST",
        regions=("East Zone",),
    )

    result = incidents.update_incident_idempotent_authorized(
        admin,
        "INC-9999",
        {"status": "in_progress"},
        operation_id="op-missing-921",
    )
    assert result["status"] == "failed"
    assert result["error"] == "Incident INC-9999 not found on server"


def test_submit_resolution_review_uses_millisecond_updated_at():
    created = incidents.create_incident(
        category="scam_call",
        description="Test call",
        region="East Zone",
        now=1_700_000_000_000,
    )
    incidents.update_incident(created["id"], {"status": "resolved"}, now=1_700_000_001_000)

    before = incidents._now_ms()
    review = incidents.submit_resolution_review(
        created["id"],
        reviewer_id="REV-1",
        decision="approved",
        documentation_rating=5,
        feedback="Verified resolution steps.",
    )
    after = incidents._now_ms()

    assert review is not None
    updated = incidents.get_incident(created["id"])
    assert updated is not None
    assert before <= updated["updated_at"] <= after
    assert updated["updated_at"] > 1_000_000_000_000
