"""Unit and API tests for evidence vault sealing & periodic integrity sweep (#1111)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import evidence_vault
from app.services.jwt_auth_ratelimit import jwt_auth_service
from app.services.vault_seal_sweep import SealedEvidenceError, VaultSealRegistry


def test_sealed_items_reject_mutations_and_sweep_detects_tampering():
    reg = VaultSealRegistry()
    reg.seal_item("EV-1", content="original bytes", sealed_by="OFF-1")
    with pytest.raises(SealedEvidenceError):
        reg.update_item("EV-1", new_content="modified")

    assert reg.run_integrity_sweep()["all_intact"] is True
    assert reg.run_integrity_sweep()["verified_count"] == 1

    # Simulate out-of-band storage tampering
    reg._records["EV-1"]["content"] = "tampered bytes"
    sweep = reg.run_integrity_sweep()
    assert sweep["all_intact"] is False
    assert sweep["tampered_count"] == 1
    assert sweep["tampered_ids"] == ["EV-1"]
    assert sweep["records_modified"] is False


def test_vault_seal_and_sweep_api_endpoints(monkeypatch):
    reg = VaultSealRegistry()
    monkeypatch.setattr(evidence_vault, "vault_seal_registry", reg)
    test_app = FastAPI()
    test_app.include_router(evidence_vault.router)
    token = jwt_auth_service.issue_token(subject="vault-officer", role="officer")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {token}"})

    s = client.post("/api/evidence-vault/seal", json={"evidence_id": "EV-API-1", "content_text": "forensic"})
    assert s.status_code == 200
    assert client.put("/api/evidence-vault/EV-API-1/mutate", json={"content_text": "hacked"}).status_code == 409
    sweep = client.get("/api/evidence-vault/integrity-sweep")
    assert sweep.status_code == 200
    assert sweep.json()["verified_count"] == 1
