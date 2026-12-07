"""DPDP Act 2023 automated retention TTL enforcer & cryptographic erasure pipeline."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

RETENTION_TTL_DAYS: dict[str, int] = {
    "ephemeral_otp": 7,
    "closed_triage": 30,
    "active_fir": 365,
}


def _keystream(dek: bytes, nonce: bytes, length: int) -> bytes:
    blocks = bytearray()
    counter = 0
    while len(blocks) < length:
        blocks.extend(hmac.new(dek, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(blocks[:length])


def _encrypt_with_dek(dek: bytes, plaintext: str) -> str:
    nonce = secrets.token_bytes(16)
    raw = plaintext.encode("utf-8")
    ks = _keystream(dek, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, ks))
    return base64.urlsafe_b64encode(nonce + cipher).decode("ascii")


def _decrypt_with_dek(dek: bytes, token: str) -> str:
    blob = base64.urlsafe_b64decode(token.encode("ascii"))
    nonce, cipher = blob[:16], blob[16:]
    ks = _keystream(dek, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, ks)).decode("utf-8")


@dataclass
class RetentionRecord:
    record_id: str
    category: str
    created_at: datetime
    expires_at: datetime
    legal_hold: bool
    ciphertext_pii: str
    erased: bool = False
    erasure_receipt_sha256: str | None = None


class DPDPRetentionEnforcer:
    """Manages per-incident DEKs, legal holds, and cryptographic erasure sweeps."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, RetentionRecord] = {}
        self._deks: dict[str, bytes] = {}

    def register_record(
        self,
        *,
        record_id: str,
        category: str,
        pii_payload: str,
        legal_hold: bool = False,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        ttl_days = RETENTION_TTL_DAYS.get(category, 30)
        created = created_at or datetime.now(timezone.utc)
        expires = created + timedelta(days=ttl_days)
        dek = secrets.token_bytes(32)
        ciphertext = _encrypt_with_dek(dek, pii_payload)

        rec = RetentionRecord(
            record_id=record_id,
            category=category,
            created_at=created,
            expires_at=expires,
            legal_hold=legal_hold,
            ciphertext_pii=ciphertext,
        )
        with self._lock:
            self._deks[record_id] = dek
            self._records[record_id] = rec
        return {
            "record_id": record_id,
            "category": category,
            "expires_at": expires.isoformat(),
            "legal_hold": legal_hold,
        }

    def set_legal_hold(self, record_id: str, legal_hold: bool) -> dict[str, Any]:
        with self._lock:
            if record_id not in self._records:
                raise KeyError(f"Unknown record_id: {record_id}")
            self._records[record_id].legal_hold = legal_hold
            return {"record_id": record_id, "legal_hold": legal_hold}

    def reveal_pii(self, record_id: str) -> str:
        with self._lock:
            rec = self._records.get(record_id)
            dek = self._deks.get(record_id)
            if rec is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            if rec.erased or dek is None:
                raise PermissionError(f"Record {record_id} has been cryptographically erased")
            return _decrypt_with_dek(dek, rec.ciphertext_pii)

    def sweep(self, *, dry_run: bool = False, now: datetime | None = None) -> dict[str, Any]:
        current_time = now or datetime.now(timezone.utc)
        candidates: list[str] = []
        skipped_legal_hold: list[str] = []
        erased_receipts: list[dict[str, str]] = []

        with self._lock:
            for rid, rec in self._records.items():
                if rec.erased:
                    continue
                if rec.expires_at > current_time:
                    continue
                if rec.legal_hold:
                    skipped_legal_hold.append(rid)
                    continue
                candidates.append(rid)
                if not dry_run:
                    self._deks.pop(rid, None)
                    rec.erased = True
                    receipt = hashlib.sha256(
                        f"ERASED:{rid}:{current_time.isoformat()}".encode("utf-8")
                    ).hexdigest()
                    rec.erasure_receipt_sha256 = receipt
                    erased_receipts.append({"record_id": rid, "erasure_receipt_sha256": receipt})

        return {
            "dry_run": dry_run,
            "candidate_count": len(candidates),
            "candidates": candidates,
            "skipped_legal_hold": skipped_legal_hold,
            "erased_count": len(erased_receipts),
            "erasure_receipts": erased_receipts,
        }


dpdp_retention_enforcer = DPDPRetentionEnforcer()
