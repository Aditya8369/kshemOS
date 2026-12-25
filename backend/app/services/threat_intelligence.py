"""Privacy-preserving threat intelligence exchange with indicator lifecycle management."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import threading
import time
import uuid
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

_lock = threading.RLock()
_records: dict[str, dict] = {}

DEFAULT_TTL_SECONDS = 30 * 24 * 60 * 60
MAX_TTL_SECONDS = 365 * 24 * 60 * 60
ALLOWED_TYPES = {"url", "domain", "phone", "file_hash"}
ALLOWED_STATUSES = {"ACTIVE", "EXPIRED", "REVOKED"}


class IndicatorSubmission(BaseModel):
    indicator_type: str
    value: str = Field(min_length=1, max_length=2048)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    source: str = Field(default="administrator", min_length=1, max_length=100)
    source_reference_url: str | None = Field(default=None, max_length=2048)
    source_reliability: float = Field(default=0.7, ge=0.0, le=1.0)
    ttl_seconds: int = Field(default=DEFAULT_TTL_SECONDS, ge=60, le=MAX_TTL_SECONDS)

    @field_validator("indicator_type")
    @classmethod
    def validate_type(cls, value):
        value = value.strip().lower()
        if value not in ALLOWED_TYPES:
            raise ValueError("Unsupported indicator type")
        return value

    @field_validator("source_reference_url")
    @classmethod
    def validate_source_reference_url(cls, value):
        if value is None or not value.strip():
            return None
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Source reference must be a valid HTTP(S) URL")
        return value.strip()

    @field_validator("value")
    @classmethod
    def validate_value(cls, value, info):
        value = value.strip()
        kind = info.data.get("indicator_type")

        if not kind:
            raise ValueError("Indicator type is required")

        if kind == "file_hash":
            if not re.fullmatch(r"[a-fA-F0-9]{64}", value):
                raise ValueError("File hash must be a SHA-256 digest")

        elif kind == "phone":
            if not re.fullmatch(r"\+?[1-9]\d{7,14}", value):
                raise ValueError("Invalid international phone indicator")

        elif kind == "domain":
            domain = value.rstrip(".").lower()
            if len(domain) > 253 or not re.fullmatch(
                r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
                domain,
            ):
                raise ValueError("Invalid domain indicator")
            value = domain

        elif kind == "url":
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("Invalid HTTP(S) URL indicator")
            value = value.lower()

        return value


def _fingerprint(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}:{value.casefold()}".encode()).hexdigest()


def _public(record: dict) -> dict:
    return {key: value for key, value in record.items() if key != "fingerprint"}


def _audit(record: dict, action: str, actor: str, now: int, details: dict | None = None):
    record.setdefault("lifecycle_history", []).append({
        "event_id": str(uuid.uuid4()),
        "action": action,
        "actor": actor[:100],
        "timestamp": now,
        "details": details or {},
    })


def _expire_locked(now: int) -> None:
    for record in _records.values():
        if record["status"] == "ACTIVE" and record["expires_at"] <= now:
            record["status"] = "EXPIRED"
            record["expired_at"] = now
            _audit(record, "EXPIRED", "system", now)


def publish_indicator(payload: IndicatorSubmission, publisher: str) -> dict:
    now = int(time.time())
    fingerprint = _fingerprint(payload.indicator_type, payload.value)

    with _lock:
        _expire_locked(now)
        existing = _records.get(fingerprint)

        if existing:
            return {"duplicate": True, "indicator": _public(existing)}

        record = {
            "id": str(uuid.uuid4()),
            "fingerprint": fingerprint,
            "indicator_type": payload.indicator_type,
            "value_hash": hashlib.sha256(payload.value.encode()).hexdigest(),
            "confidence": payload.confidence,
            "source_reliability": payload.source_reliability,
            "verification_status": "PENDING",
            "status": "ACTIVE",
            "source": payload.source,
            "source_reference_url": payload.source_reference_url,
            "provenance_status": "COMPLETE" if payload.source_reference_url else "MISSING",
            "collected_at": now,
            "publisher": publisher[:100],
            "created_at": now,
            "expires_at": now + payload.ttl_seconds,
            "expired_at": None,
            "revoked_at": None,
            "reactivated_at": None,
            "lifecycle_history": [],
        }
        _audit(record, "CREATED", publisher, now, {
            "ttl_seconds": payload.ttl_seconds,
            "confidence": payload.confidence,
            "source_reliability": payload.source_reliability,
        })
        _records[fingerprint] = record

        return {"duplicate": False, "indicator": _public(record)}


def export_indicators() -> dict:
    now = int(time.time())

    with _lock:
        _expire_locked(now)
        items = [
            _public(record)
            for record in _records.values()
            if record["status"] == "ACTIVE"
            and record["verification_status"] == "VERIFIED"
        ]

    return {
        "schema_version": "1.0",
        "exported_at": now,
        "count": len(items),
        "indicators": items,
    }


def import_indicators(payload: dict, publisher: str) -> dict:
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0":
        raise ValueError("Unsupported intelligence schema")

    items = payload.get("indicators")
    if not isinstance(items, list) or len(items) > 500:
        raise ValueError("Invalid intelligence batch")

    imported = 0
    duplicates = 0

    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid indicator record")

        kind = item.get("indicator_type")
        value_hash = item.get("value_hash")

        if kind not in ALLOWED_TYPES or not isinstance(value_hash, str):
            raise ValueError("Invalid indicator record")

        if not re.fullmatch(r"[a-f0-9]{64}", value_hash):
            raise ValueError("Invalid indicator fingerprint")
        confidence = item.get("confidence", 0.5)
        reliability = item.get("source_reliability", 0.5)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence must be between 0 and 1")
        if isinstance(reliability, bool) or not isinstance(reliability, (int, float)) or not 0.0 <= reliability <= 1.0:
            raise ValueError("Source reliability must be between 0 and 1")

        fingerprint = hashlib.sha256(
            f"shared:{kind}:{value_hash}".encode()
        ).hexdigest()

        now = int(time.time())

        with _lock:
            _expire_locked(now)

            if fingerprint in _records:
                duplicates += 1
                continue

            ttl = item.get("ttl_seconds", DEFAULT_TTL_SECONDS)
            if not isinstance(ttl, int) or not 60 <= ttl <= MAX_TTL_SECONDS:
                ttl = DEFAULT_TTL_SECONDS

            record = {
                "id": str(uuid.uuid4()),
                "fingerprint": fingerprint,
                "indicator_type": kind,
                "value_hash": value_hash,
                "confidence": float(confidence),
                "source_reliability": float(reliability),
                "verification_status": "PENDING",
                "status": "ACTIVE",
                "source": str(item.get("source", "external-feed"))[:100],
                "publisher": publisher[:100],
                "created_at": now,
                "expires_at": now + ttl,
                "expired_at": None,
                "revoked_at": None,
                "reactivated_at": None,
                "lifecycle_history": [],
            }
            _audit(record, "IMPORTED", publisher, now, {"ttl_seconds": ttl})
            _records[fingerprint] = record
            imported += 1

    return {"imported": imported, "duplicates": duplicates}


def review_indicator(
    indicator_id: str,
    action: str,
    actor: str = "administrator",
    ttl_seconds: int | None = None,
) -> dict | None:
    if action not in {"verify", "revoke", "reactivate"}:
        raise ValueError("Action must be verify, revoke or reactivate")

    now = int(time.time())

    if ttl_seconds is not None and not 60 <= ttl_seconds <= MAX_TTL_SECONDS:
        raise ValueError("TTL must be between 60 seconds and one year")

    with _lock:
        _expire_locked(now)

        for record in _records.values():
            if record["id"] != indicator_id:
                continue

            if action == "verify":
                if record["status"] != "ACTIVE":
                    raise ValueError("Only active indicators can be verified")
                record["verification_status"] = "VERIFIED"

            elif action == "revoke":
                if record["status"] == "REVOKED":
                    raise ValueError("Indicator is already revoked")
                record["status"] = "REVOKED"
                record["revoked_at"] = now

            else:
                if record["status"] not in {"EXPIRED", "REVOKED"}:
                    raise ValueError("Only expired or revoked indicators can be reactivated")
                record["status"] = "ACTIVE"
                record["expires_at"] = now + (
                    ttl_seconds if ttl_seconds is not None else DEFAULT_TTL_SECONDS
                )
                record["expired_at"] = None
                record["revoked_at"] = None
                record["reactivated_at"] = now

            _audit(record, action.upper(), actor, now, {
                "ttl_seconds": ttl_seconds if action == "reactivate" else None,
            })
            return _public(record)

    return None


def list_indicators(status: str | None = None) -> list[dict]:
    with _lock:
        _expire_locked(int(time.time()))
        items = [_public(record) for record in _records.values()]
        if status is not None:
            normalized = status.upper()
            if normalized not in ALLOWED_STATUSES:
                raise ValueError("Unsupported indicator status")
            items = [item for item in items if item["status"] == normalized]
        return items


def get_lifecycle_history(indicator_id: str) -> list[dict] | None:
    with _lock:
        _expire_locked(int(time.time()))
        for record in _records.values():
            if record["id"] == indicator_id:
                return list(record.get("lifecycle_history", []))
    return None


def synchronization_status() -> dict:
    items = list_indicators()
    return {
        "total": len(items),
        "active": sum(item["status"] == "ACTIVE" for item in items),
        "verified": sum(item["verification_status"] == "VERIFIED" for item in items),
        "revoked": sum(item["status"] == "REVOKED" for item in items),
        "expired": sum(item["status"] == "EXPIRED" for item in items),
    }


def reset_state() -> None:
    with _lock:
        _records.clear()
