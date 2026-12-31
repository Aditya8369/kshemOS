"""Tamper-evident security event ledger with tenant-partitioned hash chains and verifiable checkpoints."""
from __future__ import annotations

import hashlib
import os
import hmac
import json
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional


def canonical_serialize(payload: dict[str, Any]) -> bytes:
    """Produce deterministic canonical UTF-8 JSON bytes for any event payload."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass
class LedgerEntry:
    sequence: int
    event_id: str
    tenant_id: str
    partition_key: str
    actor: str
    event_type: str
    occurred_at: str
    ingested_at: str
    schema_version: str
    payload: dict[str, Any]
    prev_digest: str
    digest: str


@dataclass
class LedgerCheckpoint:
    checkpoint_id: str
    tenant_id: str
    partition_key: str
    head_sequence: int
    head_digest: str
    signature: str
    created_at: str


_DEV_FALLBACK_LEDGER_KEY = "kshemos-ledger-checkpoint-key"


def _strict_mode() -> bool:
    return (
        os.getenv("KSHEMOS_STRICT_AUTH_CONFIG", "").strip() == "1"
        or os.getenv("KSHEMOS_ENV", "").strip().lower() == "production"
    )


class TamperEvidentLedgerService:
    """Partitioned, idempotent, tamper-evident security event ledger."""

    def __init__(self, signing_secret: str | None = None) -> None:
        self._lock = threading.RLock()
        configured = signing_secret or os.getenv("KSHEMOS_LEDGER_HMAC_KEY")
        if not configured:
            if _strict_mode():
                raise RuntimeError(
                    "KSHEMOS_LEDGER_HMAC_KEY must be configured for tamper-evident checkpoints"
                )
            configured = _DEV_FALLBACK_LEDGER_KEY
        self._signing_secret = configured.encode("utf-8")
        self._partitions: dict[tuple[str, str], list[LedgerEntry]] = {}
        self._seen_events: dict[tuple[str, str], LedgerEntry] = {}
        self._checkpoints: dict[tuple[str, str], list[LedgerCheckpoint]] = {}

    @staticmethod
    def _compute_digest(
        *,
        event_id: str,
        tenant_id: str,
        partition_key: str,
        actor: str,
        event_type: str,
        occurred_at: str,
        schema_version: str,
        payload: dict[str, Any],
        prev_digest: str,
    ) -> str:
        envelope = {
            "event_id": event_id,
            "tenant_id": tenant_id,
            "partition_key": partition_key,
            "actor": actor,
            "event_type": event_type,
            "occurred_at": occurred_at,
            "schema_version": schema_version,
            "payload": payload,
            "prev_digest": prev_digest,
        }
        return hashlib.sha256(canonical_serialize(envelope)).hexdigest()

    def _sign_head(self, tenant_id: str, partition_key: str, head_sequence: int, head_digest: str) -> str:
        msg = f"{tenant_id}|{partition_key}|{head_sequence}|{head_digest}".encode("utf-8")
        return hmac.new(self._signing_secret, msg, hashlib.sha256).hexdigest()

    def append_event(
        self,
        *,
        event_id: str,
        tenant_id: str,
        partition_key: str,
        actor: str,
        event_type: str,
        occurred_at: str,
        payload: dict[str, Any],
        schema_version: str = "1.0",
    ) -> dict[str, Any]:
        if not event_id or not tenant_id or not partition_key:
            raise ValueError("event_id, tenant_id, and partition_key are required")
        with self._lock:
            dedup_key = (tenant_id, event_id)
            if dedup_key in self._seen_events:
                return {"idempotent": True, "entry": asdict(self._seen_events[dedup_key])}
            part_key = (tenant_id, partition_key)
            chain = self._partitions.setdefault(part_key, [])
            prev_digest = chain[-1].digest if chain else "0" * 64
            digest = self._compute_digest(
                event_id=event_id,
                tenant_id=tenant_id,
                partition_key=partition_key,
                actor=actor,
                event_type=event_type,
                occurred_at=occurred_at,
                schema_version=schema_version,
                payload=payload,
                prev_digest=prev_digest,
            )
            entry = LedgerEntry(
                sequence=len(chain) + 1,
                event_id=event_id,
                tenant_id=tenant_id,
                partition_key=partition_key,
                actor=actor,
                event_type=event_type,
                occurred_at=occurred_at,
                ingested_at=datetime.now(timezone.utc).isoformat(),
                schema_version=schema_version,
                payload=dict(payload),
                prev_digest=prev_digest,
                digest=digest,
            )
            chain.append(entry)
            self._seen_events[dedup_key] = entry
            return {"idempotent": False, "entry": asdict(entry)}

    def create_checkpoint(self, *, tenant_id: str, partition_key: str) -> dict[str, Any]:
        with self._lock:
            chain = self._partitions.get((tenant_id, partition_key), [])
            if not chain:
                raise LookupError("Cannot create checkpoint for empty partition")
            head = chain[-1]
            sig = self._sign_head(tenant_id, partition_key, head.sequence, head.digest)
            cp = LedgerCheckpoint(
                checkpoint_id=f"CHK-{uuid.uuid4().hex[:10].upper()}",
                tenant_id=tenant_id,
                partition_key=partition_key,
                head_sequence=head.sequence,
                head_digest=head.digest,
                signature=sig,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            self._checkpoints.setdefault((tenant_id, partition_key), []).append(cp)
            return asdict(cp)

    def verify_partition(
        self,
        *,
        tenant_id: str,
        partition_key: str,
        start_seq: int = 1,
        end_seq: Optional[int] = None,
    ) -> dict[str, Any]:
        with self._lock:
            chain = self._partitions.get((tenant_id, partition_key), [])
            if not chain:
                return {"valid": True, "checked": 0, "first_invalid_sequence": None}
            upper = end_seq if end_seq is not None else len(chain)
            expected_prev = "0" * 64 if start_seq <= 1 else chain[start_seq - 2].digest
            checked = 0
            for idx in range(max(0, start_seq - 1), min(upper, len(chain))):
                entry = chain[idx]
                if entry.prev_digest != expected_prev:
                    return {"valid": False, "checked": checked, "first_invalid_sequence": entry.sequence, "reason": "prev_digest_mismatch"}
                recomputed = self._compute_digest(
                    event_id=entry.event_id,
                    tenant_id=entry.tenant_id,
                    partition_key=entry.partition_key,
                    actor=entry.actor,
                    event_type=entry.event_type,
                    occurred_at=entry.occurred_at,
                    schema_version=entry.schema_version,
                    payload=entry.payload,
                    prev_digest=entry.prev_digest,
                )
                if recomputed != entry.digest:
                    return {"valid": False, "checked": checked, "first_invalid_sequence": entry.sequence, "reason": "digest_mismatch"}
                expected_prev = entry.digest
                checked += 1
            return {"valid": True, "checked": checked, "first_invalid_sequence": None}

    def list_entries(self, *, tenant_id: str, partition_key: str, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        with self._lock:
            chain = self._partitions.get((tenant_id, partition_key), [])
            sliced = chain[offset : offset + limit]
            return {"total": len(chain), "offset": offset, "limit": limit, "entries": [asdict(e) for e in sliced]}

    def list_checkpoints(self, *, tenant_id: str, partition_key: str) -> list[dict[str, Any]]:
        with self._lock:
            return [asdict(c) for c in self._checkpoints.get((tenant_id, partition_key), [])]


tamper_evident_ledger = TamperEvidentLedgerService()
