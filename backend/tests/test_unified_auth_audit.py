"""Tests for unified fail-closed auth, verified JWT exchange, and principal-attributed HTTP audit."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import audit, audit_ledger_db
from app.services.auth_store import PersistentAuthStore
from app.services.jwt_auth_ratelimit import (
    AuthConfigError,
    AuthTokenError,
    JTIRevocationStore,
    JWTAuthService,
    KeyRing,
    SlidingWindowRateLimiter,
    jwt_auth_service,
    rate_limiter,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch, tmp_path):
    audit.reset()
    audit_db = tmp_path / "http_audit.db"
    monkeypatch.setenv("KSHEMOS_AUDIT_DB", str(audit_db))
    audit_ledger_db.reset_persistent_audit_ledger(audit_db)
    rate_limiter.reset()
    jwt_auth_service.revocation_store.reset()
    yield
    audit.reset()
    rate_limiter.reset()
    jwt_auth_service.revocation_store.reset()


def test_unauthenticated_token_minting_and_revocation_blocked(monkeypatch):
    monkeypatch.delenv("KSHEMOS_AUTH_BOOTSTRAP_SECRET", raising=False)
    res = client.post(
        "/api/auth/token",
        json={"subject": "evil", "role": "admin", "jurisdictions": ["*"]},
    )
    assert res.status_code == 401

    rev = client.post("/api/auth/revoke", json={"jti": "jti-1", "expires_at": time.time() + 60})
    assert rev.status_code == 401


def test_keyring_strict_mode_fails_closed_on_default_secret(monkeypatch):
    monkeypatch.setenv("KSHEMOS_STRICT_AUTH_CONFIG", "1")
    monkeypatch.delenv("KSHEMOS_ALLOW_DEV_SECRET", raising=False)
    monkeypatch.delenv("KSHEMOS_JWT_SECRET", raising=False)
    monkeypatch.delenv("KSHEMOS_JWT_KEYS", raising=False)

    with pytest.raises(AuthConfigError):
        KeyRing.from_env()

    monkeypatch.setenv("KSHEMOS_JWT_SECRET", "super-secure-production-secret-32chars")
    ring = KeyRing.from_env()
    assert ring.is_dev_fallback() is False
    ring.enforce_configured()


def test_signed_bootstrap_exchange_and_scope_non_escalation(monkeypatch):
    bootstrap_secret = "bootstrap-hmac-secret-value-123456"
    monkeypatch.setenv("KSHEMOS_AUTH_BOOTSTRAP_SECRET", bootstrap_secret)
    ts = str(int(time.time()))
    canonical = f"{ts}:OFF-PUNE-1:officer".encode("utf-8")
    sig = hmac.new(bootstrap_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

    res = client.post(
        "/api/auth/token",
        json={
            "subject": "OFF-PUNE-1",
            "role": "officer",
            "jurisdictions": ["West Zone"],
            "case_ids": ["CASE-101"],
        },
        headers={"X-Bootstrap-Timestamp": ts, "X-Bootstrap-Signature": sig},
    )
    assert res.status_code == 200
    officer_jwt = res.json()["access_token"]

    # Non-privileged officer cannot mint admin or escalate to another jurisdiction/case
    esc = client.post(
        "/api/auth/token",
        json={"subject": "OFF-PUNE-1", "role": "admin", "jurisdictions": ["North Zone"]},
        headers={"Authorization": f"Bearer {officer_jwt}"},
    )
    assert esc.status_code == 403

    scope_esc = client.post(
        "/api/auth/token",
        json={"subject": "OFF-PUNE-1", "role": "officer", "jurisdictions": ["North Zone"]},
        headers={"Authorization": f"Bearer {officer_jwt}"},
    )
    assert scope_esc.status_code == 403


def test_persistent_revocation_and_rate_limit_across_instances(tmp_path):
    db_file = tmp_path / "auth_state.db"
    store1 = PersistentAuthStore(db_file)
    svc1 = JWTAuthService(
        key_ring=KeyRing(initial_kid="k1", initial_secret="unit-test-secret-0123456789abcdef"),
        revocation_store=JTIRevocationStore(store=store1),
    )
    token = svc1.issue_token(subject="off-9", role="officer", ttl_seconds=120, now=5000)
    claims = svc1.verify_token(token, now=5010)
    svc1.revocation_store.revoke(claims["jti"], expires_at=claims["exp"], now=5015, revoked_by="admin")

    # Simulate another worker / process opening the same DB
    store2 = PersistentAuthStore(db_file)
    svc2 = JWTAuthService(
        key_ring=KeyRing(initial_kid="k1", initial_secret="unit-test-secret-0123456789abcdef"),
        revocation_store=JTIRevocationStore(store=store2),
    )
    with pytest.raises(AuthTokenError, match="revoked"):
        svc2.verify_token(token, now=5020)

    rl1 = SlidingWindowRateLimiter(max_requests=2, window_seconds=30.0, store=store1)
    rl2 = SlidingWindowRateLimiter(max_requests=2, window_seconds=30.0, store=store2)
    assert rl1.check("sub:alpha", now=100.0)[0] is True
    assert rl2.check("sub:alpha", now=101.0)[0] is True
    allowed, remaining, retry_after = rl2.check("sub:alpha", now=102.0)
    assert allowed is False
    assert remaining == 0
    assert retry_after >= 1


def test_triage_graph_occ_and_sensitive_routers_block_spoofed_headers(monkeypatch):
    # Ensure spoofed X-User-Role cannot override triage severity
    spoof = client.patch(
        "/api/triage/INC-404/override",
        json={"new_severity": "low", "officer_id": "fake", "reason": "spoof"},
        headers={"X-User-Role": "admin"},
    )
    assert spoof.status_code == 401

    for method, path in [
        ("GET", "/api/graph-occ/snapshot?role=admin"),
        ("POST", "/api/sla/evaluate"),
        ("GET", "/api/cfcfrms/dlq"),
        ("GET", "/api/audit-ledger/checkpoints"),
        ("GET", "/api/evidence-vault/ART-1/verify"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"Expected 401 for {method} {path}, got {resp.status_code}"

    # Verify authenticated officer cannot override triage (403) while supervisor can (200)
    off_jwt = jwt_auth_service.issue_token(subject="OFF-1", role="officer", jurisdictions=["Central Zone"])
    sup_jwt = jwt_auth_service.issue_token(subject="SUP-1", role="supervisor", jurisdictions=["Central Zone"])

    scored = client.post(
        "/api/triage/score",
        json={
            "incident_id": "INC-TRIAGE-1",
            "factors": {
                "incident_type": "digital_arrest",
                "caller_claims_authority": True,
                "financial_loss_imminent": True,
                "urgency_level": "critical",
            },
        },
        headers={"Authorization": f"Bearer {off_jwt}"},
    )
    assert scored.status_code == 200

    forbidden = client.patch(
        "/api/triage/INC-TRIAGE-1/override",
        json={"new_severity": "high", "officer_id": "spoof", "reason": "override attempt"},
        headers={"Authorization": f"Bearer {off_jwt}"},
    )
    assert forbidden.status_code == 403

    allowed = client.patch(
        "/api/triage/INC-TRIAGE-1/override",
        json={"new_severity": "high", "officer_id": "ignored", "reason": "verified supervisor"},
        headers={"Authorization": f"Bearer {sup_jwt}"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["history"][-1]["updated_by"] == "SUP-1"


def test_http_audit_middleware_records_verified_principal_to_persistent_ledger():
    sup_jwt = jwt_auth_service.issue_token(subject="SUP-AUDIT-77", role="supervisor", jurisdictions=["Central Zone"])

    def hit(i: int):
        return client.post(
            "/api/sla/incidents",
            json={"incident_id": f"INC-AUD-{i}", "severity": "P1", "assigned_officer": "OFF-1"},
            headers={"Authorization": f"Bearer {sup_jwt}", "X-Request-ID": f"req-{i}"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(hit, range(6)))

    assert all(r.status_code == 200 for r in responses)
    assert all(r.headers.get("X-Request-ID") == f"req-{i}" for i, r in enumerate(responses))

    mem_events = audit.list_events(actor_id="SUP-AUDIT-77", action="HTTP_POST")["items"]
    assert len(mem_events) == 6
    assert all(ev["actor_role"] == "supervisor" for ev in mem_events)
    assert all(ev["metadata"].get("auth_method") == "jwt" for ev in mem_events)

    chain = audit_ledger_db.persistent_audit_ledger.verify_chain()
    assert chain["valid"] is True
    assert chain["checked_count"] == 6
