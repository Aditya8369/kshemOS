"""Tests for session-scoped sliding-window streaming scam transcript scoring."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.scam import router as scam_router
from app.services.scam_streaming import SlidingWindowScamScorer


def test_sliding_window_overlap_dedup_and_finalization():
    scorer = SlidingWindowScamScorer()
    scorer.create_session("sess-1", window_size=6, overlap=2)

    # Chunk 1: 4 tokens (below window_size=6 -> 0 windows processed)
    r1 = scorer.submit_chunk("sess-1", "this is cbi digital")
    assert r1["processed_windows"] == 0
    assert r1["buffered_tokens"] == 4

    # Chunk 2: 4 more tokens -> total 8 tokens -> 1 window of 6, 4 remaining (step=4, overlap=2)
    r2 = scorer.submit_chunk("sess-1", "arrest warrant transfer money")
    assert r2["processed_windows"] == 1
    assert r2["buffered_tokens"] == 4
    assert r2["cumulative_risk"] > 0

    # Finalize processes remaining 4 tokens
    r3 = scorer.finalize_session("sess-1")
    assert r3["processed_windows"] == 2
    assert r3["is_finalized"] is True
    assert r3["buffered_tokens"] == 0

    # Finalized session rejects further chunks
    with pytest.raises(RuntimeError):
        scorer.submit_chunk("sess-1", "more text")


def test_session_isolation_and_invalid_config():
    scorer = SlidingWindowScamScorer()
    with pytest.raises(ValueError):
        scorer.create_session("bad-win", window_size=0, overlap=0)
    with pytest.raises(ValueError):
        scorer.create_session("bad-ov", window_size=5, overlap=5)

    scorer.create_session("sess-a", window_size=4, overlap=1)
    scorer.create_session("sess-b", window_size=4, overlap=1)

    scorer.submit_chunk("sess-a", "cbi digital arrest warrant", finalize=True)
    scorer.submit_chunk("sess-b", "hello how are you", finalize=True)

    sa = scorer.get_status("sess-a")
    sb = scorer.get_status("sess-b")
    assert sa["cumulative_risk"] > sb["cumulative_risk"]

    scorer.delete_session("sess-a")
    scorer.delete_session("sess-a")  # idempotent
    with pytest.raises(KeyError):
        scorer.get_status("sess-a")
    assert scorer.get_status("sess-b")["is_finalized"] is True


def test_streaming_api_endpoints():
    app = FastAPI()
    app.include_router(scam_router)
    client = TestClient(app)

    init_res = client.post("/api/scam/stream/api-sess-1/init", json={"window_size": 5, "overlap": 2})
    assert init_res.status_code == 200

    # Invalid overlap -> 400
    assert client.post("/api/scam/stream/api-sess-bad/init", json={"window_size": 5, "overlap": 5}).status_code == 400

    # Unknown session -> 404
    assert client.post("/api/scam/stream/unknown/chunk", json={"chunk": "hello"}).status_code == 404

    c1 = client.post("/api/scam/stream/api-sess-1/chunk", json={"chunk": "cbi digital arrest warrant now"})
    assert c1.status_code == 200
    assert c1.json()["processed_windows"] == 1

    st = client.get("/api/scam/stream/api-sess-1/status")
    assert st.status_code == 200
    assert st.json()["processed_windows"] == 1

    fin = client.post("/api/scam/stream/api-sess-1/finalize")
    assert fin.status_code == 200
    assert fin.json()["is_finalized"] is True

    # Finalized -> 409
    assert client.post("/api/scam/stream/api-sess-1/chunk", json={"chunk": "extra"}).status_code == 409

    # Cleanup
    assert client.delete("/api/scam/stream/api-sess-1").status_code == 200
    assert client.get("/api/scam/stream/api-sess-1/status").status_code == 404
