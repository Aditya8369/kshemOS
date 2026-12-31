"""Unit and API tests for audit ledger checkpoint verification & Merkle proof export (#958)."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import audit_ledger
from app.services import audit_chain, audit_ledger_db
from app.services.audit_ledger_db import (
    GENESIS_HASH,
    AuditChainCorruptionError,
    PersistentAuditLedger,
    build_merkle_proof,
    compute_merkle_root,
    verify_merkle_proof,
)
from app.services.jwt_auth_ratelimit import jwt_auth_service


def _auth_headers(subject: str = "merkle-test-officer", role: str = "officer") -> dict[str, str]:
    token = jwt_auth_service.issue_token(subject=subject, role=role)
    return {"Authorization": f"Bearer {token}"}


def test_merkle_helpers_empty_single_odd_even():
    assert compute_merkle_root([]) == GENESIS_HASH

    single = ["a" * 64]
    assert compute_merkle_root(single) == single[0]
    single_proof = build_merkle_proof(single, 0)
    assert single_proof == []
    assert verify_merkle_proof(single[0], single_proof, single[0]) is True

    odd_leaves = [f"{i}" * 64 for i in range(1, 6)]
    root = compute_merkle_root(odd_leaves)
    assert root == compute_merkle_root(odd_leaves)  # deterministic
    for idx, leaf in enumerate(odd_leaves):
        proof = build_merkle_proof(odd_leaves, idx)
        assert verify_merkle_proof(leaf, proof, root) is True
        # Mutated leaf must fail verification
        assert verify_merkle_proof("f" * 64, proof, root) is False


def test_verify_merkle_proof_rejects_malformed_steps():
    leaf = "a" * 64
    root = compute_merkle_root([leaf, "b" * 64])
    assert verify_merkle_proof(leaf, [{"position": "middle", "hash": "b" * 64}], root) is False
    assert verify_merkle_proof(leaf, [{"position": "right", "hash": ""}], root) is False
    assert verify_merkle_proof("", [], root) is False
    assert verify_merkle_proof(leaf, [], "") is False


def test_checkpoint_range_verification_and_tamper_detection(tmp_path):
    db_file = tmp_path / "merkle_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file, checkpoint_interval=3)

    events = [
        ledger.append_event(
            actor_id=f"officer-{i}",
            actor_role="officer",
            action="case_update",
            resource_type="incident",
            metadata={"step": i},
        )
        for i in range(5)
    ]

    res1 = ledger.verify_checkpoint_range(1, 5)
    res2 = ledger.verify_checkpoint_range(1, 5)
    assert res1["valid"] is True
    assert res1["checked_count"] == 5
    assert res1["merkle_root"] == res2["merkle_root"]
    assert res1["checkpoints_in_range"] == 1

    # Single-byte tamper in entry 3
    conn = sqlite3.connect(db_file)
    conn.execute("UPDATE audit_events SET outcome = 'faileD' WHERE sequence_id = 3;")
    conn.commit()
    conn.close()

    corrupted = ledger.verify_checkpoint_range(1, 5)
    assert corrupted["valid"] is False
    assert corrupted["broken_at_sequence"] == 3
    assert corrupted["reason"] == "hash_mismatch"

    with pytest.raises(AuditChainCorruptionError) as exc_info:
        ledger.export_merkle_proof(events[0]["event_id"], 1, 5)
    assert exc_info.value.broken_at_sequence == 3


def test_checkpoint_range_detects_sequence_gap(tmp_path):
    db_file = tmp_path / "gap_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file)

    for i in range(4):
        ledger.append_event(
            actor_id=f"u-{i}",
            actor_role="officer",
            action="append",
            resource_type="evidence",
        )

    conn = sqlite3.connect(db_file)
    conn.execute("DELETE FROM audit_events WHERE sequence_id = 2;")
    conn.commit()
    conn.close()

    result = ledger.verify_checkpoint_range(1, 4)
    assert result["valid"] is False
    assert result["broken_at_sequence"] == 2
    assert result["reason"] == "sequence_gap"


def test_export_merkle_proof_and_incident_chain_helper(tmp_path):
    db_file = tmp_path / "proof_audit.db"
    ledger = PersistentAuditLedger(db_path=db_file, checkpoint_interval=2)
    created = [
        ledger.append_event(
            actor_id="off-1",
            actor_role="officer",
            action="seal",
            resource_type="evidence",
            metadata={"idx": i},
        )
        for i in range(4)
    ]

    bundle = ledger.export_merkle_proof(created[2]["event_id"])
    assert bundle["verified"] is True
    assert bundle["sequence_id"] == 3
    assert bundle["checkpoint"]["entry_count"] == 4
    assert bundle["checkpoint"]["signed_checkpoint"] is not None
    assert verify_merkle_proof(
        bundle["leaf_hash"], bundle["proof"], bundle["merkle_root"]
    )

    with pytest.raises(LookupError):
        ledger.export_merkle_proof("non-existent-event-id")

    with pytest.raises(ValueError):
        ledger.verify_checkpoint_range(from_sequence_id=0)

    with pytest.raises(ValueError):
        ledger.verify_checkpoint_range(from_sequence_id=3, to_sequence_id=1)

    # Verify audit_chain helper on seeded INC-4082
    chain_proof = audit_chain.generate_merkle_proof("INC-4082", 2)
    assert verify_merkle_proof(
        chain_proof["leaf_hash"], chain_proof["proof"], chain_proof["merkle_root"]
    )


def test_api_checkpoint_verify_and_merkle_proof_endpoints(tmp_path):
    db_file = tmp_path / "api_audit.db"
    audit_ledger_db.reset_persistent_audit_ledger(db_file)
    test_app = FastAPI()
    test_app.include_router(audit_ledger.router)
    client = TestClient(test_app, headers=_auth_headers())

    ids = []
    for i in range(3):
        resp = client.post(
            "/api/audit-ledger/events",
            json={
                "action": "evidence_sealed",
                "resource_type": "evidence",
                "metadata": {"idx": i},
            },
        )
        assert resp.status_code == 200
        ids.append(resp.json()["event_id"])

    # Valid checkpoint range verification
    verify_resp = client.get("/api/audit-ledger/checkpoints/verify?from_sequence_id=1&to_sequence_id=3")
    assert verify_resp.status_code == 200
    body = verify_resp.json()
    assert body["valid"] is True
    assert len(body["merkle_root"]) == 64

    # Export Merkle proof
    proof_resp = client.get(f"/api/audit-ledger/events/{ids[1]}/merkle-proof")
    assert proof_resp.status_code == 200
    proof_body = proof_resp.json()
    assert proof_body["verified"] is True
    assert proof_body["merkle_root"] == body["merkle_root"]

    # Independently verify proof via POST endpoint
    check_resp = client.post(
        "/api/audit-ledger/merkle-proof/verify",
        json={
            "leaf_hash": proof_body["leaf_hash"],
            "proof": proof_body["proof"],
            "merkle_root": proof_body["merkle_root"],
        },
    )
    assert check_resp.status_code == 200
    assert check_resp.json()["valid"] is True

    # Reject malformed Merkle proof inputs at the API boundary.
    malformed_payloads = [
        {
            "leaf_hash": "invalid",
            "proof": [],
            "merkle_root": proof_body["merkle_root"],
        },
        {
            "leaf_hash": proof_body["leaf_hash"],
            "proof": [{"position": "middle", "hash": "a" * 64}],
            "merkle_root": proof_body["merkle_root"],
        },
        {
            "leaf_hash": proof_body["leaf_hash"],
            "proof": [{"position": "right", "hash": "invalid"}],
            "merkle_root": proof_body["merkle_root"],
        },
        {
            "leaf_hash": proof_body["leaf_hash"],
            "proof": [{"position": "right", "hash": "a" * 64, "extra": "value"}],
            "merkle_root": proof_body["merkle_root"],
        },
    ]

    for malformed_payload in malformed_payloads:
        invalid_resp = client.post(
            "/api/audit-ledger/merkle-proof/verify",
            json=malformed_payload,
        )
        assert invalid_resp.status_code == 422

    # Sequence identifiers must be positive.
    invalid_sequence = client.get(
        "/api/audit-ledger/checkpoints/verify?from_sequence_id=0"
    )
    assert invalid_sequence.status_code == 422

    # Missing entry -> 404
    missing_resp = client.get("/api/audit-ledger/events/does-not-exist/merkle-proof")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "entry_not_found"

    # Invalid range -> 422
    bad_range = client.get("/api/audit-ledger/checkpoints/verify?from_sequence_id=5&to_sequence_id=2")
    assert bad_range.status_code == 422
    assert bad_range.json()["code"] == "invalid_range"

    # Tamper entry 2 -> 409 with exact sequence number
    conn = sqlite3.connect(db_file)
    conn.execute("UPDATE audit_events SET action = 'tampered' WHERE sequence_id = 2;")
    conn.commit()
    conn.close()

    conflict_resp = client.get("/api/audit-ledger/checkpoints/verify?from_sequence_id=1&to_sequence_id=3")
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["broken_at_sequence"] == 2

    proof_conflict = client.get(f"/api/audit-ledger/events/{ids[1]}/merkle-proof")
    assert proof_conflict.status_code == 409
    assert proof_conflict.json()["broken_at_sequence"] == 2

    audit_ledger_db.reset_persistent_audit_ledger(":memory:")
