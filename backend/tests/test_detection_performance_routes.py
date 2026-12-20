import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.detection_performance import detection_monitor

ADMIN = "detection-admin-token-0123456789"
OFFICER = "detection-officer-token-0123456789"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"admin-481","role":"admin"},'
        '"%s":{"subject":"officer-481","role":"officer"}}'
        % (ADMIN, OFFICER),
    )
    detection_monitor.reset()
    yield TestClient(app)
    detection_monitor.reset()


def test_metrics_require_authentication(client):
    response = client.get("/api/admin/detection-performance/metrics")
    assert response.status_code == 401


def test_metrics_reject_non_admin(client):
    response = client.get(
        "/api/admin/detection-performance/metrics",
        headers={"Authorization": f"Bearer {OFFICER}"},
    )
    assert response.status_code == 403


def test_admin_can_read_metrics(client):
    detection_monitor.record("threat_pipeline", 120)

    response = client.get(
        "/api/admin/detection-performance/metrics",
        headers={"Authorization": f"Bearer {ADMIN}"},
    )

    assert response.status_code == 200
    assert response.json()["metrics"][0]["module"] == "threat_pipeline"


def test_admin_can_update_thresholds(client):
    response = client.patch(
        "/api/admin/detection-performance/thresholds",
        headers={"Authorization": f"Bearer {ADMIN}"},
        json={"latency_threshold_ms": 750},
    )

    assert response.status_code == 200
    assert response.json()["latency_threshold_ms"] == 750


def test_admin_can_acknowledge_alert(client):
    detection_monitor.configure(latency_threshold_ms=100)
    detection_monitor.record("threat_pipeline", 500)
    alert = detection_monitor.list_alerts()[0]

    response = client.post(
        f"/api/admin/detection-performance/alerts/{alert['id']}/acknowledge",
        headers={"Authorization": f"Bearer {ADMIN}"},
    )

    assert response.status_code == 200
    assert response.json()["alert"]["status"] == "acknowledged"
