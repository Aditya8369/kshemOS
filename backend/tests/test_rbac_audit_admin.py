"""Positive and negative RBAC and audit trail tests for emergency_killswitch and policy_admin."""

from __future__ import annotations

import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.emergency_killswitch import router as killswitch_router
from app.routers.policy_admin import router as policy_admin_router
from app.services import audit

ADMIN_TOKEN = "rBaC_AdMiN_ToKeN_2026_AbCdEfGhIj"
OFFICER_TOKEN = "rBaC_OfFiCeR_ToKeN_2026_XyZ12345"
RESPONDER_TOKEN = "rBaC_ReSpOnDeR_ToKeN_2026_MnOpQr"


@pytest.fixture(autouse=True)
def _rbac_auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps({
            ADMIN_TOKEN: {"subject": "ADMIN-939", "role": "admin", "jurisdictions": []},
            OFFICER_TOKEN: {"subject": "OFF-939", "role": "officer", "jurisdictions": []},
            RESPONDER_TOKEN: {"subject": "RESP-939", "role": "responder", "jurisdictions": []},
        }),
    )
    monkeypatch.delenv("KSHEMOS_API_TOKENS", raising=False)


def test_emergency_killswitch_rbac_and_audit_emission(monkeypatch):
    recorded_events: list[dict] = []
    monkeypatch.setattr(audit, "record_event", lambda **kwargs: recorded_events.append(kwargs))

    app = FastAPI()
    app.include_router(killswitch_router)
    client = TestClient(app)

    admin_headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
    officer_headers = {"Authorization": f"Bearer {OFFICER_TOKEN}"}
    resp_headers = {"Authorization": f"Bearer {RESPONDER_TOKEN}"}

    # Unauthenticated -> 401
    assert client.post("/api/emergency-killswitch/reset").status_code == 401
    assert client.post(
        "/api/emergency-killswitch/guard/SW-939/activate",
        json={"reason": "test activation"},
    ).status_code == 401

    # Insufficient role (responder) -> 403, no audit event
    assert client.post("/api/emergency-killswitch/reset", headers=resp_headers).status_code == 403
    assert client.post(
        "/api/emergency-killswitch/guard/SW-939/activate",
        json={"reason": "test activation"},
        headers=resp_headers,
    ).status_code == 403
    assert not any(e.get("outcome") == "success" for e in recorded_events)

    # Officer cannot reset receipts (admin-only) -> 403
    assert client.post("/api/emergency-killswitch/reset", headers=officer_headers).status_code == 403

    # Officer can activate killswitch -> 200 + audit event
    act = client.post(
        "/api/emergency-killswitch/guard/SW-939/activate",
        json={"reason": "suspected mule ring"},
        headers=officer_headers,
    )
    assert act.status_code == 200
    assert any(e["action"] == "emergency_killswitch.activate" and e["outcome"] == "success" for e in recorded_events)

    # Admin can reset receipts -> 200 + audit event
    rst = client.post("/api/emergency-killswitch/reset", headers=admin_headers)
    assert rst.status_code == 200
    assert any(e["action"] == "emergency_killswitch.reset" and e["outcome"] == "success" for e in recorded_events)


def test_policy_admin_rbac_and_audit_emission(monkeypatch):
    recorded_events: list[dict] = []
    monkeypatch.setattr(audit, "record_event", lambda **kwargs: recorded_events.append(kwargs))

    app = FastAPI()
    app.include_router(policy_admin_router)
    client = TestClient(app)

    admin_headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
    officer_headers = {"Authorization": f"Bearer {OFFICER_TOKEN}"}

    # Unauthenticated -> 401
    assert client.post("/api/security/policies/reload").status_code == 401

    # Non-admin (officer) -> 403 + denied audit event
    r_denied = client.post("/api/security/policies/reload", headers=officer_headers)
    assert r_denied.status_code == 403
    assert any(e["action"] == "policy.administration" and e["outcome"] == "denied" for e in recorded_events)

    # Admin -> 200 + success audit event
    r_ok = client.post("/api/security/policies/reload", headers=admin_headers)
    assert r_ok.status_code == 200
    assert any(e["action"] == "policy.reload" and e["outcome"] == "success" for e in recorded_events)
