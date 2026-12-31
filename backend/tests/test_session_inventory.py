from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.session_inventory import RefreshTokenReuseError, SessionInventoryService


def test_session_inventory_and_revocation(tmp_path):
    svc = SessionInventoryService(database_url=f"sqlite:///{tmp_path / 'ses1.db'}")
    s1 = svc.create_session(principal_id="user-1", raw_token="tok-1", device_label="Chrome")
    s2 = svc.create_session(principal_id="user-1", raw_token="tok-2", device_label="Mobile")
    assert "token_hash" not in s1
    assert svc.is_token_active(raw_token="tok-2") is True
    svc.revoke_session(session_id=s2["session_id"], actor_id="user-1")
    assert svc.is_token_active(raw_token="tok-2") is False
    assert len(svc.list_sessions(principal_id="user-1", current_session_id=s1["session_id"])) == 1


def test_cross_account_revocation_rejected(tmp_path):
    svc = SessionInventoryService(database_url=f"sqlite:///{tmp_path / 'ses2.db'}")
    s1 = svc.create_session(principal_id="user-1", raw_token="tok-1")
    with pytest.raises(PermissionError):
        svc.revoke_session(session_id=s1["session_id"], actor_id="user-2")


def test_refresh_rotation_reuse_cascade_and_restart_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'ses_reuse.db'}"
    svc1 = SessionInventoryService(database_url=db_url)
    svc1.create_session(principal_id="officer-1", raw_token="access-1", raw_refresh_token="rt-gen-1")

    rotated = svc1.rotate_refresh_token(raw_refresh_token="rt-gen-1", new_raw_refresh_token="rt-gen-2")
    assert rotated["refresh_token"] == "rt-gen-2"

    # Restart simulation: replay of rt-gen-1 must revoke the entire family including rt-gen-2 & access-1.
    svc2 = SessionInventoryService(database_url=db_url)
    with pytest.raises(RefreshTokenReuseError):
        svc2.rotate_refresh_token(raw_refresh_token="rt-gen-1")

    assert svc2.is_token_active(raw_token="access-1") is False
    with pytest.raises(PermissionError):
        svc2.rotate_refresh_token(raw_refresh_token="rt-gen-2")

    events = svc2.list_audit_events(principal_id="officer-1")
    assert any(e["action"] == "REFRESH_TOKEN_REUSE_DETECTED" and e["severity"] == "CRITICAL" for e in events)


def test_monotonic_revocation_epoch_and_concurrent_rotate(tmp_path):
    svc = SessionInventoryService(database_url=f"sqlite:///{tmp_path / 'ses_epoch.db'}")
    svc.create_session(principal_id="u1", raw_token="a1", raw_refresh_token="rt-race")
    svc.create_session(principal_id="u2", raw_token="b1")

    def attempt_rotate(i: int):
        try:
            svc.rotate_refresh_token(raw_refresh_token="rt-race", new_raw_refresh_token=f"rt-win-{i}")
            return "ok"
        except PermissionError:
            return "err"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_rotate, [1, 2]))
    assert results.count("ok") == 1

    res = svc.revoke_all_principal_sessions(principal_id="u1", actor_id="admin")
    assert res["revocation_epoch"] == 1
    assert svc.is_token_active(raw_token="a1") is False
    assert svc.is_token_active(raw_token="b1") is True


def test_normal_session_has_low_risk(tmp_path):
    svc = SessionInventoryService(
        database_url=f"sqlite:///{tmp_path / 'normal_risk.db'}"
    )
    svc.create_session(principal_id="user-1", raw_token="normal-token")

    sessions = svc.list_sessions(principal_id="user-1")

    assert len(sessions) == 1
    assert sessions[0]["risk_level"] == "LOW"
    assert sessions[0]["concurrent_session_count"] == 1


def test_multiple_concurrent_sessions_generate_risk(tmp_path):
    svc = SessionInventoryService(
        database_url=f"sqlite:///{tmp_path / 'anomaly_risk.db'}"
    )

    for index in range(3):
        svc.create_session(
            principal_id="user-1",
            raw_token=f"session-token-{index}",
        )

    sessions = svc.list_sessions(principal_id="user-1")

    assert len(sessions) == 3
    assert all(item["risk_level"] == "MEDIUM" for item in sessions)
    assert all(item["concurrent_session_count"] == 3 for item in sessions)
