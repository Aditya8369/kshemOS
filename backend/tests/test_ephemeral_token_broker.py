"""Unit and API tests for short-lived ephemeral token minting & JTI revocation (#1116)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import credential_broker as cb_router
from app.services.credential_broker import EphemeralTokenBroker
from app.services.jwt_auth_ratelimit import jwt_auth_service


def test_ephemeral_token_ttl_scope_expiry_and_revocation():
    broker = EphemeralTokenBroker(signing_key="test-key", max_ttl_seconds=300)
    with pytest.raises(ValueError):
        broker.mint(subject="s1", allowed_scopes=["r"], requested_scopes=["r"], ttl_seconds=600)
    with pytest.raises(PermissionError):
        broker.mint(subject="s1", allowed_scopes=["r"], requested_scopes=["w"], ttl_seconds=60)

    minted = broker.mint(subject="s1", allowed_scopes=["r", "w"], requested_scopes=["r"], ttl_seconds=60, now_ts=1000)
    assert broker.verify(minted["token"], now_ts=1030)["sub"] == "s1"
    with pytest.raises(PermissionError, match="expired"):
        broker.verify(minted["token"], now_ts=1060)

    broker.revoke(minted["jti"], actor="admin")
    with pytest.raises(PermissionError, match="revoked"):
        broker.verify(minted["token"], now_ts=1010)


def test_ephemeral_token_api_endpoints(monkeypatch):
    broker = EphemeralTokenBroker(signing_key="api-test-key", max_ttl_seconds=300)
    monkeypatch.setattr(cb_router, "ephemeral_token_broker", broker)

    test_app = FastAPI()
    test_app.include_router(cb_router.router)
    jwt = jwt_auth_service.issue_token(subject="svc-1", role="officer")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {jwt}"})

    minted = client.post(
        "/api/v1/integration-credentials/tokens/mint",
        json={"requested_scopes": ["incidents:read"], "ttl_seconds": 120},
    )
    assert minted.status_code == 201
    token = minted.json()["token"]
    jti = minted.json()["jti"]

    assert client.post("/api/v1/integration-credentials/tokens/verify", json={"token": token}).status_code == 200
    assert client.post(f"/api/v1/integration-credentials/tokens/{jti}/revoke").status_code == 200
    assert client.post("/api/v1/integration-credentials/tokens/verify", json={"token": token}).status_code == 401
