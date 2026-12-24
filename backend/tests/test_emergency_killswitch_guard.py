"""Tests for thread-safe persistent emergency killswitch guard, dual-control quorum & audit chain."""

import pytest
from sqlalchemy import update

from app.services.emergency_killswitch_guard import (
    EmergencyKillswitchGuard,
    KillswitchAuditRow,
    KillswitchConflictError,
    SelfApprovalForbiddenError,
)


def test_killswitch_quorum_self_approval_and_restart_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'ks.db'}"
    g1 = EmergencyKillswitchGuard(database_url=db_url)
    act = g1.activate(switch_id="payments", actor_id="cmd-1", reason="Active mule wave")
    assert act["status"] == "ACTIVE"

    # Restart simulation: lockout must remain ACTIVE.
    g2 = EmergencyKillswitchGuard(database_url=db_url)
    assert g2.get_state("payments")["status"] == "ACTIVE"

    g2.request_release(switch_id="payments", actor_id="cmd-1", reason="Containment verified")
    with pytest.raises(SelfApprovalForbiddenError):
        g2.approve_release(switch_id="payments", approver_id="cmd-1")

    a1 = g2.approve_release(switch_id="payments", approver_id="cmd-2")
    assert a1["status"] == "RELEASE_REQUESTED"
    assert a1["approvals"] == 1

    a2 = g2.approve_release(switch_id="payments", approver_id="cmd-3")
    assert a2["status"] == "INACTIVE"
    assert a2["approvals"] == 2
    assert g2.verify_audit_chain("payments")["valid"] is True

    with pytest.raises(KillswitchConflictError):
        g2.activate(switch_id="payments", actor_id="cmd-1", reason="stale", expected_version=1)


def test_killswitch_audit_chain_detects_tampering(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'ks_tamper.db'}"
    g = EmergencyKillswitchGuard(database_url=db_url)
    g.activate(switch_id="api", actor_id="cmd-1", reason="Incident 1")
    assert g.verify_audit_chain("api")["valid"] is True

    with g._open_session() as session:
        session.execute(update(KillswitchAuditRow).where(KillswitchAuditRow.switch_id == "api").values(detail="tampered"))
        session.commit()

    check = g.verify_audit_chain("api")
    assert check["valid"] is False
    assert check["broken_seq"] is not None
