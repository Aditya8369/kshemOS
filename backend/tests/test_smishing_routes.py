"""
HTTP route coverage for POST /api/smishing/inspect (issue #388).

No route existed: the analysis lived as duplicated, unimported code in
routers/smishing_guard.py (no APIRouter) and services/url_forensics.py.
The endpoint now lives in the router and delegates to the service.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_smishing_inspect_route(client):
    """A lure-laden message returns the structured inspection report."""
    response = client.post(
        "/api/smishing/inspect",
        json={
            "message_text": (
                "URGENT: Your bank account will be frozen today. "
                "Verify immediately at http://sbi-secure-update.xyz/login "
                "or lose access permanently."
            )
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "risk_score" in body
    assert "risk_band" in body
    assert body["url_count"] >= 1
    assert len(body["matched_lure_keywords"]) >= 1


def test_smishing_inspect_empty_payload_400(client):
    """Empty message and URL surfaces the service ValueError as 400."""
    response = client.post("/api/smishing/inspect", json={})
    assert response.status_code == 400
