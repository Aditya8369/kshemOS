"""Integrity receipts bound to evidence IDs and custody event hashes."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def create_integrity_receipt(
    artifact_id: str,
    event: dict[str, Any],
) -> dict[str, Any]:
    """Create a deterministic receipt for a custody event."""

    if not isinstance(artifact_id, str) or not artifact_id.strip():
        raise ValueError("A valid artifact ID is required")

    event_hash = event.get("event_hash")

    if not isinstance(event_hash, str) or len(event_hash) != 64:
        raise ValueError("A valid event hash is required")

    try:
        bytes.fromhex(event_hash)
    except ValueError:
        raise ValueError("Event hash must be hexadecimal") from None

    payload = {
        "artifact_id": artifact_id,
        "event_hash": event_hash,
        "event_index": event.get("index"),
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return {
        **payload,
        "receipt_hash": hashlib.sha256(canonical).hexdigest(),
    }


def verify_integrity_receipt(receipt: dict[str, Any]) -> bool:
    """Verify that a receipt has not been modified."""

    if not isinstance(receipt, dict):
        return False

    required = {"artifact_id", "event_hash", "event_index", "receipt_hash"}

    if not required.issubset(receipt):
        return False

    payload = {
        "artifact_id": receipt["artifact_id"],
        "event_hash": receipt["event_hash"],
        "event_index": receipt["event_index"],
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    expected = hashlib.sha256(canonical).hexdigest()

    return hmac.compare_digest(
        expected,
        receipt["receipt_hash"],
    )
