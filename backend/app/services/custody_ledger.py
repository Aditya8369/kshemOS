"""Tamper-evident SHA-256 chain-of-custody ledger for digital evidence artifacts."""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone


@dataclass(frozen=True)
class CustodyEvent:
    index: int
    timestamp: str
    action: str
    actor: str
    recipient: str
    artifact_sha256: str
    prev_hash: str
    event_hash: str


def compute_sha256(content: bytes) -> str:
    """Compute hex SHA-256 digest of raw artifact bytes."""
    return hashlib.sha256(content).hexdigest()


def _hash_event(
    index: int,
    timestamp: str,
    action: str,
    actor: str,
    recipient: str,
    artifact_sha256: str,
    prev_hash: str,
) -> str:
    payload = json.dumps(
        {
            "index": index,
            "timestamp": timestamp,
            "action": action,
            "actor": actor,
            "recipient": recipient,
            "artifact_sha256": artifact_sha256,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class EvidenceVaultLedger:
    """In-memory tamper-evident evidence vault with hash-chained custody events."""

    def __init__(self) -> None:
        self._artifacts: dict[str, dict] = {}

    def intake_artifact(self, filename: str, content: bytes, actor: str) -> dict:
        artifact_id = str(uuid.uuid4())
        digest = compute_sha256(content)
        ts = datetime.now(timezone.utc).isoformat()
        prev_hash = "0" * 64
        event_hash = _hash_event(0, ts, "INTAKE", actor, actor, digest, prev_hash)
        event = CustodyEvent(
            index=0,
            timestamp=ts,
            action="INTAKE",
            actor=actor,
            recipient=actor,
            artifact_sha256=digest,
            prev_hash=prev_hash,
            event_hash=event_hash,
        )
        record = {
            "artifact_id": artifact_id,
            "filename": filename,
            "artifact_sha256": digest,
            "size_bytes": len(content),
            "events": [asdict(event)],
        }
        self._artifacts[artifact_id] = record
        return copy.deepcopy(record)

    def transfer_custody(
        self, artifact_id: str, actor: str, recipient: str, action: str = "TRANSFER"
    ) -> dict:
        if artifact_id not in self._artifacts:
            raise KeyError(f"Unknown artifact_id: {artifact_id}")
        record = self._artifacts[artifact_id]
        events = record["events"]
        last = events[-1]
        idx = len(events)
        ts = datetime.now(timezone.utc).isoformat()
        event_hash = _hash_event(
            idx,
            ts,
            action,
            actor,
            recipient,
            record["artifact_sha256"],
            last["event_hash"],
        )
        event = CustodyEvent(
            index=idx,
            timestamp=ts,
            action=action,
            actor=actor,
            recipient=recipient,
            artifact_sha256=record["artifact_sha256"],
            prev_hash=last["event_hash"],
            event_hash=event_hash,
        )
        events.append(asdict(event))
        return copy.deepcopy(record)

    def verify_chain(self, artifact_id: str) -> dict:
        if artifact_id not in self._artifacts:
            raise KeyError(f"Unknown artifact_id: {artifact_id}")
        record = self._artifacts[artifact_id]
        events = record["events"]
        expected_prev = "0" * 64
        for idx, ev in enumerate(events):
            if ev["index"] != idx or ev["prev_hash"] != expected_prev:
                return {"artifact_id": artifact_id, "valid": False, "failed_at": idx}
            recomputed = _hash_event(
                ev["index"],
                ev["timestamp"],
                ev["action"],
                ev["actor"],
                ev["recipient"],
                ev["artifact_sha256"],
                ev["prev_hash"],
            )
            if recomputed != ev["event_hash"]:
                return {"artifact_id": artifact_id, "valid": False, "failed_at": idx}
            expected_prev = ev["event_hash"]
        return {
            "artifact_id": artifact_id,
            "valid": True,
            "event_count": len(events),
            "artifact_sha256": record["artifact_sha256"],
        }


vault_ledger = EvidenceVaultLedger()
