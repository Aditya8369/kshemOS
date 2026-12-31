"""Unit and API tests for deterministic bank statement CSV mule-pattern scorer (#1005)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import statement_scanner
from app.services.csv_mule_scorer import StatementParseError, score_rapid_passthrough_csv


MULE_CSV = """txn_date,debit,credit,narration
2026-12-28 10:00:00,0,100000,IMPS IN
2026-12-28 10:04:00,45000,0,UPI OUT 1
2026-12-28 10:09:00,45000,0,UPI OUT 2
"""


def test_detects_rapid_passthrough_and_split_deterministically():
    r1 = score_rapid_passthrough_csv(MULE_CSV, window_minutes=15.0, passthrough_ratio_threshold=0.80)
    r2 = score_rapid_passthrough_csv(MULE_CSV, window_minutes=15.0, passthrough_ratio_threshold=0.80)
    assert r1 == r2
    assert r1["flagged_count"] == 1
    event = r1["flagged_events"][0]
    assert event["inflow_row_index"] == 2
    assert event["outflow_row_indices"] == [3, 4]
    assert event["passthrough_ratio"] == 0.9
    assert "MULTI_OUTFLOW_SPLIT" in event["flags"]
    assert r1["mule_risk_score"] >= 50


def test_rejects_malformed_csv_with_line_numbers():
    bad_csv = """date,amount,type
not-a-date,100,credit
2026-12-28 10:00:00,-50,debit
"""
    with pytest.raises(StatementParseError) as exc_info:
        score_rapid_passthrough_csv(bad_csv)
    lines = {e["line"] for e in exc_info.value.errors}
    assert lines == {2, 3}


def test_statement_scanner_passthrough_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(statement_scanner.router)
    client = TestClient(test_app)

    ok = client.post("/api/statement-scanner/analyze-passthrough", json={"csv_text": MULE_CSV})
    assert ok.status_code == 200
    assert ok.json()["flagged_count"] == 1

    bad = client.post(
        "/api/statement-scanner/analyze-passthrough",
        json={"csv_text": "bad_header\n123"},
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "csv_parse_error"
