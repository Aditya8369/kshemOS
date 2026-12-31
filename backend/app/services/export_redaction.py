"""Persistent evidence export redaction profiles, PII scrub gate & export receipt ledger."""
from __future__ import annotations

import copy
import hashlib
import hmac
import os
import json
import re
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.export_redaction_models import RedactionExportReceiptRow, RedactionProfileRow
from app.services.persistence import Base, get_session

SUPPORTED_FORMATS = {"json", "csv", "pdf", "txt"}
FORENSIC_MANIFEST_VERSION = "1.0"
FORENSIC_EXPORT_VERSION = "1.0"


def _manifest_signing_key() -> bytes | None:
    """Read signing credentials from the environment, never from the export."""
    value = os.environ.get("FORENSIC_MANIFEST_SIGNING_KEY")
    return value.encode("utf-8") if value else None


def _manifest_payload(manifest: dict[str, Any]) -> bytes:
    unsigned = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")


def _sign_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    key = _manifest_signing_key()
    if key is None:
        return {"algorithm": "HMAC-SHA256", "value": None}
    digest = hmac.new(key, _manifest_payload(manifest), hashlib.sha256).hexdigest()
    return {"algorithm": "HMAC-SHA256", "value": digest}

_RESIDUAL_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aadhaar", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("phone", re.compile(r"(?<!\*)(?:\+91[\s-]?)?[6-9]\d{9}\b")),
    ("upi", re.compile(r"\b[a-zA-Z0-9._-]{2,}@(?:okaxis|okicici|oksbi|okhdfcbank|ybl|paytm|upi)\b", re.I)),
]


class ResidualPIILeakageError(ValueError):
    """Raised when unredacted PII tokens survive export redaction."""


@dataclass
class RedactionProfile:
    profile_id: str
    version: str
    purpose: str
    remove_fields: list[str]
    mask_fields: list[str]


DEFAULT_PROFILES: dict[str, RedactionProfile] = {
    "inter_agency_brief": RedactionProfile(
        profile_id="inter_agency_brief",
        version="1.0",
        purpose="Inter-agency coordination without citizen PII",
        remove_fields=["aadhaar", "pan", "raw_transcript"],
        mask_fields=["phone", "email", "bank_account"],
    ),
    "court_disclosure": RedactionProfile(
        profile_id="court_disclosure",
        version="1.0",
        purpose="Judicial disclosure preserving masked identifiers",
        remove_fields=["internal_notes"],
        mask_fields=["aadhaar", "phone"],
    ),
}


def _scan_residual_pii(metadata: dict[str, Any]) -> None:
    serialized = json.dumps(metadata, sort_keys=True, default=str)
    for label, pattern in _RESIDUAL_PII_PATTERNS:
        if pattern.search(serialized):
            raise ResidualPIILeakageError(f"Post-redaction gate blocked export: residual {label} detected")


