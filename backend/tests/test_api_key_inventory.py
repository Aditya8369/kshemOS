import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.api_key_inventory import ApiKeyInventoryService


def test_api_key_creation_scope_and_revocation():
    svc = ApiKeyInventoryService()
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
