"""Unit and API tests for API key grace-period enforcement & unused-key sweeper (#1009)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import api_key_inventory
from app.services.api_key_inventory import ApiKeyInventoryService


def test_grace_period_rotation_and_sweeper(tmp_path):
    svc = ApiKeyInventoryService(database_url=f"sqlite:///{tmp_path / 'keys.db'}")
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    created = svc.create_key(
        tenant_id="tenant-a",
        owner="ops",
        purpose="ingest incidents",
        scopes=["incidents:read"],
        ttl_days=30,
    )
    old_id = created["key"]["key_id"]
    old_secret = created["secret_once"]

    rotated = svc.rotate_key(
        key_id=old_id,
        tenant_id="tenant-a",
        actor_id="admin-1",
        grace_seconds=600,
        ttl_days=30,
        now=t0,
    )
    new_secret = rotated["secret_once"]

    # Valid inside grace window
    assert svc.validate_key(raw_secret=old_secret, required_scope="incidents:read", now=t0 + timedelta(seconds=300))
    # Invalid after grace expiry
    with pytest.raises(PermissionError, match="expired"):
        svc.validate_key(raw_secret=old_secret, required_scope="incidents:read", now=t0 + timedelta(seconds=601))

    # Sweeper revokes grace-expired predecessor, keeps recently used successor active
    svc.validate_key(raw_secret=new_secret, required_scope="incidents:read", now=t0 + timedelta(seconds=500))
    sweep1 = svc.sweep_expired_and_unused_keys(
        tenant_id="tenant-a",
        unused_ttl_days=10,
        now=t0 + timedelta(seconds=601),
    )
    assert old_id in sweep1["revoked_grace_expired"]
    assert rotated["key"]["key_id"] not in sweep1["revoked_unused"]

    # Sweeper revokes successor once unused past TTL
    sweep2 = svc.sweep_expired_and_unused_keys(
        tenant_id="tenant-a",
        unused_ttl_days=10,
        now=t0 + timedelta(days=12),
    )
    assert rotated["key"]["key_id"] in sweep2["revoked_unused"]
    events = svc.list_audit_events(tenant_id="tenant-a")
    actions = {e["action"] for e in events}
    assert "sweep_grace_expired" in actions
    assert "sweep_unused" in actions


def test_api_key_sweep_endpoint(tmp_path, monkeypatch):
    svc = ApiKeyInventoryService(database_url=f"sqlite:///{tmp_path / 'keys_api.db'}")
    monkeypatch.setattr(api_key_inventory, "api_key_inventory_service", svc)

    test_app = FastAPI()
    test_app.include_router(api_key_inventory.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/keys/inventory/sweep",
        json={"unused_ttl_days": 30},
        headers={"X-Tenant-Id": "t1", "X-Actor-Id": "admin"},
    )
    assert resp.status_code == 200
    assert resp.json()["total_revoked"] == 0
