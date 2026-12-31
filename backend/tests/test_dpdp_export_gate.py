"""Unit and API tests for DPDP post-redaction PII verification gate (#967)."""

from __future__ import annotations

import copy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import export_redaction
from app.services.dpdp_sanitization import (
    REDACTION_POLICY_VERSION,
    RedactionVerificationError,
    sanitize_and_verify_export,
    scan_serialized_for_pii,
)
from app.services.jwt_auth_ratelimit import jwt_auth_service


def test_sanitize_and_verify_export_redacts_nested_pii_without_mutating_source():
    source = {
        "case_id": "CASE-DPDP-1",
        "notes": "Victim Aadhaar 4829 1042 8492, PAN ABCDE1234F, phone 9876543210, UPI fraudster@okaxis",
        "nested": {
            "items": [
                {"detail": "Alternate mobile 9123456789"},
            ]
        },
    }
    snapshot = copy.deepcopy(source)

    result = sanitize_and_verify_export(source)
    # Source record must remain untouched
    assert source == snapshot

    sanitized = result["sanitized_payload"]
    serialized = str(sanitized)
    assert "4829 1042 8492" not in serialized
    assert "ABCDE1234F" not in serialized
    assert "9876543210" not in serialized
    assert "fraudster@okaxis" not in serialized
    assert "9123456789" not in serialized

    report = result["redaction_report"]
    assert report["verified"] is True
    assert report["policy_version"] == REDACTION_POLICY_VERSION
    assert report["total_redactions"] >= 4
    assert report["leaked_counts"] == {}


def test_fail_closed_gate_catches_sanitizer_bypass_without_leaking_raw_pii():
    bundle = {"notes": "Leaked PAN ABCDE1234F and Aadhaar 4829 1042 8492"}

    def buggy_sanitizer(obj, mask_types=None, salt=None):
        return obj, []

    with pytest.raises(RedactionVerificationError) as exc_info:
        sanitize_and_verify_export(bundle, sanitizer_fn=buggy_sanitizer)

    err = exc_info.value
    assert err.leaked_counts.get("PAN") == 1
    assert err.leaked_counts.get("AADHAAR") == 1
    assert "ABCDE1234F" not in str(err)
    assert "4829 1042 8492" not in str(err)

    assert scan_serialized_for_pii('{"ok": "XXXX-XXXX-8492"}') == {}


def test_verify_and_export_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(export_redaction.router)
    token = jwt_auth_service.issue_token(subject="dpdp-test-officer", role="officer")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {token}"})

    resp = client.post(
        "/api/evidence/export-redaction/verify-and-export",
        json={
            "payload": {
                "case_id": "CASE-API-1",
                "summary": "Contact 9876543210 and PAN ABCDE1234F or UPI payee@ybl",
            }
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["redaction_report"]["verified"] is True
    assert "ABCDE1234F" not in str(body["sanitized_payload"])
    assert "9876543210" not in str(body["sanitized_payload"])
    assert "payee@ybl" not in str(body["sanitized_payload"])
