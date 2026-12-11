"""
HTTP route coverage for /api/spatial/* and /api/analytics/* (issue #340).

Both routers existed complete but were never registered in main.py, so
every frontend spatial/analytics call returned 404 and the UI silently
fell back to locally seeded data.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_spatial_heatmap_route(client):
    """GET /api/spatial/heatmap returns the threat heatmap payload."""
    response = client.get("/api/spatial/heatmap")
    assert response.status_code == 200
    data = response.json()
    assert "financial_pois" in data


def test_spatial_micro_advisory_get_route(client):
    """GET /api/spatial/micro-advisory?lat&lng matches the frontend call."""
    response = client.get(
        "/api/spatial/micro-advisory", params={"lat": 28.6139, "lng": 77.2090}
    )
    assert response.status_code == 200
    data = response.json()
    assert "proximity_meters" in data
    assert "localized_risk_score" in data
    assert "safety_guidance" in data


def test_spatial_incident_ingest_route(client):
    """POST /api/spatial/incidents accepts a spatial incident (201)."""
    response = client.post(
        "/api/spatial/incidents",
        json={
            "region": "Delhi",
            "typology": "digital_arrest",
            "lat": 28.6139,
            "lng": 77.2090,
            "loss_inr": 175000,
        },
    )
    assert response.status_code == 201


def test_spatial_clusters_route(client):
    """GET /api/spatial/clusters returns a list of threat clusters."""
    response = client.get("/api/spatial/clusters")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_analytics_heatmap_and_telemetry_routes(client):
    """Panel endpoints: GET /api/analytics/heatmap + POST /telemetry."""
    heatmap = client.get("/api/analytics/heatmap", params={"window_hours": 6})
    assert heatmap.status_code == 200

    telemetry = client.post(
        "/api/analytics/telemetry",
        json={"region": "Delhi", "typology": "digital_arrest", "loss_inr": 175000},
    )
    assert telemetry.status_code == 200
    assert telemetry.json()["recorded"] is True
