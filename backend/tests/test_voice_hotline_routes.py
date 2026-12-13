"""
HTTP route coverage for /api/voice-hotline/* (issue #382).

The router and service existed complete and unit tests passed by calling
handlers directly, but the router was never registered in main.py, so
every HTTP call 404'd. These tests go through the real ASGI app.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_languages_route(client):
    """GET /api/voice-hotline/languages lists supported Indic languages."""
    response = client.get("/api/voice-hotline/languages")
    assert response.status_code == 200
    languages = response.json()
    assert len(languages) >= 8


def test_call_and_input_flow_routes(client):
    """POST /call starts a session; POST /input advances it; sessions/stats list it."""
    started = client.post(
        "/api/voice-hotline/call",
        json={"caller_phone": "+91 98111 22222", "initial_language": "hi"},
    )
    assert started.status_code == 200
    session_id = started.json()["session_id"]
    assert session_id.startswith("HOTLINE-")

    advanced = client.post(
        "/api/voice-hotline/input",
        json={"session_id": session_id, "dtmf_digit": "2"},
    )
    assert advanced.status_code == 200

    sessions = client.get("/api/voice-hotline/sessions")
    assert sessions.status_code == 200
    assert any(s["session_id"] == session_id for s in sessions.json())

    stats = client.get("/api/voice-hotline/stats")
    assert stats.status_code == 200
    assert stats.json()["total_calls"] >= 1


def test_input_unknown_session_404(client):
    """POST /input with an unknown session surfaces the router's 404."""
    response = client.post(
        "/api/voice-hotline/input",
        json={"session_id": "HOTLINE-NON-EXISTENT", "dtmf_digit": "1"},
    )
    assert response.status_code == 404
