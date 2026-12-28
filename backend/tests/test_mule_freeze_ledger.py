"""Tests for durable mule freeze dispatch idempotency, dual-approval unfreeze gate & audit trail."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.mule_freeze_ledger import (
    FreezeTransitionError,
    MuleFreezeLedger,
    SelfApprovalForbiddenError,
)


def test_idempotent_dispatch_and_dual_approval_unfreeze_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'mule.db'}"
    l1 = MuleFreezeLedger(database_url=db_url)

    def dispatch():
        return l1.dispatch_freeze(
            tenant_id="t1",
            idempotency_key="idem-mule-1",
            case_id="CASE-77",
            account_id="ACCT-9988",
            bank_code="sbi",
            actor_id="off-1",
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: dispatch(), range(4)))
    freeze_ids = {r["freeze_id"] for r in results}
    assert len(freeze_ids) == 1
    assert sum(1 for r in results if not r["duplicate"]) == 1
    fid = next(iter(freeze_ids))

    with pytest.raises(FreezeTransitionError):
        l1.request_unfreeze(freeze_id=fid, actor_id="off-1", reason="too early")

    l1.acknowledge_freeze(freeze_id=fid, actor_id="bank-gateway", bank_ref="REF-123")
    l1.request_unfreeze(freeze_id=fid, actor_id="off-1", reason="Cleared by court")

    with pytest.raises(SelfApprovalForbiddenError):
        l1.approve_unfreeze(freeze_id=fid, approver_id="off-1")

    a1 = l1.approve_unfreeze(freeze_id=fid, approver_id="cmd-1")
    assert a1["status"] == "UNFREEZE_REQUESTED"
    assert a1["approvals"] == 1

    # Restart simulation: pending approval persists cleanly.
    l2 = MuleFreezeLedger(database_url=db_url)
    a2 = l2.approve_unfreeze(freeze_id=fid, approver_id="cmd-2")
    assert a2["status"] == "RELEASED"
    assert a2["approvals"] == 2
    assert any(e["to_status"] == "RELEASED" for e in l2.list_audit(fid))
