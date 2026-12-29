"""Unit and API tests for Section 63 BSA affidavit metadata validation & hash-chain gate (#964)."""

from __future__ import annotations

import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import merkle_affidavit
from app.services.jwt_auth_ratelimit import jwt_auth_service
from app.services.merkle_affidavit import (
    AffidavitValidationError,
    validate_affidavit_metadata,
    validate_and_compile_manifest,
    verify_merkle_proof,
    verify_signed_manifest,
)


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def test_validate_affidavit_metadata_catches_missing_and_mismatched_fields():
    errors = validate_affidavit_metadata(
        [{"artifact_id": "EV-1", "device_id": "", "acquired_at": "not-a-date", "sha256": "bad"}],
        custodian_principal="",
    )
    fields = {(e["field"], e["code"]) for e in errors}
    assert ("custodian_principal", "missing_required_field") in fields
    assert ("device_id", "missing_required_field") in fields
    assert ("acquired_at", "invalid_timestamp") in fields
    assert ("sha256", "invalid_sha256") in fields


def test_validate_and_compile_blocks_custody_hash_mismatch():
    digest_a = _sha("artifact-a")
    digest_b = _sha("artifact-b-tampered")
    artifacts = [
        {
            "artifact_id": "EV-10",
            "device_id": "DEV-CFSL-01",
            "acquired_at": "2026-12-28T10:00:00+00:00",
            "sha256": digest_a,
        }
    ]

    with pytest.raises(AffidavitValidationError) as exc_info:
        validate_and_compile_manifest(
            case_id="CASE-BSA-1",
            officer_badge_id="IO-DEL-101",
            artifacts=artifacts,
            ledger_hashes={"EV-10": digest_b},
        )
    assert exc_info.value.errors[0]["code"] == "custody_hash_mismatch"

    compiled = validate_and_compile_manifest(
        case_id="CASE-BSA-1",
        officer_badge_id="IO-DEL-101",
        artifacts=artifacts,
        ledger_hashes={"EV-10": digest_a},
    )
    assert compiled["metadata_validated"] is True
    assert compiled["custody_chain_checked"] is True
    assert verify_signed_manifest(
        manifest=compiled["manifest"],
        detached_signature=compiled["detached_signature"],
    )
    assert verify_merkle_proof(
        digest_a,
        compiled["inclusion_proofs"][digest_a],
        compiled["manifest"]["merkle_root"],
    )


def test_compile_validated_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(merkle_affidavit.router)
    token = jwt_auth_service.issue_token(subject="IO-BSA-99", role="officer")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {token}"})

    # Incomplete metadata -> 422 with structured field errors
    bad = client.post(
        "/api/merkle-affidavit/compile-validated",
        json={"case_id": "CASE-1", "artifacts": [{"artifact_id": "EV-1"}]},
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "affidavit_validation_failed"
    assert len(bad.json()["errors"]) >= 3

    # Valid metadata + matching custody hash -> 200
    d = _sha("good-evidence")
    ok = client.post(
        "/api/merkle-affidavit/compile-validated",
        json={
            "case_id": "CASE-1",
            "artifacts": [
                {
                    "artifact_id": "EV-1",
                    "device_id": "DEV-01",
                    "acquired_at": "2026-12-28T11:30:00Z",
                    "sha256": d,
                }
            ],
            "expected_ledger_hashes": {"EV-1": d},
        },
    )
    assert ok.status_code == 200
    assert ok.json()["custody_chain_checked"] is True
