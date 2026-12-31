"""Unit tests for idempotent mule-account freeze-notice dispatch tracker (#1114)."""

from __future__ import annotations

import pytest

from app.services.freeze_dispatch_tracker import FreezeDispatchTracker


def test_idempotent_dispatch_returns_existing_notice_and_tracks_delivery():
    tracker = FreezeDispatchTracker()
    first = tracker.dispatch(
        idempotency_key="idem-123",
        incident_id="INC-1",
        bank_ifsc="SBIN0001234",
        account_ref="ACC-XXXX1234",
        amount_inr=50000.0,
        authorized_by="OFF-1",
    )
    assert first["status"] == "queued"
    assert first["idempotent_replay"] is False

    dup = tracker.dispatch(
        idempotency_key="idem-123",
        incident_id="INC-1",
        bank_ifsc="SBIN0001234",
        account_ref="ACC-XXXX1234",
        amount_inr=50000.0,
        authorized_by="OFF-1",
    )
    assert dup["notice_id"] == first["notice_id"]
    assert dup["idempotent_replay"] is True

    failed = tracker.update_status(first["notice_id"], new_status="failed", note="bank timeout")
    assert failed["status"] == "failed"

    acked = tracker.update_status(first["notice_id"], new_status="acknowledged", note="nodal ref 99")
    assert acked["status"] == "acknowledged"
    assert len(acked["history"]) == 3

    # Cannot transition backwards from acknowledged
    with pytest.raises(ValueError):
        tracker.update_status(first["notice_id"], new_status="queued")
