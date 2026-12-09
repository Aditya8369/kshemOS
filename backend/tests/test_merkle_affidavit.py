"""Tests for Section 63 BSA Merkle-tree manifest, inclusion proofs, and detached signatures."""

import hashlib

from app.services.merkle_affidavit import (
    compile_signed_manifest,
    verify_merkle_proof,
    verify_signed_manifest,
)


def test_merkle_manifest_inclusion_proof_and_tamper_detection():
    leaves = [
        hashlib.sha256(b"artifact-1").hexdigest(),
        hashlib.sha256(b"artifact-2").hexdigest(),
        hashlib.sha256(b"artifact-3").hexdigest(),
    ]
    bundle = compile_signed_manifest(
        case_id="CASE-63BSA",
        officer_badge_id="BADGE-902",
        artifact_digests=leaves,
        secret="unit-test-secret",
    )
    root = bundle["manifest"]["merkle_root"]

    assert verify_signed_manifest(
        manifest=bundle["manifest"],
        detached_signature=bundle["detached_signature"],
        secret="unit-test-secret",
    ) is True

    # Valid leaf inclusion proof passes
    assert verify_merkle_proof(leaves[0], bundle["inclusion_proofs"][leaves[0]], root) is True
    # Tampered leaf fails inclusion proof
    assert verify_merkle_proof("f" * 64, bundle["inclusion_proofs"][leaves[0]], root) is False

    # Tampered manifest metadata fails detached signature
    tampered = dict(bundle["manifest"], officer_badge_id="BADGE-EVIL")
    assert verify_signed_manifest(
        manifest=tampered,
        detached_signature=bundle["detached_signature"],
        secret="unit-test-secret",
    ) is False
