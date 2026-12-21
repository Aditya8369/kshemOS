from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.api_key_inventory import ApiKeyInventoryService


def test_api_key_creation_scope_and_revocation(tmp_path):
    svc = ApiKeyInventoryService(database_url=f"sqlite:///{tmp_path / 'keys1.db'}")
    created = svc.create_key(
        tenant_id="t1",
        owner="svc-gateway",
        purpose="Read advisories",
        scopes=["advisories:read"],
        ttl_days=30,
    )
    secret = created["secret_once"]
    key_id = created["key"]["key_id"]
    assert "key_hash" not in created["key"]
    assert svc.validate_key(raw_secret=secret, required_scope="advisories:read")["key_id"] == key_id
    with pytest.raises(PermissionError):
        svc.validate_key(raw_secret=secret, required_scope="takedown:submit")
    svc.revoke_key(key_id=key_id, tenant_id="t1", actor_id="admin-1")
    with pytest.raises(PermissionError):
        svc.validate_key(raw_secret=secret, required_scope="advisories:read")


def test_dual_key_rotation_grace_window_and_restart_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'keys_rotate.db'}"
    t0 = datetime.now(timezone.utc)
    svc1 = ApiKeyInventoryService(database_url=db_url)
    created = svc1.create_key(
        tenant_id="t-alpha",
        owner="ingest-bot",
        purpose="Telemetry ingest",
        scopes=["telemetry:write"],
        ttl_days=10,
    )
    old_secret = created["secret_once"]
    old_id = created["key"]["key_id"]

    rotated = svc1.rotate_key(key_id=old_id, tenant_id="t-alpha", actor_id="secops", grace_seconds=60, now=t0)
    new_secret = rotated["secret_once"]
    new_id = rotated["key"]["key_id"]

    # Restart simulation with fresh service instance.
    svc2 = ApiKeyInventoryService(database_url=db_url)
    assert svc2.validate_key(raw_secret=old_secret, required_scope="telemetry:write", tenant_id="t-alpha", now=t0 + timedelta(seconds=30))["key_id"] == old_id
    assert svc2.validate_key(raw_secret=new_secret, required_scope="telemetry:write", tenant_id="t-alpha", now=t0 + timedelta(seconds=30))["key_id"] == new_id

    # After grace expires, old key fails closed while successor keeps working.
    with pytest.raises(PermissionError, match="expired"):
        svc2.validate_key(raw_secret=old_secret, required_scope="telemetry:write", tenant_id="t-alpha", now=t0 + timedelta(seconds=61))
    assert svc2.validate_key(raw_secret=new_secret, required_scope="telemetry:write", tenant_id="t-alpha", now=t0 + timedelta(seconds=61))["key_id"] == new_id

    # Cross-tenant access must fail closed.
    with pytest.raises(PermissionError, match="tenant"):
        svc2.validate_key(raw_secret=new_secret, required_scope="telemetry:write", tenant_id="t-beta", now=t0 + timedelta(seconds=61))

    # Emergency lineage kill revokes both generations atomically.
    revoked = svc2.revoke_lineage(key_id=new_id, tenant_id="t-alpha", actor_id="commander")
    assert {r["key_id"] for r in revoked} == {old_id, new_id}
    with pytest.raises(PermissionError, match="revoked"):
        svc2.validate_key(raw_secret=new_secret, required_scope="telemetry:write", tenant_id="t-alpha")

    audit_blob = str(svc2.list_audit_events(tenant_id="t-alpha"))
    assert old_secret not in audit_blob
    assert new_secret not in audit_blob
