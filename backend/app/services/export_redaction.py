"""Configurable evidence export redaction profiles and preflight review service."""
from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any

SUPPORTED_FORMATS = {"json", "csv", "pdf", "txt"}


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


class ExportRedactionService:
    """Applies deterministic, non-mutating redaction profiles with preflight review."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._profiles = dict(DEFAULT_PROFILES)
        self._audit_log: list[dict[str, Any]] = []

    @staticmethod
    def _mask_value(val: Any) -> str:
        text = str(val or "")
        if len(text) <= 4:
            return "****"
        return f"{'*' * (len(text) - 4)}{text[-4:]}"

    def preflight(self, *, profile_id: str, file_format: str, metadata: dict[str, Any]) -> dict[str, Any]:
        fmt = file_format.lower().strip()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported export format '{file_format}'; fail-closed")
        profile = self._profiles.get(profile_id)
        if not profile:
            raise KeyError(f"Redaction profile '{profile_id}' not found")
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
    ) -> dict[str, Any]:
        if not confirmed:
            raise ValueError("Preflight confirmation is required before generating export")
        plan = self.preflight(profile_id=profile_id, file_format=file_format, metadata=metadata)
        profile = self._profiles[profile_id]
        redacted = copy.deepcopy(metadata)
        for field in profile.remove_fields:
            redacted.pop(field, None)
        for field in profile.mask_fields:
            if field in redacted:
                redacted[field] = self._mask_value(redacted[field])

        manifest = {
            "export_id": f"EXP-{uuid.uuid4().hex[:10].upper()}",
            "profile_id": profile.profile_id,
            "profile_version": profile.version,
            "removed_fields": plan["will_remove"],
            "masked_fields": plan["will_mask"],
            "generated_by": actor_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._audit_log.append(manifest)
        return {"manifest": manifest, "redacted_metadata": redacted}

    @staticmethod
    def _require_export_manager(principal) -> None:
        from fastapi import HTTPException
        if getattr(principal, "role", None) not in {"commander", "command_officer", "admin"}:
            raise HTTPException(status_code=403, detail="Access forbidden")

    def preflight_authorized(self, *, principal, **kwargs) -> dict[str, Any]:
        """Build a redaction preview with actor attribution from verified identity."""
        self._require_export_manager(principal)
        plan = self.preflight(**kwargs)
        return {**plan, "actor": principal.subject}

    def generate_redacted_export_authorized(self, *, principal, confirmed: bool, **kwargs) -> dict[str, Any]:
        """Generate an export only for an authorized command-level principal."""
        self._require_export_manager(principal)
        return self.generate_redacted_export(
            **kwargs,
            actor_id=principal.subject,
            confirmed=confirmed,
        )



export_redaction_service = ExportRedactionService()
