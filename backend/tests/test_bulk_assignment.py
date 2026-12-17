import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.bulk_assignment import BulkAssignmentService


def test_bulk_assign_preview_and_idempotent_apply():
    svc = BulkAssignmentService()
    prev = svc.preview(
        tenant_id="t1",
        incident_ids=["INC-101", "INC-103", "INC-999"],
        target_responder="officer-a",
        actor_role="supervisor",
    )
    assert prev["eligible_count"] == 1
    assert prev["ineligible_count"] == 2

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
