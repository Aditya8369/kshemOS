"""Unit and API tests for smishing URL SSRF guard & homograph detector (#1106)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import smishing_guard
from app.services.smishing_url_guard import analyze_smishing_url


def test_blocks_ssrf_and_detects_homographs_and_loops():
    ssrf = analyze_smishing_url("http://127.0.0.1/admin")
    assert ssrf["ssrf_blocked"] is True
    assert ssrf["risk_score"] == 100

    meta = analyze_smishing_url("https://bit.ly/x", redirect_chain=["http://169.254.169.254/latest/meta-data"])
    assert meta["ssrf_blocked"] is True

    homo = analyze_smishing_url("https://xn--sb-oqa.xyz/login")
    assert "idn_homograph_or_punycode" in homo["flags"]
    assert "suspicious_tld" in homo["flags"]

    loop = analyze_smishing_url("https://a.example", redirect_chain=["https://b.example", "https://a.example"])
    assert "redirect_loop" in loop["flags"]


def test_smishing_analyze_url_endpoint():
    test_app = FastAPI()
    test_app.include_router(smishing_guard.router)
    client = TestClient(test_app)

    resp = client.post("/api/smishing/analyze-url", json={"url": "http://10.0.0.1/secret"})
    assert resp.status_code == 200
    assert resp.json()["ssrf_blocked"] is True
