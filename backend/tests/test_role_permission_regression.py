"""Reusable role-permission regression matrix (issue #1313)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

OFFICER = "regression-officer-token-123456789"
SUPERVISOR = "regression-supervisor-token-123456789"
ANALYST = "regression-analyst-token-123456789"

ROLE_PERMISSION_MATRIX = [
    ("officer", OFFICER, "GET", "/api/advisory-subscriptions/subscribers", 200),
    ("supervisor", SUPERVISOR, "GET", "/api/advisory-subscriptions/subscribers", 200),
    ("analyst", ANALYST, "GET", "/api/advisory-subscriptions/subscribers", 200),
    ("officer", OFFICER, "POST", "/api/advisory-subscriptions/dispatch/REGRESSION-NOPE", 403),
    ("supervisor", SUPERVISOR, "POST", "/api/advisory-subscriptions/dispatch/REGRESSION-NOPE", 404),
    ("analyst", ANALYST, "POST", "/api/advisory-subscriptions/dispatch/REGRESSION-NOPE", 403),
]


@pytest.fixture(autouse=True)
def auth_env(monkeypatch):
    import json

    tokens = {
        OFFICER: {"subject": "regression-officer", "role": "officer", "jurisdictions": ["*"]},
        SUPERVISOR: {"subject": "regression-supervisor", "role": "supervisor", "jurisdictions": ["*"]},
        ANALYST: {"subject": "regression-analyst", "role": "analyst", "jurisdictions": ["*"]},
    }
    monkeypatch.setenv("KSHEMOS_ACCESS_TOKENS", json.dumps(tokens))


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize(
    "role,token,method,path,expected_status",
    ROLE_PERMISSION_MATRIX,
    ids=[f"{row[0]}-{row[2]}-{row[3].split('/')[-1]}" for row in ROLE_PERMISSION_MATRIX],
)
def test_role_permission_matrix(client, role, token, method, path, expected_status):
    request = getattr(client, method.lower())
    response = request(path, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == expected_status, (
        f"Permission regression: role={role}, endpoint={method} {path}, "
        f"expected={expected_status}, actual={response.status_code}"
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer invalid-regression-token"},
    ],
    ids=["missing-authentication", "invalid-authentication"],
)
def test_protected_endpoint_rejects_missing_or_invalid_auth(client, headers):
    response = client.get(
        "/api/advisory-subscriptions/subscribers",
        headers=headers,
    )
    assert response.status_code == 401, (
        f"Expected unauthorized response, received {response.status_code}"
    )
