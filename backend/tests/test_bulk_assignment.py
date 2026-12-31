import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.bulk_assignment import BulkAssignmentService, PreviewStaleError


def test_bulk_assign_preview_and_idempotent_apply(tmp_path):
    svc = BulkAssignmentService(database_url=f"sqlite:///{tmp_path / 'blk1.db'}")
    prev = svc.preview(
        tenant_id="t1",
        incident_ids=["INC-101", "INC-103", "INC-999"],
        target_responder="officer-a",
        actor_role="supervisor",
    )
    assert prev["eligible_count"] == 1
    assert prev["ineligible_count"] == 2
    assert len(prev["preview_token"]) == 64

    res1 = svc.apply(
        tenant_id="t1",
        incident_ids=["INC-101", "INC-103"],
        target_responder="officer-a",
        idempotency_key="idem-1",
        actor_id="sup-1",
        actor_role="supervisor",
    )
    res2 = svc.apply(
        tenant_id="t1",
        incident_ids=["INC-101", "INC-103"],
        target_responder="officer-a",
        idempotency_key="idem-1",
        actor_id="sup-1",
        actor_role="supervisor",
    )
    assert res1["bulk_operation_id"] == res2["bulk_operation_id"]
    assert res1["succeeded"] == ["INC-101"]
    assert len(res1["failed"]) == 1


def test_idempotency_durability_stale_token_and_all_or_nothing(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'blk_persist.db'}"
    s1 = BulkAssignmentService(database_url=db_url)
    prev = s1.preview(
        tenant_id="t1",
        incident_ids=["INC-101"],
        target_responder="officer-a",
        actor_role="supervisor",
    )
    # Simulate drift before apply.
    s1._incidents["INC-101"]["assignee"] = "officer-b"
    with pytest.raises(PreviewStaleError):
        s1.apply(
            tenant_id="t1",
            incident_ids=["INC-101"],
            target_responder="officer-a",
            idempotency_key="idem-drift",
            actor_id="sup-1",
            actor_role="supervisor",
            preview_token=prev["preview_token"],
        )

    # ALL_OR_NOTHING aborts cleanly when any item is ineligible.
    with pytest.raises(ValueError, match="ALL_OR_NOTHING"):
        s1.apply(
            tenant_id="t1",
            incident_ids=["INC-101", "INC-103"],
            target_responder="officer-a",
            idempotency_key="idem-atomic",
            actor_id="sup-1",
            actor_role="supervisor",
            mode="ALL_OR_NOTHING",
        )

    applied = s1.apply(
        tenant_id="t1",
        incident_ids=["INC-101"],
        target_responder="officer-a",
        idempotency_key="idem-ok",
        actor_id="sup-1",
        actor_role="supervisor",
    )

    # Restart simulation: replay returns identical persisted batch with no duplicate items.
    s2 = BulkAssignmentService(database_url=db_url)
    replayed = s2.apply(
        tenant_id="t1",
        incident_ids=["INC-101"],
        target_responder="officer-a",
        idempotency_key="idem-ok",
        actor_id="sup-1",
        actor_role="supervisor",
    )
    assert replayed["bulk_operation_id"] == applied["bulk_operation_id"]
    assert len(s2.list_batch_items(applied["bulk_operation_id"])) == 1
