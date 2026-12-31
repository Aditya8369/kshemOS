"""DPDP Act 2023 durable retention TTL enforcer, legal-hold barrier & crypto-shredding ledger."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, create_engine, or_, select, update
from sqlalchemy.orm import sessionmaker

from app.services.dpdp_retention_models import (
    DPDPErasureTombstoneRow,
    DPDPLegalHoldRow,
    DPDPRetentionRow,
)
from app.services.persistence import Base, get_session

RETENTION_TTL_DAYS: dict[str, int] = {
    "ephemeral_otp": 7,
    "closed_triage": 30,
    "active_fir": 365,
}
POLICY_VERSION = "dpdp-2023-v1"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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


def _target_digest(record_id: str, category: str) -> str:
    return hashlib.sha256(f"{POLICY_VERSION}:{record_id}:{category}".encode("utf-8")).hexdigest()


def _receipt_digest(record_id: str, erased_at: datetime) -> str:
    return hashlib.sha256(f"ERASED:{record_id}:{_ensure_utc(erased_at).isoformat()}".encode("utf-8")).hexdigest()


class DPDPRetentionEnforcer:
    """Durable, lease-coordinated DPDP retention orchestrator with tombstone verification."""

    def __init__(
        self,
        database_url: str | None = None,
        retention_ttl_days: dict[str, int] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.retention_ttl_days = dict(
            RETENTION_TTL_DAYS if retention_ttl_days is None else retention_ttl_days
        )

        if any(
            not isinstance(days, int) or isinstance(days, bool) or days < 1
            for days in self.retention_ttl_days.values()
        ):
            raise ValueError("Retention periods must be positive integers")

        self._database_url = database_url
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(
                bind=self._engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        if self._engine is not None:
            Base.metadata.create_all(
                bind=self._engine,
                tables=[
                    DPDPRetentionRow.__table__,
                    DPDPLegalHoldRow.__table__,
                    DPDPErasureTombstoneRow.__table__,
                ],
            )
            self._schema_ready = True
            return
        if not self._schema_ready:
            with self._lock:
                if not self._schema_ready:
                    with get_session() as session:
                        Base.metadata.create_all(
                            bind=session.get_bind(),
                            tables=[
                                DPDPRetentionRow.__table__,
                                DPDPLegalHoldRow.__table__,
                                DPDPErasureTombstoneRow.__table__,
                            ],
                        )
                    self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    def get_retention_policy(self, tenant_id: str = "default") -> dict[str, int]:
        """Return the retention policy configured for a tenant."""
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id must not be empty")
        return dict(
            getattr(self, "_tenant_retention_policies", {}).get(
                tenant_id, self.retention_ttl_days
            )
        )

    def set_retention_policy(
        self, tenant_id: str, policies: dict[str, int]
    ) -> dict[str, int]:
        """Configure validated category retention periods for a tenant."""
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id must not be empty")
        if not policies:
            raise ValueError("At least one retention category is required")
        if any(
            not isinstance(days, int) or isinstance(days, bool) or days < 1
            for days in policies.values()
        ):
            raise ValueError("Retention periods must be positive integers")

        with self._lock:
            if not hasattr(self, "_tenant_retention_policies"):
                self._tenant_retention_policies = {}
            self._tenant_retention_policies[tenant_id] = dict(policies)
        return dict(policies)

    def register_record(
        self,
        *,
        record_id: str,
        category: str,
        pii_payload: str,
        legal_hold: bool = False,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        ttl_days = self.retention_ttl_days.get(category, 30)
        created = _ensure_utc(created_at or datetime.now(timezone.utc))
        expires = created + timedelta(days=ttl_days)
        dek = secrets.token_bytes(32)
        dek_b64 = base64.b64encode(dek).decode("ascii")
        ciphertext = _encrypt_with_dek(dek, pii_payload)
        now = datetime.now(timezone.utc)
        initial_status = "LEGAL_HOLD_BLOCKED" if legal_hold else "ACTIVE"

        with self._lock, self._open_session() as session:
            existing = session.get(DPDPRetentionRow, record_id)
            if existing is None:
                row = DPDPRetentionRow(
                    record_id=record_id,
                    category=category,
                    status=initial_status,
                    created_at=created,
                    expires_at=expires,
                    legal_hold=legal_hold,
                    ciphertext_pii=ciphertext,
                    dek_b64=dek_b64,
                    erased=False,
                    version=1,
                    updated_at=now,
                )
                session.add(row)
            else:
                if existing.erased:
                    raise PermissionError(f"Record {record_id} has been cryptographically erased")
                existing.category = category
                existing.created_at = created
                existing.expires_at = expires
                existing.legal_hold = legal_hold
                existing.status = initial_status
                existing.ciphertext_pii = ciphertext
                existing.dek_b64 = dek_b64
                existing.version += 1
                existing.updated_at = now
            session.commit()

        return {
            "record_id": record_id,
            "category": category,
            "status": initial_status,
            "expires_at": expires.isoformat(),
            "legal_hold": legal_hold,
        }

    def _has_active_hold(self, session, row: DPDPRetentionRow) -> bool:
        if row.legal_hold:
            return True
        stmt = select(DPDPLegalHoldRow.id).where(
            and_(DPDPLegalHoldRow.record_id == row.record_id, DPDPLegalHoldRow.active.is_(True))
        ).limit(1)
        return session.execute(stmt).first() is not None

    def set_legal_hold(self, record_id: str, legal_hold: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            if row.erased:
                raise PermissionError(f"Record {record_id} has been cryptographically erased")
            row.legal_hold = legal_hold
            row.status = "LEGAL_HOLD_BLOCKED" if legal_hold else "ACTIVE"
            row.lease_owner = None
            row.lease_expires_at = None
            row.version += 1
            row.updated_at = now
            session.commit()
            return {"record_id": record_id, "legal_hold": legal_hold, "status": row.status}

    def place_legal_hold(
        self,
        *,
        record_id: str,
        hold_id: str,
        reason: str = "",
        actor_id: str = "system",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            if row.erased:
                raise PermissionError(f"Record {record_id} has been cryptographically erased")

            hold = session.execute(
                select(DPDPLegalHoldRow).where(
                    and_(DPDPLegalHoldRow.record_id == record_id, DPDPLegalHoldRow.hold_id == hold_id)
                )
            ).scalar_one_or_none()
            if hold is None:
                session.add(
                    DPDPLegalHoldRow(
                        record_id=record_id,
                        hold_id=hold_id,
                        reason=reason,
                        actor_id=actor_id,
                        active=True,
                        placed_at=now,
                    )
                )
            else:
                hold.active = True
                hold.reason = reason or hold.reason
                hold.actor_id = actor_id
                hold.released_at = None

            row.legal_hold = True
            row.status = "LEGAL_HOLD_BLOCKED"
            row.lease_owner = None
            row.lease_expires_at = None
            row.version += 1
            row.updated_at = now
            session.commit()
            return {"record_id": record_id, "hold_id": hold_id, "active": True, "status": row.status}

    def release_legal_hold(
        self,
        *,
        record_id: str,
        hold_id: str,
        actor_id: str = "system",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            hold = session.execute(
                select(DPDPLegalHoldRow).where(
                    and_(DPDPLegalHoldRow.record_id == record_id, DPDPLegalHoldRow.hold_id == hold_id)
                )
            ).scalar_one_or_none()
            if hold is None:
                raise KeyError(f"Unknown hold_id: {hold_id}")
            hold.active = False
            hold.actor_id = actor_id
            hold.released_at = now
            session.flush()

            remaining_active = session.execute(
                select(DPDPLegalHoldRow.id).where(
                    and_(DPDPLegalHoldRow.record_id == record_id, DPDPLegalHoldRow.active.is_(True))
                ).limit(1)
            ).first()
            row.legal_hold = remaining_active is not None
            if not row.erased:
                row.status = "LEGAL_HOLD_BLOCKED" if row.legal_hold else "ACTIVE"
            row.version += 1
            row.updated_at = now
            session.commit()
            return {"record_id": record_id, "hold_id": hold_id, "active": False, "legal_hold": row.legal_hold}

    def claim_erasure_job(
        self,
        *,
        record_id: str,
        lease_owner: str,
        lease_seconds: int = 30,
        now: datetime | None = None,
    ) -> bool:
        """Atomically claim a record for erasure using optimistic CAS and lease expiry."""
        current_time = _ensure_utc(now or datetime.now(timezone.utc))
        lease_until = current_time + timedelta(seconds=max(1, lease_seconds))
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None or row.erased:
                return False
            if self._has_active_hold(session, row):
                return False
            if _ensure_utc(row.expires_at) > current_time:
                return False
            if (
                row.status == "SHREDDING"
                and row.lease_expires_at is not None
                and _ensure_utc(row.lease_expires_at) > current_time
                and row.lease_owner != lease_owner
            ):
                return False
            result = session.execute(
                update(DPDPRetentionRow)
                .where(
                    and_(
                        DPDPRetentionRow.record_id == record_id,
                        DPDPRetentionRow.version == row.version,
                        DPDPRetentionRow.erased.is_(False),
                        DPDPRetentionRow.legal_hold.is_(False),
                    )
                )
                .values(
                    status="SHREDDING",
                    lease_owner=lease_owner,
                    lease_expires_at=lease_until,
                    version=row.version + 1,
                    updated_at=current_time,
                )
            )
            session.commit()
            return (result.rowcount or 0) == 1

    def reveal_pii(self, record_id: str) -> str:
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            if row.erased or not row.dek_b64:
                raise PermissionError(f"Record {record_id} has been cryptographically erased")
            dek = base64.b64decode(row.dek_b64.encode("ascii"))
            return _decrypt_with_dek(dek, row.ciphertext_pii)

    def sweep(
        self,
        *,
        dry_run: bool = False,
        now: datetime | None = None,
        actor_id: str = "system",
        lease_owner: str = "sweeper-default",
    ) -> dict[str, Any]:
        current_time = _ensure_utc(now or datetime.now(timezone.utc))
        candidates: list[str] = []
        skipped_legal_hold: list[str] = []
        erased_receipts: list[dict[str, str]] = []

        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(DPDPRetentionRow).where(
                    and_(
                        DPDPRetentionRow.erased.is_(False),
                        or_(
                            DPDPRetentionRow.status.in_(["ACTIVE", "ELIGIBLE", "LEGAL_HOLD_BLOCKED", "FAILED_RETRYABLE"]),
                            and_(
                                DPDPRetentionRow.status == "SHREDDING",
                                or_(
                                    DPDPRetentionRow.lease_expires_at.is_(None),
                                    DPDPRetentionRow.lease_expires_at <= current_time,
                                ),
                            ),
                        ),
                    )
                )
            ).scalars().all()

            for row in rows:
                if _ensure_utc(row.expires_at) > current_time:
                    continue
                if self._has_active_hold(session, row):
                    skipped_legal_hold.append(row.record_id)
                    if not dry_run and row.status != "LEGAL_HOLD_BLOCKED":
                        row.status = "LEGAL_HOLD_BLOCKED"
                        row.version += 1
                        row.updated_at = current_time
                    continue

                candidates.append(row.record_id)
                if not dry_run:
                    receipt = _receipt_digest(row.record_id, current_time)
                    # Atomic CAS update: guarantees hold safety and single tombstone emission.
                    res = session.execute(
                        update(DPDPRetentionRow)
                        .where(
                            and_(
                                DPDPRetentionRow.record_id == row.record_id,
                                DPDPRetentionRow.version == row.version,
                                DPDPRetentionRow.erased.is_(False),
                                DPDPRetentionRow.legal_hold.is_(False),
                            )
                        )
                        .values(
                            dek_b64=None,
                            erased=True,
                            status="ERASED",
                            erasure_receipt_sha256=receipt,
                            lease_owner=lease_owner,
                            lease_expires_at=None,
                            version=row.version + 1,
                            updated_at=current_time,
                        )
                    )
                    if (res.rowcount or 0) == 1:
                        if session.get(DPDPErasureTombstoneRow, row.record_id) is None:
                            session.add(
                                DPDPErasureTombstoneRow(
                                    record_id=row.record_id,
                                    category=row.category,
                                    policy_version=POLICY_VERSION,
                                    actor_id=actor_id,
                                    target_digest_sha256=_target_digest(row.record_id, row.category),
                                    erasure_receipt_sha256=receipt,
                                    erased_at=current_time,
                                )
                            )
                        erased_receipts.append({"record_id": row.record_id, "erasure_receipt_sha256": receipt})
            if not dry_run:
                session.commit()

        return {
            "dry_run": dry_run,
            "policy_version": POLICY_VERSION,
            "actor_id": actor_id,
            "retention_policy": dict(self.retention_ttl_days),
            "candidate_count": len(candidates),
            "candidates": candidates,
            "skipped_legal_hold": skipped_legal_hold,
            "erased_count": len(erased_receipts),
            "erasure_receipts": erased_receipts,
        }

    def verify_erasure(self, record_id: str) -> dict[str, Any]:
        """Confirm zero live DEK material remains and return the immutable zero-PII tombstone."""
        with self._lock, self._open_session() as session:
            row = session.get(DPDPRetentionRow, record_id)
            if row is None:
                raise KeyError(f"Unknown record_id: {record_id}")
            tombstone = session.get(DPDPErasureTombstoneRow, record_id)
            key_material_present = row.dek_b64 is not None
            return {
                "record_id": record_id,
                "status": row.status,
                "erased": row.erased,
                "key_material_present": key_material_present,
                "verified": bool(row.erased and not key_material_present and tombstone is not None),
                "tombstone": (
                    {
                        "record_id": tombstone.record_id,
                        "category": tombstone.category,
                        "policy_version": tombstone.policy_version,
                        "actor_id": tombstone.actor_id,
                        "target_digest_sha256": tombstone.target_digest_sha256,
                        "erasure_receipt_sha256": tombstone.erasure_receipt_sha256,
                        "erased_at": _ensure_utc(tombstone.erased_at).isoformat(),
                    }
                    if tombstone is not None
                    else None
                ),
            }

    def get_compliance_report(
        self,
        *,
        warning_days: int = 7,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Report upcoming expirations, expired records, and legal-hold exclusions."""
        if isinstance(warning_days, bool) or not isinstance(warning_days, int) or warning_days < 0:
            raise ValueError("warning_days must be a non-negative integer")

        current_time = _ensure_utc(now or datetime.now(timezone.utc))
        warning_cutoff = current_time + timedelta(days=warning_days)
        expiring = []
        expired = []
        held = []
        erased = []

        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(DPDPRetentionRow).order_by(DPDPRetentionRow.expires_at)
            ).scalars().all()

            for row in rows:
                expires_at = _ensure_utc(row.expires_at)
                item = {
                    "record_id": row.record_id,
                    "category": row.category,
                    "created_at": _ensure_utc(row.created_at).isoformat(),
                    "expires_at": expires_at.isoformat(),
                    "days_remaining": (expires_at - current_time).total_seconds() / 86400,
                    "status": row.status,
                }

                if row.erased:
                    erased.append(item)
                elif self._has_active_hold(session, row):
                    held.append(item)
                elif expires_at <= current_time:
                    expired.append(item)
                elif expires_at <= warning_cutoff:
                    expiring.append(item)

        return {
            "generated_at": current_time.isoformat(),
            "warning_days": warning_days,
            "upcoming_expirations": expiring,
            "expired_records": expired,
            "legal_hold_exclusions": held,
            "erased_records": erased,
            "counts": {
                "upcoming_expirations": len(expiring),
                "expired_records": len(expired),
                "legal_hold_exclusions": len(held),
                "erased_records": len(erased),
            },
        }

    def list_tombstones(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(DPDPErasureTombstoneRow)
                .order_by(DPDPErasureTombstoneRow.erased_at.desc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "record_id": r.record_id,
                    "category": r.category,
                    "policy_version": r.policy_version,
                    "actor_id": r.actor_id,
                    "target_digest_sha256": r.target_digest_sha256,
                    "erasure_receipt_sha256": r.erasure_receipt_sha256,
                    "erased_at": _ensure_utc(r.erased_at).isoformat(),
                }
                for r in rows
            ]


dpdp_retention_enforcer = DPDPRetentionEnforcer()

# ---------------------------------------------------------------------------
# Reversible PII Token Vault (Encrypted DEK Storage)
# ---------------------------------------------------------------------------
_TOKEN_VAULT_DEK: bytes = hashlib.sha256(b"kshemOS-dpdp-2023-token-vault-dek").digest()
_TOKEN_VAULT_STORE: dict[str, str] = {}
_TOKEN_VAULT_LOCK = threading.RLock()


def store_pii_token_mapping(token: str, raw_value: str) -> None:
    """Encrypt and store a deterministic PII token -> raw value mapping."""
    encrypted = _encrypt_with_dek(_TOKEN_VAULT_DEK, raw_value)
    with _TOKEN_VAULT_LOCK:
        _TOKEN_VAULT_STORE[token] = encrypted


def retrieve_pii_token_mapping(token: str) -> str | None:
    """Decrypt and return the raw PII value for a token, if present."""
    with _TOKEN_VAULT_LOCK:
        encrypted = _TOKEN_VAULT_STORE.get(token)
    if not encrypted:
        return None
    return _decrypt_with_dek(_TOKEN_VAULT_DEK, encrypted)
