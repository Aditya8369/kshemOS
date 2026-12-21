from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture
def client():
    app.dependency_overrides.pop(get_current_principal, None)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_principal, None)


def test_rule_bundle_endpoint_requires_authentication(client):
    response = client.post(
        "/api/rules/bundles",
        json={
            "version": "security-test-unauthenticated",
            "weights": {"test": 1},
            "threshold": 1,
        },
    )
    assert response.status_code == 401


def test_responder_cannot_create_rule_bundle(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="responder-test",
        role="responder",
    )

    response = client.post(
        "/api/rules/bundles",
        json={
            "version": "security-test-responder",
            "weights": {"test": 1},
            "threshold": 1,
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Access forbidden"


def test_commander_can_create_rule_bundle(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="commander-test",
        role="commander",
    )

    response = client.post(
        "/api/rules/bundles",
        json={
            "version": "security-test-commander",
            "weights": {"test": 1},
            "threshold": 1,
        },
    )

    assert response.status_code == 200
    assert response.json()["version"] == "security-test-commander"


def test_export_actor_comes_from_authenticated_principal(client, monkeypatch):
    from app.routers import export_redaction

    principal = Principal(
        subject="trusted-commander",
        role="commander",
    )
    app.dependency_overrides[get_current_principal] = lambda: principal

    captured = {}

    def fake_preflight_authorized(*, principal, **kwargs):
        captured["subject"] = principal.subject
        return {"actor": principal.subject}

    monkeypatch.setattr(
        export_redaction.export_redaction_service,
        "preflight_authorized",
        fake_preflight_authorized,
    )

    response = client.post(
        "/api/evidence/export-redaction/preflight",
        headers={"X-Actor-ID": "forged-admin"},
        json={
            "profile_id": "inter_agency_brief",
            "file_format": "pdf",
            "metadata": {},
        },
    )

    assert response.status_code == 200
    assert captured["subject"] == "trusted-commander"
    assert response.json()["actor"] == "trusted-commander"


def test_export_endpoint_requires_authentication(client):
    response = client.post(
        "/api/evidence/export-redaction/preflight",
        json={
            "profile_id": "inter_agency_brief",
            "file_format": "pdf",
            "metadata": {},
        },
    )
    assert response.status_code == 401
def test_policy_reload_requires_authentication(client):
    response = client.post("/api/security/policies/reload")
    assert response.status_code == 401


def test_non_admin_cannot_reload_policy(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="commander-test",
        role="commander",
    )

    response = client.post("/api/security/policies/reload")

    assert response.status_code == 403
    assert response.json()["detail"] == "Access forbidden"


def test_admin_can_read_policy_coverage(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    response = client.get("/api/security/policies/coverage")

    assert response.status_code == 200
    data = response.json()
    assert data["total_operations"] == 8
    assert data["covered_operations"] == 8
    assert data["uncovered_operations"] == 0


def test_non_admin_cannot_read_policy_coverage(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="responder-test",
        role="responder",
    )

    response = client.get("/api/security/policies/coverage")

    assert response.status_code == 403


def test_admin_can_reload_policy(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    response = client.post("/api/security/policies/reload")

    assert response.status_code == 200
    assert response.json()["status"] == "reloaded"
def test_non_admin_cannot_rollback_policy(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="responder-test",
        role="responder",
    )

    response = client.post("/api/security/policies/rollback")

    assert response.status_code == 403
    assert response.json()["detail"] == "Access forbidden"


def test_admin_rollback_without_previous_policy_returns_conflict(
    client, monkeypatch
):
    from app.services.policy_engine import policy_engine

    monkeypatch.setattr(policy_engine, "previous", None)

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    response = client.post("/api/security/policies/rollback")

    assert response.status_code == 409
    assert response.json()["detail"] == "Policy rollback is unavailable"


def test_admin_can_rollback_after_reload(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    reload_response = client.post("/api/security/policies/reload")
    assert reload_response.status_code == 200

    rollback_response = client.post("/api/security/policies/rollback")

    assert rollback_response.status_code == 200
    assert rollback_response.json()["status"] == "rolled_back"
    assert rollback_response.json()["policy_version"]


def test_policy_reload_records_audit_event(client, monkeypatch):
    from app.services import audit

    captured = []
    monkeypatch.setattr(
        audit,
        "record_event",
        lambda **kwargs: captured.append(kwargs) or {},
    )

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="audit-admin",
        role="admin",
    )

    response = client.post("/api/security/policies/reload")

    assert response.status_code == 200
    assert any(
        event["action"] == "policy.reload"
        and event["actor_id"] == "audit-admin"
        and event["outcome"] == "success"
        for event in captured
    )

def test_policy_trace_endpoint_requires_admin(client, monkeypatch):
    from app.services.policy_engine import policy_engine

    monkeypatch.setattr(
        policy_engine,
        "get_trace",
        lambda evaluation_id: {"evaluation_id": evaluation_id},
    )

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="commander-test",
        role="commander",
    )

    response = client.get("/api/security/policies/traces/test-evaluation")

    assert response.status_code == 403


def test_admin_can_read_policy_trace(client, monkeypatch):
    from app.services.policy_engine import policy_engine

    expected = {
        "evaluation_id": "test-evaluation",
        "policy_version": "test-1",
        "decision": "deny",
        "reason_code": "role_not_allowed",
        "rules_evaluated": [],
    }

    monkeypatch.setattr(
        policy_engine,
        "get_trace",
        lambda evaluation_id: expected if evaluation_id == "test-evaluation" else None,
    )

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    response = client.get(
        "/api/security/policies/traces/test-evaluation"
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_missing_policy_trace_returns_404(client, monkeypatch):
    from app.services.policy_engine import policy_engine

    monkeypatch.setattr(policy_engine, "get_trace", lambda evaluation_id: None)

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="admin-test",
        role="admin",
    )

    response = client.get("/api/security/policies/traces/unknown")

    assert response.status_code == 404
