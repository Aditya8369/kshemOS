"""Unit and API tests for crypto wallet sanctions & mixer-hop taint tracer (#1110)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import crypto_screener
from app.services.crypto_taint_tracer import trace_wallet_taint


def test_direct_1hop_and_2hop_mixer_scoring_and_cycles():
    edges = [
        {"from": "0xmixer", "to": "0xhop1"},
        {"from": "0xhop1", "to": "0xmixer"},  # cycle
        {"from": "0xhop1", "to": "0xhop2"},
    ]
    direct = trace_wallet_taint(target_wallet="0xmixer", edges=edges, sanctioned_addresses=["0xmixer"])
    hop1 = trace_wallet_taint(target_wallet="0xhop1", edges=edges, sanctioned_addresses=["0xmixer"])
    hop2 = trace_wallet_taint(target_wallet="0xhop2", edges=edges, sanctioned_addresses=["0xmixer"])
    clean = trace_wallet_taint(target_wallet="0xclean", edges=edges, sanctioned_addresses=["0xmixer"])

    assert direct["risk_score"] == 100 and direct["exposure_type"] == "direct_match"
    assert hop1["risk_score"] > hop2["risk_score"] > clean["risk_score"] == 0
    assert hop2["trace_path"] == ["0xmixer", "0xhop1", "0xhop2"]


def test_trace_taint_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(crypto_screener.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/crypto/trace-taint",
        json={
            "target_wallet": "0xleaf",
            "sanctioned_addresses": ["0xseed"],
            "edges": [{"from": "0xseed", "to": "0xleaf"}],
            "max_hops": 2,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["shortest_hop_distance"] == 1
