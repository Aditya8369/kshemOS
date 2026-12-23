import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import officer_availability
from app.services.jwt_auth_ratelimit import jwt_auth_service


ADMIN_TOKEN = jwt_auth_service.issue_token(
    subject="availability-test-admin",
    role="admin",
)

OFFICER_TOKEN = jwt_auth_service.issue_token(
    subject="availability-test-officer",
    role="officer",
)

ADMIN_HEADERS = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
OFFICER_HEADERS = {"Authorization": f"Bearer {OFFICER_TOKEN}"}


@pytest.fixture
def client():
    officer_availability.reset()

    with TestClient(app) as test_client:
        yield test_client

    officer_availability.reset()


def test_admin_can_register_officer(client):
    response = client.post(
        "/api/officer/availability",
        json={"officer_id": "OFF-101"},
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["officer_id"] == "OFF-101"
    assert response.json()["status"] == "Available"


def test_admin_can_update_availability(client):
    officer_availability.register_officer("OFF-102")

    response = client.put(
        "/api/officer/availability/OFF-102",
        json={"status": "Busy"},
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "Busy"


@pytest.mark.parametrize(
    "status",
    ["Available", "Busy", "Unavailable"],
)
def test_all_supported_statuses_are_valid(client, status):
    officer_availability.register_officer("OFF-103")

    response = client.put(
        "/api/officer/availability/OFF-103",
        json={"status": status},
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["status"] == status


def test_invalid_status_is_rejected(client):
    officer_availability.register_officer("OFF-104")

    response = client.put(
        "/api/officer/availability/OFF-104",
        json={"status": "On Leave"},
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 422


def test_missing_officer_returns_404(client):
    response = client.put(
        "/api/officer/availability/UNKNOWN",
        json={"status": "Busy"},
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 404


def test_unauthorized_officer_cannot_update_status(client):
    officer_availability.register_officer("OFF-105")

    response = client.put(
        "/api/officer/availability/OFF-105",
        json={"status": "Unavailable"},
        headers=OFFICER_HEADERS,
    )

    assert response.status_code == 403


def test_officer_can_view_availability(client):
    officer_availability.register_officer("OFF-106", "Busy")

    response = client.get(
        "/api/officer/availability/OFF-106",
        headers=OFFICER_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "Busy"


def test_availability_persists_between_reads(client):
    officer_availability.register_officer("OFF-107", "Available")

    client.put(
        "/api/officer/availability/OFF-107",
        json={"status": "Unavailable"},
        headers=ADMIN_HEADERS,
    )

    response = client.get(
        "/api/officer/availability/OFF-107",
        headers=ADMIN_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "Unavailable"
