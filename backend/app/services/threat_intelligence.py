"""Privacy-preserving threat intelligence exchange."""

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


class IndicatorSubmission(BaseModel):
    indicator_type: str
    value: str = Field(min_length=1, max_length=2048)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    source: str = Field(default="administrator", min_length=1, max_length=100)
    ttl_seconds: int = Field(default=DEFAULT_TTL_SECONDS, ge=60, le=MAX_TTL_SECONDS)

    @field_validator("indicator_type")
    @classmethod
    def validate_type(cls, value):
        value = value.strip().lower()
        if value not in ALLOWED_TYPES:
            raise ValueError("Unsupported indicator type")
        return value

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
    return {
        key: value
        for key, value in record.items()
        if key != "fingerprint"
    }


def _expire_locked(now: int) -> None:
    for record in _records.values():
        if record["status"] == "ACTIVE" and record["expires_at"] <= now:
            record["status"] = "EXPIRED"


def publish_indicator(payload: IndicatorSubmission, publisher: str) -> dict:
    now = int(time.time())
    fingerprint = _fingerprint(payload.indicator_type, payload.value)

    with _lock:
        _expire_locked(now)
        existing = _records.get(fingerprint)

        if existing:
            return {
                "duplicate": True,
                "indicator": _public(existing),
            }

        record = {
            "id": str(uuid.uuid4()),
            "fingerprint": fingerprint,
            "indicator_type": payload.indicator_type,
            "value_hash": hashlib.sha256(
                payload.value.encode()
            ).hexdigest(),
            "confidence": payload.confidence,
            "verification_status": "PENDING",
            "status": "ACTIVE",
            "source": payload.source,
            "publisher": publisher[:100],
            "created_at": now,
            "expires_at": now + payload.ttl_seconds,
            "revoked_at": None,
        }
        _records[fingerprint] = record

        return {
            "duplicate": False,
            "indicator": _public(record),
        }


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

        # Imported feeds contain hashes only, never raw citizen data.
        fingerprint = hashlib.sha256(
            f"shared:{kind}:{value_hash}".encode()
        ).hexdigest()

        now = int(time.time())

        with _lock:
            _expire_locked(now)

            if fingerprint in _records:
                duplicates += 1
                continue

            record = {
                "id": str(uuid.uuid4()),
                "fingerprint": fingerprint,
                "indicator_type": kind,
                "value_hash": value_hash,
                "confidence": max(0.0, min(1.0, float(item.get("confidence", 0.5)))),
                "verification_status": "PENDING",
                "status": "ACTIVE",
                "source": str(item.get("source", "external-feed"))[:100],
                "publisher": publisher[:100],
                "created_at": now,
                "expires_at": now + DEFAULT_TTL_SECONDS,
                "revoked_at": None,
            }
            _records[fingerprint] = record
            imported += 1

    return {"imported": imported, "duplicates": duplicates}


def review_indicator(indicator_id: str, action: str) -> dict | None:
    if action not in {"verify", "revoke"}:
        raise ValueError("Action must be verify or revoke")

    with _lock:
        for record in _records.values():
            if record["id"] != indicator_id:
                continue

            if action == "verify":
                if record["status"] != "ACTIVE":
                    raise ValueError("Only active indicators can be verified")
                record["verification_status"] = "VERIFIED"
            else:
                record["status"] = "REVOKED"
                record["revoked_at"] = int(time.time())

            return _public(record)

    return None


def list_indicators() -> list[dict]:
    with _lock:
        _expire_locked(int(time.time()))
        return [_public(record) for record in _records.values()]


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
