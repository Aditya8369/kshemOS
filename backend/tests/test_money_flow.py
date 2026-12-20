"""Tests for Financial Fraud Money Flow Reconstruction & Pattern Detection."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import money_flow as mf_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.money_flow_engine import (
    mask_entity_id,
    parse_transaction_dataset,
    reconstruct_money_flow,
)

INV_A_TOKEN = "mf-investigator-a-token-0123456789"
INV_B_TOKEN = "mf-investigator-b-token-0123456789"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    mf_router.clear_money_flow_datasets()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                INV_A_TOKEN: {"subject": "inv-a", "role": "officer", "jurisdictions": ["*"]},
                INV_B_TOKEN: {"subject": "inv-b", "role": "officer", "jurisdictions": ["*"]},
            }
        ),
    )
    mf_router.money_flow_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield
    mf_router.clear_money_flow_datasets()


@pytest.fixture
def client():
    return TestClient(app)


def test_mask_entity_id():
    assert mask_entity_id("987654321012") == "********1012"
    assert mask_entity_id("rahul.sharma@okaxis") == "ra***a@okaxis"


def test_csv_and_json_parsing_column_mapping_and_dedup():
    csv_bytes = (
        b"txn_id,txn_time,value,from_account,to_account,status\n"
        b"T1,2026-12-20T10:00:00Z,10000,ACC11112222,ACC33334444,completed\n"
        b"T1,2026-12-20T10:00:00Z,10000,ACC11112222,ACC33334444,completed\n"
        b"T2,2026-12-20T10:15:00Z,9500,ACC33334444,ACC55556666,completed\n"
    )
    parsed = parse_transaction_dataset("txns.csv", csv_bytes)
    assert parsed["valid_count"] == 2
    assert parsed["duplicate_count"] == 1
    assert parsed["error_count"] == 0

    json_bytes = json.dumps(
        [
            {
                "transaction_id": "J1",
                "timestamp": "2026-12-20T10:00:00Z",
                "amount": 5000,
                "sender_id": "alice@upi",
                "recipient_id": "mule@upi",
            }
        ]
    ).encode("utf-8")
    j_parsed = parse_transaction_dataset("txns.json", json_bytes)
    assert j_parsed["valid_count"] == 1


def test_reconstruct_detects_rapid_intermediary_fan_in_and_cycle():
    txns = [
        {"transaction_id": "1", "timestamp": "2026-12-20T10:00:00+00:00", "amount": 5000, "currency": "INR", "sender_id": "S1", "recipient_id": "MULE", "payment_reference": "R1", "status": "completed", "transaction_type": "upi"},
        {"transaction_id": "2", "timestamp": "2026-12-20T10:05:00+00:00", "amount": 5000, "currency": "INR", "sender_id": "S2", "recipient_id": "MULE", "payment_reference": "R2", "status": "completed", "transaction_type": "upi"},
        {"transaction_id": "3", "timestamp": "2026-12-20T10:10:00+00:00", "amount": 5000, "currency": "INR", "sender_id": "S3", "recipient_id": "MULE", "payment_reference": "R3", "status": "completed", "transaction_type": "upi"},
        {"transaction_id": "4", "timestamp": "2026-12-20T10:20:00+00:00", "amount": 14000, "currency": "INR", "sender_id": "MULE", "recipient_id": "S1", "payment_reference": "R4", "status": "completed", "transaction_type": "imps"},
    ]
    res = reconstruct_money_flow(txns, rapid_window_minutes=30, fan_in_min_sources=3, high_freq_min_txns=4)
    rules = {p["rule"] for p in res["patterns"]}
    assert "rapid_fund_movement" in rules
    assert "multiple_incoming_transfers" in rules
    assert "consolidated_outgoing_transfers" in rules
    assert "intermediary_account_pattern" in rules
    assert "circular_transaction_path" in rules
    assert "high_frequency_transactions" in rules


def test_api_preview_ingest_reconstruct_report_and_isolation(client):
    csv_bytes = (
        b"transaction_id,timestamp,amount,sender_id,recipient_id\n"
        b"TX1,2026-12-20T10:00:00Z,20000,ACC10002000,ACC30004000\n"
        b"TX2,2026-12-20T10:10:00Z,19000,ACC30004000,ACC50006000\n"
    )
    headers_a = {"Authorization": f"Bearer {INV_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {INV_B_TOKEN}"}

    assert client.post("/api/money-flow/datasets/preview", files={"file": ("a.csv", csv_bytes, "text/csv")}).status_code == 401

    prev = client.post(
        "/api/money-flow/datasets/preview",
        files={"file": ("a.csv", csv_bytes, "text/csv")},
        headers=headers_a,
    )
    assert prev.status_code == 200
    assert prev.json()["valid_count"] == 2

    ing = client.post(
        "/api/money-flow/datasets/ingest",
        data={"case_id": "CASE-MF-1"},
        files={"file": ("a.csv", csv_bytes, "text/csv")},
        headers=headers_a,
    )
    assert ing.status_code == 201
    ds_id = ing.json()["dataset_id"]

    recon = client.get(f"/api/money-flow/datasets/{ds_id}/reconstruct", headers=headers_a)
    assert recon.status_code == 200
    assert recon.json()["summary"]["total_transactions"] == 2

    rep = client.get(f"/api/money-flow/datasets/{ds_id}/report", headers=headers_a)
    assert rep.status_code == 200
    assert rep.json()["report_type"] == "financial_fraud_money_flow_reconstruction"

    # Case/owner isolation
    assert client.get(f"/api/money-flow/datasets/{ds_id}/reconstruct", headers=headers_b).status_code == 404
    assert client.get(f"/api/money-flow/datasets/{ds_id}/report", headers=headers_b).status_code == 404
