"""Unit and API tests for custody ledger snapshot diffing & sequence-gap diagnostics (#1004)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import tamper_evident_ledger
from app.services.custody_ledger_diagnostics import (
    diagnose_sequence_integrity,
    diff_ledger_snapshots,
)


def test_diagnose_sequence_integrity_clean_and_corrupted():
    clean = [
        {"sequence": 1, "occurred_at": "2026-12-28T10:00:00Z"},
        {"sequence": 2, "occurred_at": "2026-12-28T10:01:00Z"},
        {"sequence": 3, "occurred_at": "2026-12-28T10:02:00Z"},
    ]
    res_clean = diagnose_sequence_integrity(clean)
    assert res_clean["healthy"] is True
    assert res_clean["gaps"] == []

    bad = [
        {"sequence": 1, "occurred_at": "2026-12-28T10:05:00Z"},
        {"sequence": 4, "occurred_at": "2026-12-28T10:04:00Z"},  # gap (2,3) + timestamp regression
        {"sequence": 4, "occurred_at": "2026-12-28T10:06:00Z"},  # duplicate
        {"sequence": 2, "occurred_at": "2026-12-28T10:07:00Z"},  # out of order
    ]
    res_bad = diagnose_sequence_integrity(bad)
    assert res_bad["healthy"] is False
    assert res_bad["gaps"] == [3]
    assert res_bad["duplicates"] == [4]
    assert res_bad["out_of_order_sequences"] == [2]
    assert len(res_bad["timestamp_regressions"]) == 1


def test_diff_ledger_snapshots_is_deterministic_and_flags_tampering():
    before = [
        {"sequence": 1, "action": "sealed"},
        {"sequence": 2, "action": "transferred"},
        {"sequence": 3, "action": "archived"},
    ]
    after = [
        {"sequence": 1, "action": "sealed"},
        {"sequence": 2, "action": "tampered"},
        {"sequence": 4, "action": "added"},
    ]
    diff = diff_ledger_snapshots(before, after)
    assert diff["added_sequences"] == [4]
    assert diff["missing_sequences"] == [3]
    assert len(diff["modified"]) == 1
    assert diff["modified"][0]["sequence"] == 2
    assert diff["unchanged_count"] == 1
    assert diff["tamper_suspected"] is True


def test_ledger_diagnostics_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(tamper_evident_ledger.router)
    client = TestClient(test_app)

    diag = client.post(
        "/api/ledger/diagnostics/sequence-gaps",
        json={"entries": [{"sequence": 1}, {"sequence": 3}]},
    )
    assert diag.status_code == 200
    assert diag.json()["gaps"] == [2]

    diff = client.post(
        "/api/ledger/snapshots/diff",
        json={
            "before_entries": [{"sequence": 1, "v": "a"}],
            "after_entries": [{"sequence": 1, "v": "b"}],
        },
    )
    assert diff.status_code == 200
    assert diff.json()["tamper_suspected"] is True
