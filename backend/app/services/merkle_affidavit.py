"""Section 63 BSA Merkle-tree evidence manifest compiler & detached signature verifier."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class AffidavitValidationError(ValueError):
    """Raised when Section 63 BSA affidavit metadata or custody hash checks fail."""

    def __init__(self, errors: list[dict[str, str]]) -> None:
        super().__init__(f"Affidavit validation failed with {len(errors)} error(s)")
        self.errors = errors


_DEV_FALLBACK_KEY = "kshemos-dev-affidavit-key"


def _strict_mode() -> bool:
    return (
        os.getenv("KSHEMOS_STRICT_AUTH_CONFIG", "").strip() == "1"
        or os.getenv("KSHEMOS_ENV", "").strip().lower() == "production"
    )


def _resolve_key(secret: str | None) -> bytes:
    """Resolve the manifest signing key; fail-closed in strict mode without env config."""
    configured = secret or os.getenv("KSHEMOS_AFFIDAVIT_HMAC_KEY")
    if not configured:
        if _strict_mode():
            raise RuntimeError(
                "KSHEMOS_AFFIDAVIT_HMAC_KEY must be configured for forensic manifest signing"
            )
        configured = _DEV_FALLBACK_KEY
    return configured.encode("utf-8")


def _hash_pair(left: str, right: str) -> str:
    return hashlib.sha256(f"{left}:{right}".encode("ascii")).hexdigest()


def build_merkle_tree(leaf_digests: list[str]) -> tuple[str, dict[str, list[dict[str, str]]]]:
    """Build a binary SHA-256 Merkle tree and return (merkle_root, inclusion_proofs)."""
    if not leaf_digests:
        raise ValueError("At least one artifact digest is required")

    sorted_leaves = sorted(d.lower().strip() for d in leaf_digests)
    proofs: dict[str, list[dict[str, str]]] = {leaf: [] for leaf in sorted_leaves}

    # Track each original leaf's current node index at every level
    level_nodes = list(sorted_leaves)
    leaf_positions = {idx: [sorted_leaves[idx]] for idx in range(len(sorted_leaves))}

    while len(level_nodes) > 1:
        if len(level_nodes) % 2 == 1:
            level_nodes.append(level_nodes[-1])
            leaf_positions[len(level_nodes) - 1] = []

        next_level: list[str] = []
        next_positions: dict[int, list[str]] = {}
        for i in range(0, len(level_nodes), 2):
            left_hash = level_nodes[i]
            right_hash = level_nodes[i + 1]
            for leaf in leaf_positions.get(i, []):
                proofs[leaf].append({"position": "right", "hash": right_hash})
            for leaf in leaf_positions.get(i + 1, []):
                proofs[leaf].append({"position": "left", "hash": left_hash})

            parent_idx = i // 2
            next_level.append(_hash_pair(left_hash, right_hash))
            next_positions[parent_idx] = leaf_positions.get(i, []) + leaf_positions.get(i + 1, [])

        level_nodes = next_level
        leaf_positions = next_positions

    return level_nodes[0], proofs


def verify_merkle_proof(leaf_digest: str, proof: list[dict[str, str]], expected_root: str) -> bool:
    """Verify an individual artifact digest's Merkle inclusion proof."""
    current = leaf_digest.lower().strip()
    for step in proof:
        sibling = step["hash"].lower().strip()
        if step["position"] == "right":
            current = _hash_pair(current, sibling)
        elif step["position"] == "left":
            current = _hash_pair(sibling, current)
        else:
            return False
    return hmac.compare_digest(current, expected_root.lower().strip())


def compile_signed_manifest(
    *,
    case_id: str,
    officer_badge_id: str,
    artifact_digests: list[str],
    secret: str | None = None,
) -> dict[str, Any]:
    """Compile a Section 63 BSA Merkle manifest with a detached HMAC-SHA256 signature."""
    root, proofs = build_merkle_tree(artifact_digests)
    manifest = {
        "case_id": case_id,
        "officer_badge_id": officer_badge_id,
        "merkle_root": root,
        "artifact_count": len(artifact_digests),
        "issued_at": datetime.now(timezone.utc).isoformat(),
    }
    key = _resolve_key(secret)
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(key, canonical, hashlib.sha256).hexdigest()
    return {
        "manifest": manifest,
        "detached_signature": sig,
        "inclusion_proofs": proofs,
    }


