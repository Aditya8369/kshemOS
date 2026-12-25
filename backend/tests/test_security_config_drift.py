import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal
from app.services import security_config_drift as drift
from app.services.policy_engine import policy_engine


@pytest.fixture
def client():
    drift.reset_state()
    app.dependency_overrides.pop(get_current_principal, None)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_principal, None)
    drift.reset_state()


def admin():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="drift-admin",
        role="admin",
    )


def test_baseline_requires_authentication(client):
    response = client.post(
        "/api/security-config/baselines",
        json={"name": "production"},
    )
    assert response.status_code == 401


def test_non_admin_cannot_create_baseline(client):
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="drift-user",
        role="responder",
    )
    response = client.post(
        "/api/security-config/baselines",
        json={"name": "production"},
    )
    assert response.status_code == 403


def test_baseline_versions_are_preserved(client):
    admin()
    first = client.post(
        "/api/security-config/baselines",
        json={"name": "production"},
    )
    second = client.post(
        "/api/security-config/baselines",
        json={"name": "production"},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["version"] == 1
    assert second.json()["version"] == 2
    assert len(client.get("/api/security-config/baselines").json()["baselines"]) == 2


def test_detects_added_removed_and_modified_settings(client, monkeypatch):
    admin()

    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {"version": "one", "rules": [{"role": "admin"}], "added": True},
    )
    baseline = client.post(
        "/api/security-config/baselines",
        json={"name": "test"},
    ).json()

    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {"version": "two", "rules": [{"role": "responder"}]},
    )
    response = client.post(
        "/api/security-config/drift/detect",
        json={"baseline_id": baseline["baseline_id"]},
    )

    assert response.status_code == 200
    changes = {item["setting"]: item["change_type"] for item in response.json()["changes"]}
    assert changes["version"] == "modified"
    assert changes["rules[0].role"] == "modified"
    assert changes["added"] == "removed"


def test_secret_values_are_never_returned(client, monkeypatch):
    admin()
    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {
            "version": "one",
            "api_token": "super-secret-value",
        },
    )
    baseline = client.post(
        "/api/security-config/baselines",
        json={"name": "secret-test"},
    ).json()

    assert "super-secret-value" not in str(baseline)
    assert "[REDACTED]" in str(baseline)

    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {
            "version": "one",
            "api_token": "different-secret-value",
        },
    )
    report = client.post(
        "/api/security-config/drift/detect",
        json={"baseline_id": baseline["baseline_id"]},
    ).json()

    assert report["has_drift"] is True
    assert "super-secret-value" not in str(report)
    assert "different-secret-value" not in str(report)
    assert "[REDACTED]" in str(report)


def test_classifies_drift_report_and_records_actor(client, monkeypatch):
    admin()
    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {"version": "one"},
    )
    baseline = client.post(
        "/api/security-config/baselines",
        json={"name": "classification-test"},
    ).json()

    monkeypatch.setattr(
        drift,
        "_current_snapshot",
        lambda: {"version": "two"},
    )
    report = client.post(
        "/api/security-config/drift/detect",
        json={"baseline_id": baseline["baseline_id"]},
    ).json()

    response = client.post(
        f"/api/security-config/drift/{report['report_id']}/classify",
        json={"classification": "approved", "note": "Reviewed change"},
    )

    assert response.status_code == 200
    assert response.json()["classification"] == "approved"
    assert response.json()["classified_by"] == "drift-admin"
    assert response.json()["classification_note"] == "Reviewed change"


def test_rejects_invalid_classification(client):
    admin()
    response = client.post(
        "/api/security-config/drift/missing/classify",
        json={"classification": "unknown"},
    )
    assert response.status_code == 422


def test_missing_baseline_returns_404(client):
    admin()
    response = client.post(
        "/api/security-config/drift/detect",
        json={"baseline_id": "missing"},
    )
    assert response.status_code == 404
from app.services import security_config_drift as drift


def test_security_health_detects_missing_policy_rules(monkeypatch):
    monkeypatch.setattr(
        drift, "_current_snapshot",
        lambda: {"version": "1", "rules": []},
    )

    result = drift.assess_security_configuration()

    assert result["status"] == "unhealthy"
    assert result["severity_summary"]["critical"] == 1
    assert "recommendation" in result["issues"][0]


def test_security_health_detects_rules_without_roles(monkeypatch):
    monkeypatch.setattr(
        drift, "_current_snapshot",
        lambda: {"version": "1", "rules": [{"resource": "cases"}]},
    )

    result = drift.assess_security_configuration()

    assert result["severity_summary"]["high"] == 1


def test_security_health_returns_healthy_for_valid_policy(monkeypatch):
    monkeypatch.setattr(
        drift, "_current_snapshot",
        lambda: {
            "version": "1",
            "rules": [{"resource": "cases", "roles": ["admin"]}],
        },
    )

    result = drift.assess_security_configuration()

    assert result["status"] == "healthy"
    assert result["issue_count"] == 0


def test_security_health_history_is_recorded(monkeypatch):
    monkeypatch.setattr(
        drift, "_current_snapshot",
        lambda: {"version": "1", "rules": []},
    )

    assessment = drift.assess_security_configuration()

    assert drift.list_security_assessments()[-1]["assessment_id"] == assessment["assessment_id"]


def test_security_health_never_exposes_secret_values(monkeypatch):
    monkeypatch.setattr(
        drift, "_current_snapshot",
        lambda: {
            "version": "1",
            "rules": [],
            "api_token": "super-secret-value",
        },
    )

    result = drift.assess_security_configuration()

    assert "super-secret-value" not in str(result)
