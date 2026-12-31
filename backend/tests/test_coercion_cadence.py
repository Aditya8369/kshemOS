"""Unit and API tests for coercion & psychological pressure cadence analyzer (#1112)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import coercion_scorer
from app.services.coercion_cadence import analyze_coercion_cadence


def test_escalating_coercion_scores_increase_monotonically():
    segments = [
        "Hello, checking on your parcel urgently.",
        "Do not disconnect and lock your room immediately.",
        "You are under digital arrest. Transfer now to safe account within 15 minutes.",
    ]
    res = analyze_coercion_cadence(segments)
    indices = [t["cumulative_coercion_index"] for t in res["timeline"]]
    assert indices == sorted(indices)
    assert indices[-1] > indices[0]
    assert res["escalation_slope"] > 0
    assert res["timeline"][2]["triggers"]


def test_benign_and_empty_transcripts():
    assert analyze_coercion_cadence([])["coercion_index"] == 0
    benign = analyze_coercion_cadence(["Hello, your appointment is confirmed for tomorrow."])
    assert benign["coercion_index"] == 0


def test_coercion_cadence_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(coercion_scorer.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/coercion-scorer/cadence",
        json={"segments": ["Do not tell anyone", "Digital arrest warrant right now"]},
    )
    assert resp.status_code == 200
    assert resp.json()["coercion_index"] >= 50
