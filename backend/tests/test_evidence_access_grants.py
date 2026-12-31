import time
import uuid

import pytest

from app.services import evidence_access_grants as grants


def make_grant(**overrides):
    data = {
        "case_id": "CASE-" + uuid.uuid4().hex[:8],
        "recipient_id": "OFF-REVIEWER",
        "created_by": "OFF-ADMIN",
        "expires_at": int(time.time()) + 3600,
        "can_read": True,
        "can_download": False,
    }
    data.update(overrides)
    return grants.create(**data)


def test_grant_allows_read_but_not_download():
    grant = make_grant()

    allowed, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id=grant["case_id"],
        recipient_id="OFF-REVIEWER",
        permission="read",
    )
    assert allowed is not None
    assert error is None

    denied, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id=grant["case_id"],
        recipient_id="OFF-REVIEWER",
        permission="download",
    )
    assert denied is None
    assert error == "permission_denied"


def test_grant_denies_cross_case_access():
    grant = make_grant()

    allowed, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id="ANOTHER-CASE",
        recipient_id="OFF-REVIEWER",
        permission="read",
    )
    assert allowed is None
    assert error == "case_mismatch"


def test_grant_denies_wrong_recipient():
    grant = make_grant()

    allowed, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id=grant["case_id"],
        recipient_id="OFF-OTHER",
        permission="read",
    )
    assert allowed is None
    assert error == "unauthorized"


def test_expired_grant_is_denied():
    grant = make_grant()

    # Simulate the passage of time after a valid grant was created.
    with grants._lock, grants._connect() as db:
        db.execute(
            "UPDATE evidence_access_grants SET expires_at = ? WHERE grant_id = ?",
            (int(time.time()) - 10, grant["grant_id"]),
        )
        db.commit()

    allowed, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id=grant["case_id"],
        recipient_id="OFF-REVIEWER",
        permission="read",
    )
    assert allowed is None
    assert error == "expired"


def test_revoked_grant_is_denied():
    grant = make_grant()
    assert grants.revoke(grant["grant_id"], "OFF-ADMIN")

    allowed, error = grants.validate(
        grant_id=grant["grant_id"],
        case_id=grant["case_id"],
        recipient_id="OFF-REVIEWER",
        permission="read",
    )
    assert allowed is None
    assert error == "revoked"


def test_grant_requires_future_expiry():
    with pytest.raises(ValueError, match="future"):
        make_grant(expires_at=int(time.time()) - 1)


def test_grant_requires_at_least_one_permission():
    with pytest.raises(ValueError, match="permission"):
        make_grant(can_read=False, can_download=False)


def test_grant_is_persisted():
    grant = make_grant()
    loaded = grants.get(grant["grant_id"])

    assert loaded is not None
    assert loaded["case_id"] == grant["case_id"]
    assert loaded["recipient_id"] == grant["recipient_id"]

def test_revoke_is_idempotent():
    grant = make_grant()

    assert grants.revoke(grant["grant_id"], "OFF-ADMIN") is True
    assert grants.revoke(grant["grant_id"], "OFF-ADMIN") is False


def test_list_expired_returns_unrevoked_expired_grants():
    grant = make_grant()

    with grants._lock, grants._connect() as db:
        db.execute(
            "UPDATE evidence_access_grants SET expires_at = ? WHERE grant_id = ?",
            (int(time.time()) - 10, grant["grant_id"]),
        )
        db.commit()

    expired = grants.list_expired()
    assert any(item["grant_id"] == grant["grant_id"] for item in expired)
