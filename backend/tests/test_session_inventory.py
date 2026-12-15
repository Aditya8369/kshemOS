import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.session_inventory import SessionInventoryService


def test_session_inventory_and_revocation():
    svc = SessionInventoryService()
    s1 = svc.create_session(principal_id="user-1", raw_token="tok-1", device_label="Chrome")
    s2 = svc.create_session(principal_id="user-1", raw_token="tok-2", device_label="Mobile")
    assert "token_hash" not in s1
    assert svc.is_token_active(raw_token="tok-2") is True
    svc.revoke_session(session_id=s2["session_id"], actor_id="user-1")
    assert svc.is_token_active(raw_token="tok-2") is False
    assert len(svc.list_sessions(principal_id="user-1", current_session_id=s1["session_id"])) == 1


def test_cross_account_revocation_rejected():
    svc = SessionInventoryService()
    s1 = svc.create_session(principal_id="user-1", raw_token="tok-1")
    with pytest.raises(PermissionError):
        svc.revoke_session(session_id=s1["session_id"], actor_id="user-2")
