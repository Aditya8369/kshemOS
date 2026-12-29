"""Tests for Multimedia Manipulation & Context Verification Engine."""

from __future__ import annotations

import io
import json
import wave

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import multimedia_verification as mv_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.multimedia_verification_service import (
    reset_multimedia_store,
    validate_media_signature,
)

USER_A_TOKEN = "mmedia-user-a-token-0123456789abcdef"
USER_B_TOKEN = "mmedia-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_multimedia_store()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "mm-user-a", "role": "officer", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "mm-user-b", "role": "officer", "jurisdictions": ["*"]},
            }
        ),
    )
    mv_router.mv_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield
    reset_multimedia_store()


@pytest.fixture
def client():
    return TestClient(app)


def _make_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


def test_signature_validation_rejects_bad_ext_empty_and_spoofed_header():
    with pytest.raises(ValueError):
        validate_media_signature("payload.exe", b"MZ...")
    with pytest.raises(ValueError):
        validate_media_signature("empty.png", b"")
    with pytest.raises(ValueError):
        validate_media_signature("fake.jpg", b"not-a-jpeg")
    safe, mtype, mime = validate_media_signature("clip.wav", _make_wav_bytes())
    assert safe == "clip.wav"
    assert mtype == "audio"
    assert mime == "audio/wav"


def test_upload_analyze_context_report_and_isolation(client):
    assert client.get("/api/multimedia-verification/history").status_code == 401
    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {USER_B_TOKEN}"}

    up = client.post(
        "/api/multimedia-verification/upload",
        data={"incident_id": "INC-101"},
        files={"file": ("evidence.wav", _make_wav_bytes(), "audio/wav")},
        headers=headers_a,
    )
    assert up.status_code == 201
    eid = up.json()["evidence_id"]
    assert up.json()["vault_artifact_id"]
    assert len(up.json()["sha256"]) == 64

    an = client.post(
        f"/api/multimedia-verification/{eid}/analyze",
        json={"incident_timestamp": "2026-12-28T10:00:00Z"},
        headers=headers_a,
    )
    assert an.status_code == 200
    assert an.json()["status"] == "completed"
    assert an.json()["metadata"]["sample_rate"] == 8000
    # Missing timestamp metadata is NOT penalized
    assert an.json()["risk_assessment"]["risk_level"] == "Low"

    rep = client.get(f"/api/multimedia-verification/{eid}/report", headers=headers_a)
    assert rep.status_code == 200
    assert rep.json()["sha256"] == up.json()["sha256"]

    # Isolation
    assert client.get(f"/api/multimedia-verification/{eid}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/multimedia-verification/{eid}", headers=headers_b).status_code == 404

    assert client.delete(f"/api/multimedia-verification/{eid}", headers=headers_a).status_code == 200