def verify_signed_manifest(
    *,
    manifest: dict[str, Any],
    detached_signature: str,
    secret: str | None = None,
) -> bool:
    """Verify detached HMAC-SHA256 signature over canonical manifest."""
    key = _resolve_key(secret)
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected_sig = hmac.new(key, canonical, hashlib.sha256).hexdigest()
    return hmac.compare_digest(detached_signature.strip(), expected_sig)


def validate_affidavit_metadata(
    artifacts: list[dict[str, Any]],
    *,
    custodian_principal: str | None = None,
    ledger_hashes: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Validate required Section 63 BSA metadata fields and optional custody ledger hashes."""
    errors: list[dict[str, str]] = []

    if custodian_principal is not None and not str(custodian_principal).strip():
        errors.append(
            {
                "artifact_id": "",
                "field": "custodian_principal",
                "code": "missing_required_field",
                "message": "custodian_principal is required for Section 63 BSA compilation",
            }
        )

    if not artifacts:
        errors.append(
            {
                "artifact_id": "",
                "field": "artifacts",
                "code": "empty_artifacts",
                "message": "At least one evidence artifact is required",
            }
        )
        return errors

    for idx, item in enumerate(artifacts):
        art_id = str(item.get("artifact_id") or "").strip()
        label = art_id or f"artifacts[{idx}]"
        if not art_id:
            errors.append(
                {
                    "artifact_id": label,
                    "field": "artifact_id",
                    "code": "missing_required_field",
                    "message": "artifact_id is required",
                }
            )

        device_id = str(item.get("device_id") or "").strip()
        if not device_id:
            errors.append(
                {
                    "artifact_id": label,
                    "field": "device_id",
                    "code": "missing_required_field",
                    "message": "device_id is required",
                }
            )

        acquired_at = str(item.get("acquired_at") or "").strip()
        if not acquired_at:
            errors.append(
                {
                    "artifact_id": label,
                    "field": "acquired_at",
                    "code": "missing_required_field",
                    "message": "acquired_at ISO-8601 timestamp is required",
                }
            )
        else:
            try:
                datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
            except ValueError:
                errors.append(
                    {
                        "artifact_id": label,
                        "field": "acquired_at",
                        "code": "invalid_timestamp",
                        "message": "acquired_at must be a valid ISO-8601 timestamp",
                    }
                )

        sha256_val = str(item.get("sha256") or "").strip().lower()
        if not _SHA256_RE.fullmatch(sha256_val):
            errors.append(
                {
                    "artifact_id": label,
                    "field": "sha256",
                    "code": "invalid_sha256",
                    "message": "sha256 must be a valid 64-character hex digest",
                }
            )
        elif ledger_hashes is not None and art_id:
            expected_ledger_hash = ledger_hashes.get(art_id)
            if not expected_ledger_hash:
                errors.append(
                    {
                        "artifact_id": label,
                        "field": "sha256",
                        "code": "missing_custody_record",
                        "message": f"No custody ledger hash found for artifact '{art_id}'",
                    }
                )
            elif not hmac.compare_digest(sha256_val, expected_ledger_hash.strip().lower()):
                errors.append(
                    {
                        "artifact_id": label,
                        "field": "sha256",
                        "code": "custody_hash_mismatch",
                        "message": f"Artifact '{art_id}' SHA-256 does not match custody ledger",
                    }
                )

    return errors


def validate_and_compile_manifest(
    *,
    case_id: str,
    officer_badge_id: str,
    artifacts: list[dict[str, Any]],
    ledger_hashes: dict[str, str] | None = None,
    secret: str | None = None,
) -> dict[str, Any]:
    """Validate artifact metadata and custody ledger consistency before compiling manifest."""
    errors = validate_affidavit_metadata(
        artifacts,
        custodian_principal=officer_badge_id,
        ledger_hashes=ledger_hashes,
    )
    if errors:
        raise AffidavitValidationError(errors)

    digests = [str(a["sha256"]).strip().lower() for a in artifacts]
    compiled = compile_signed_manifest(
        case_id=case_id,
        officer_badge_id=officer_badge_id,
        artifact_digests=digests,
        secret=secret,
    )
    compiled["metadata_validated"] = True
    compiled["custody_chain_checked"] = ledger_hashes is not None
    compiled["artifact_references"] = [
        {
            "artifact_id": str(a["artifact_id"]).strip(),
            "device_id": str(a["device_id"]).strip(),
            "acquired_at": str(a["acquired_at"]).strip(),
            "sha256": str(a["sha256"]).strip().lower(),
        }
        for a in artifacts
    ]
    return compiled
