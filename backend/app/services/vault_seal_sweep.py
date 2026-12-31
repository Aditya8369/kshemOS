"""Evidence vault sealing registry & periodic SHA-256 integrity sweep."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from typing import Any


class SealedEvidenceError(RuntimeError):
    """Raised when attempting to mutate a sealed evidence item."""


class VaultSealRegistry:
    """Thread-safe registry tracking sealed evidence digests and running integrity sweeps."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, dict[str, Any]] = {}

    def reset(self) -> None:
        with self._lock:
            self._records.clear()

    @staticmethod
    def _digest(payload: str) -> str:
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def seal_item(self, evidence_id: str, *, content: str, sealed_by: str) -> dict[str, Any]:
        eid = (evidence_id or "").strip()
        if not eid:
            raise ValueError("evidence_id is required")
        with self._lock:
            existing = self._records.get(eid)
            if existing is not None and existing["sealed"]:
                raise SealedEvidenceError(f"Evidence '{eid}' is already sealed")
            digest = self._digest(content)
            now = int(time.time() * 1000)
            rec = {
                "evidence_id": eid,
                "content": content,
                "sha256": digest,
                "sealed": True,
                "sealed_by": sealed_by,
                "sealed_at_ms": now,
            }
            self._records[eid] = rec
            return {k: v for k, v in rec.items() if k != "content"}

    def update_item(self, evidence_id: str, *, new_content: str) -> dict[str, Any]:
        eid = (evidence_id or "").strip()
        with self._lock:
            rec = self._records.get(eid)
            if rec is not None and rec["sealed"]:
                raise SealedEvidenceError(f"Cannot mutate sealed evidence '{eid}'")
            rec = {
                "evidence_id": eid,
                "content": new_content,
                "sha256": self._digest(new_content),
                "sealed": False,
                "sealed_by": None,
                "sealed_at_ms": None,
            }
            self._records[eid] = rec
            return {k: v for k, v in rec.items() if k != "content"}

    def run_integrity_sweep(self) -> dict[str, Any]:
        """Recompute SHA-256 digests for all sealed artifacts without mutating tampered records."""
        checked_at = int(time.time() * 1000)
        verified_count = 0
        tampered_ids: list[str] = []

        with self._lock:
            for eid in sorted(self._records.keys()):
                rec = self._records[eid]
                if not rec["sealed"]:
                    continue
                recomputed = self._digest(rec["content"])
                if hmac.compare_digest(recomputed, rec["sha256"]):
                    verified_count += 1
                else:
                    tampered_ids.append(eid)

        return {
            "checked_at_ms": checked_at,
            "verified_count": verified_count,
            "tampered_count": len(tampered_ids),
            "tampered_ids": tampered_ids,
            "all_intact": len(tampered_ids) == 0,
            "records_modified": False,
        }


vault_seal_registry = VaultSealRegistry()