class ExportRedactionService:
    """Durable, version-pinned redaction profiles with post-redaction PII gate and receipt ledger."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [RedactionProfileRow.__table__, RedactionExportReceiptRow.__table__]
        if self._engine is not None and self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            if self._engine is not None:
                Base.metadata.create_all(bind=self._engine, tables=tables)
            else:
                try:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                except RuntimeError:
                    self._engine = create_engine(
                        "sqlite:///:memory:",
                        connect_args={"check_same_thread": False},
                        poolclass=StaticPool,
                        future=True,
                    )
                    self._session_factory = sessionmaker(
                        bind=self._engine,
                        autoflush=False,
                        autocommit=False,
                        expire_on_commit=False,
                    )
                    Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True
            self._seed_defaults()

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    def _seed_defaults(self) -> None:
        now = datetime.now(timezone.utc)
        session = self._session_factory() if self._session_factory is not None else get_session()
        with session:
            for prof in DEFAULT_PROFILES.values():
                exists = session.execute(
                    select(RedactionProfileRow.id).where(
                        and_(
                            RedactionProfileRow.tenant_id == "global",
                            RedactionProfileRow.profile_id == prof.profile_id,
                            RedactionProfileRow.version_num == 1,
                        )
                    ).limit(1)
                ).first()
                if exists is None:
                    session.add(
                        RedactionProfileRow(
                            tenant_id="global",
                            profile_id=prof.profile_id,
                            version=prof.version,
                            version_num=1,
                            purpose=prof.purpose,
                            remove_fields=list(prof.remove_fields),
                            mask_fields=list(prof.mask_fields),
                            created_at=now,
                        )
                    )
            session.commit()

    def save_profile(
        self,
        *,
        tenant_id: str,
        profile_id: str,
        purpose: str,
        remove_fields: list[str],
        mask_fields: list[str],
    ) -> dict[str, Any]:
        """Create an immutable new monotonic version of a tenant-scoped redaction profile."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            latest = session.execute(
                select(RedactionProfileRow)
                .where(
                    and_(
                        RedactionProfileRow.tenant_id == tenant_id,
                        RedactionProfileRow.profile_id == profile_id,
                    )
                )
                .order_by(RedactionProfileRow.version_num.desc())
                .limit(1)
            ).scalar_one_or_none()
            next_num = (latest.version_num + 1) if latest else 1
            version_str = f"{next_num}.0"
            row = RedactionProfileRow(
                tenant_id=tenant_id,
                profile_id=profile_id,
                version=version_str,
                version_num=next_num,
                purpose=purpose.strip(),
                remove_fields=sorted(set(remove_fields)),
                mask_fields=sorted(set(mask_fields) - set(remove_fields)),
                created_at=now,
            )
            session.add(row)
            session.commit()
            return {
                "tenant_id": row.tenant_id,
                "profile_id": row.profile_id,
                "version": row.version,
                "version_num": row.version_num,
                "purpose": row.purpose,
                "remove_fields": list(row.remove_fields),
                "mask_fields": list(row.mask_fields),
            }

    def _resolve_profile(self, session, *, profile_id: str, tenant_id: str) -> RedactionProfileRow:
        row = session.execute(
            select(RedactionProfileRow)
            .where(
                and_(
                    RedactionProfileRow.tenant_id == tenant_id,
                    RedactionProfileRow.profile_id == profile_id,
                )
            )
            .order_by(RedactionProfileRow.version_num.desc())
            .limit(1)
        ).scalar_one_or_none()
        if row is None and tenant_id != "global":
            row = session.execute(
                select(RedactionProfileRow)
                .where(
                    and_(
                        RedactionProfileRow.tenant_id == "global",
                        RedactionProfileRow.profile_id == profile_id,
                    )
                )
                .order_by(RedactionProfileRow.version_num.desc())
                .limit(1)
            ).scalar_one_or_none()
        if row is None:
            raise KeyError(f"Redaction profile '{profile_id}' not found")
        return row

    @staticmethod
    def _mask_value(val: Any) -> str:
        text = str(val or "")
        if len(text) <= 4:
            return "****"
        return f"{'*' * (len(text) - 4)}{text[-4:]}"

    def preflight(
        self,
        *,
        profile_id: str,
        file_format: str,
        metadata: dict[str, Any],
        tenant_id: str = "global",
    ) -> dict[str, Any]:
        fmt = file_format.lower().strip()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported export format '{file_format}'; fail-closed")
        with self._lock, self._open_session() as session:
            profile = self._resolve_profile(session, profile_id=profile_id, tenant_id=tenant_id)
            removed = [f for f in profile.remove_fields if f in metadata]
            masked = [f for f in profile.mask_fields if f in metadata]
            return {
                "profile_id": profile.profile_id,
                "profile_version": profile.version,
                "purpose": profile.purpose,
                "file_format": fmt,
                "will_remove": removed,
                "will_mask": masked,
            }

    def generate_redacted_export(
        self,
        *,
        profile_id: str,
        file_format: str,
        metadata: dict[str, Any],
        actor_id: str,
        confirmed: bool,
        tenant_id: str = "global",
        enforce_pii_gate: bool = True,
    ) -> dict[str, Any]:
        if not confirmed:
            raise ValueError("Preflight confirmation is required before generating export")
        fmt = file_format.lower().strip()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported export format '{file_format}'; fail-closed")

        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            profile = self._resolve_profile(session, profile_id=profile_id, tenant_id=tenant_id)
            redacted = copy.deepcopy(metadata)
            removed = [f for f in profile.remove_fields if f in redacted]
            masked = [f for f in profile.mask_fields if f in redacted]
            for field in profile.remove_fields:
                redacted.pop(field, None)
            for field in profile.mask_fields:
                if field in redacted:
                    redacted[field] = self._mask_value(redacted[field])

            if enforce_pii_gate:
                _scan_residual_pii(redacted)

            output_digest = hashlib.sha256(
                json.dumps(redacted, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()
            export_id = f"EXP-{uuid.uuid4().hex[:10].upper()}"
            session.add(
                RedactionExportReceiptRow(
                    export_id=export_id,
                    tenant_id=tenant_id,
                    profile_id=profile.profile_id,
                    profile_version=profile.version,
                    file_format=fmt,
                    removed_fields=removed,
                    masked_fields=masked,
                    output_sha256=output_digest,
                    generated_by=actor_id,
                    generated_at=now,
                )
            )
            session.commit()

            artifact_bytes = json.dumps(
                redacted, sort_keys=True, separators=(",", ":"), default=str
            ).encode("utf-8")

            manifest = {
                "manifest_version": FORENSIC_MANIFEST_VERSION,
                "export_version": FORENSIC_EXPORT_VERSION,
                "export_id": export_id,
                "tenant_id": tenant_id,
                "profile_id": profile.profile_id,
                "profile_version": profile.version,
                "file_format": fmt,
                "removed_fields": removed,
                "masked_fields": masked,
                "output_sha256": output_digest,
                "artifacts": [{
                    "artifact_id": f"{export_id}-metadata",
                    "size_bytes": len(artifact_bytes),
                    "sha256": output_digest,
                }],
                "generated_by": actor_id,
                "generated_at": now.isoformat(),
            }
            manifest["signature"] = _sign_manifest(manifest)
            return {"manifest": manifest, "redacted_metadata": redacted}

    @staticmethod
    def verify_manifest(
        manifest: dict[str, Any],
        artifacts: dict[str, bytes],
        *,
        require_signature: bool = True,
    ) -> dict[str, Any]:
        """Verify manifest signature and every declared artifact."""
        if not isinstance(manifest, dict):
            raise ValueError("Malformed forensic manifest")

        version = manifest.get("manifest_version", "1.0")
        if version not in {"1.0"}:
            raise ValueError(f"Unsupported manifest version: {version}")

        declared = manifest.get("artifacts")
        if not isinstance(declared, list):
            raise ValueError("Malformed artifact manifest")

        signature = manifest.get("signature")
        key = _manifest_signing_key()
        signed = bool(
            isinstance(signature, dict)
            and signature.get("algorithm") == "HMAC-SHA256"
            and signature.get("value")
        )

        if require_signature and not signed:
            raise ValueError("Unsigned forensic manifest")

        if signed:
            if key is None:
                raise ValueError("Manifest signing key is not configured")
            expected = hmac.new(
                key, _manifest_payload(manifest), hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(str(signature["value"]), expected):
                raise ValueError("Invalid forensic manifest signature")

        expected_ids = set()
        missing, modified, unexpected = [], [], []

        for item in declared:
            if not isinstance(item, dict):
                raise ValueError("Malformed artifact entry")
            artifact_id = item.get("artifact_id")
            if not isinstance(artifact_id, str) or not artifact_id:
                raise ValueError("Malformed artifact identifier")
            if artifact_id in expected_ids:
                raise ValueError("Duplicate artifact identifier")
            expected_ids.add(artifact_id)

            content = artifacts.get(artifact_id)
            if content is None:
                missing.append(artifact_id)
                continue
            if not isinstance(content, bytes):
                raise ValueError("Artifact content must be bytes")

            digest = hashlib.sha256(content).hexdigest()
            if digest != item.get("sha256") or len(content) != item.get("size_bytes"):
                modified.append(artifact_id)

        unexpected = sorted(set(artifacts) - expected_ids)
        return {
            "valid": not (missing or modified or unexpected),
            "signature_verified": signed,
            "missing_artifacts": missing,
            "modified_artifacts": modified,
            "unexpected_artifacts": unexpected,
        }

    def list_receipts(self, *, tenant_id: str = "global", limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(RedactionExportReceiptRow)
                .where(RedactionExportReceiptRow.tenant_id == tenant_id)
                .order_by(RedactionExportReceiptRow.generated_at.desc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "export_id": r.export_id,
                    "tenant_id": r.tenant_id,
                    "profile_id": r.profile_id,
                    "profile_version": r.profile_version,
                    "file_format": r.file_format,
                    "removed_fields": list(r.removed_fields),
                    "masked_fields": list(r.masked_fields),
                    "output_sha256": r.output_sha256,
                    "generated_by": r.generated_by,
                    "generated_at": r.generated_at.isoformat(),
                }
                for r in rows
            ]

    @staticmethod
    def _require_export_manager(principal) -> None:
        from fastapi import HTTPException
        if getattr(principal, "role", None) not in {"commander", "command_officer", "admin"}:
            raise HTTPException(status_code=403, detail="Access forbidden")

    def preflight_authorized(self, *, principal, **kwargs) -> dict[str, Any]:
        self._require_export_manager(principal)
        plan = self.preflight(**kwargs)
        return {**plan, "actor": principal.subject}

    def generate_redacted_export_authorized(self, *, principal, confirmed: bool, **kwargs) -> dict[str, Any]:
        self._require_export_manager(principal)
        return self.generate_redacted_export(
            **kwargs,
            actor_id=principal.subject,
            confirmed=confirmed,
        )


export_redaction_service = ExportRedactionService()
