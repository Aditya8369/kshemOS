"""Deterministic security event correlation and attack-chain review."""

from __future__ import annotations

import hashlib
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SecurityEventCreate(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    event_type: str = Field(min_length=1, max_length=80)
    occurred_at: int = Field(description="Unix timestamp in milliseconds")
    incident_id: str | None = None
    indicators: dict[str, list[str]] = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)

    @field_validator("indicators")
    @classmethod
    def validate_indicators(cls, value):
        allowed = {"ip", "url", "sender", "device", "domain"}
        if set(value) - allowed:
            raise ValueError("Unsupported indicator type")
        cleaned = {}
        for kind, values in value.items():
            if len(values) > 50:
                raise ValueError("Too many indicators")
            cleaned[kind] = [
                str(v).strip().casefold()[:512]
                for v in values if str(v).strip()
            ]
        return cleaned


_lock = threading.RLock()
_events: dict[str, dict] = {}
_fingerprints: dict[str, str] = {}
_campaigns: dict[str, dict] = {}
_history: list[dict] = []

DEFAULT_WINDOW_MS = 30 * 60 * 1000

_DEFAULT_CONFIG = {
    "window_ms": DEFAULT_WINDOW_MS,
    "indicator_weights": {
        "ip": 0.30, "url": 0.25, "domain": 0.25,
        "sender": 0.15, "device": 0.05,
    },
    "strong_threshold": 0.75,
    "moderate_threshold": 0.50,
}
_correlation_config = {
    **_DEFAULT_CONFIG,
    "indicator_weights": dict(_DEFAULT_CONFIG["indicator_weights"]),
}


def get_correlation_config():
    with _lock:
        return {
            **_correlation_config,
            "indicator_weights": dict(_correlation_config["indicator_weights"]),
        }


def configure_correlation(
    window_ms=None,
    indicator_weights=None,
    strong_threshold=None,
    moderate_threshold=None,
):
    with _lock:
        if window_ms is not None:
            if not isinstance(window_ms, int) or not 1000 <= window_ms <= 86400000:
                raise ValueError("Invalid correlation window")
            _correlation_config["window_ms"] = window_ms

        if indicator_weights is not None:
            allowed = set(_DEFAULT_CONFIG["indicator_weights"])
            if not indicator_weights or set(indicator_weights) - allowed:
                raise ValueError("Invalid indicator weights")
            if any(not isinstance(v, (int, float)) or not 0 <= v <= 1
                   for v in indicator_weights.values()):
                raise ValueError("Weights must be between 0 and 1")
            _correlation_config["indicator_weights"] = {
                **_DEFAULT_CONFIG["indicator_weights"], **indicator_weights
            }

        if strong_threshold is not None:
            if not 0 <= strong_threshold <= 1:
                raise ValueError("Invalid strong threshold")
            _correlation_config["strong_threshold"] = strong_threshold

        if moderate_threshold is not None:
            if not 0 <= moderate_threshold <= 1:
                raise ValueError("Invalid moderate threshold")
            _correlation_config["moderate_threshold"] = moderate_threshold

        if _correlation_config["moderate_threshold"] > _correlation_config["strong_threshold"]:
            raise ValueError("Moderate threshold cannot exceed strong threshold")
        return get_correlation_config()


def _score_relationship(shared, campaign, payload, gap):
    config = get_correlation_config()
    kinds = sorted({item.split(":", 1)[0] for item in shared})
    indicator_score = min(
        1.0,
        sum(config["indicator_weights"].get(kind, 0) for kind in kinds),
    )
    temporal_score = max(0.0, 1.0 - gap / config["window_ms"])
    previous_sources = {item.get("source") for item in campaign.get("timeline", [])}
    cross_source = bool(previous_sources and payload.source not in previous_sources)

    indicator_part = round(0.45 * indicator_score, 3)
    temporal_part = round(0.10 * temporal_score, 3)
    source_part = 0.10 if cross_source else 0.0
    confidence = round(min(0.99, 0.35 + indicator_part + temporal_part + source_part), 2)

    level = (
        "STRONG" if confidence >= config["strong_threshold"]
        else "MODERATE" if confidence >= config["moderate_threshold"]
        else "UNCERTAIN"
    )
    return {
        "confidence": confidence,
        "confidence_level": level,
        "matched_indicator_types": kinds,
        "matched_indicator_count": len(shared),
        "score_breakdown": {
            "base_score": 0.35,
            "indicator_contribution": indicator_part,
            "temporal_contribution": temporal_part,
            "cross_source_contribution": source_part,
        },
        "time_gap_ms": gap,
    }


def _database_enabled() -> bool:
    from app.services import persistence
    return persistence.is_database_backend()


def _database_context():
    from app.services import persistence
    from app.services.persistence import (
        SecurityEventRecord,
        SecurityCampaignRecord,
        SecurityEventAuditRecord,
    )

    engine = persistence.get_engine()
    SecurityEventRecord.__table__.create(engine, checkfirst=True)
    SecurityCampaignRecord.__table__.create(engine, checkfirst=True)
    SecurityEventAuditRecord.__table__.create(engine, checkfirst=True)

    return (
        persistence.get_session(),
        SecurityEventRecord,
        SecurityCampaignRecord,
        SecurityEventAuditRecord,
    )


def _ingest_database(payload: SecurityEventCreate, fingerprint: str) -> dict:
    now = int(time.time() * 1000)
    safe = _safe_indicators(payload)
    current = {
        f"{kind}:{digest}"
        for kind, values in safe.items()
        for digest in values
    }

    session, Event, Campaign, Audit = _database_context()
    try:
        existing = session.query(Event).filter_by(
            fingerprint=fingerprint
        ).first()

        if existing:
            return {
                "event_id": existing.event_id,
                "duplicate": True,
                "campaigns": [],
            }

        event_id = str(uuid.uuid4())
        event_payload = {
            "event_id": event_id,
            "source": payload.source,
            "event_type": payload.event_type,
            "occurred_at": payload.occurred_at,
            "incident_id": payload.incident_id,
            "indicators": safe,
            "status": "NEW",
        }

        session.add(Event(
            event_id=event_id,
            fingerprint=fingerprint,
            payload=event_payload,
            created_at=now,
        ))

        matches = []
        campaigns = session.query(Campaign).all()

        for record in campaigns:
            campaign = dict(record.payload)
            if campaign["status"] == "DISMISSED":
                continue

            if abs(payload.occurred_at - campaign["last_seen"]) > get_correlation_config()["window_ms"]:
                continue

            shared = current & set(campaign.get("_indicator_keys", []))
            if not shared:
                continue

            campaign["event_ids"].append(event_id)
            campaign["last_seen"] = max(
                campaign["last_seen"], payload.occurred_at
            )
            campaign["first_seen"] = min(
                campaign["first_seen"], payload.occurred_at
            )
            campaign["_indicator_keys"] = sorted(
                set(campaign.get("_indicator_keys", [])) | current
            )
            evidence = _score_relationship(
                shared, campaign, payload,
                abs(payload.occurred_at - campaign["last_seen"]),
            )
            campaign["confidence"] = evidence["confidence"]
            campaign["confidence_level"] = evidence["confidence_level"]
            campaign["score_breakdown"] = evidence["score_breakdown"]
            campaign.setdefault("relationships", []).append({
                "event_id": event_id,
                **evidence,
            })
            campaign["timeline"].append({
                "event_id": event_id,
                "occurred_at": payload.occurred_at,
                "event_type": payload.event_type,
                "source": payload.source,
            })

            record.payload = campaign
            record.updated_at = now
            matches.append(record.campaign_id)

        if not matches and current:
            campaign_id = str(uuid.uuid4())
            campaign = {
                "campaign_id": campaign_id,
                "event_ids": [event_id],
                "first_seen": payload.occurred_at,
                "last_seen": payload.occurred_at,
                "confidence": 0.35,
                "confidence_level": "UNCERTAIN",
                "score_breakdown": {
                    "base_score": 0.35,
                    "indicator_contribution": 0.0,
                    "temporal_contribution": 0.0,
                    "cross_source_contribution": 0.0,
                },
                "relationships": [],
                "status": "PENDING_REVIEW",
                "timeline": [{
                    "event_id": event_id,
                    "occurred_at": payload.occurred_at,
                    "event_type": payload.event_type,
                    "source": payload.source,
                }],
                "_indicator_keys": sorted(current),
            }
            session.add(Campaign(
                campaign_id=campaign_id,
                payload=campaign,
                updated_at=now,
            ))
            matches.append(campaign_id)

        session.commit()
        return {
            "event_id": event_id,
            "duplicate": False,
            "campaigns": matches,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _public_campaign(campaign: dict) -> dict:
    return {
        key: value
        for key, value in campaign.items()
        if not key.startswith("_")
    }



def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _fingerprint(event: SecurityEventCreate) -> str:
    indicators = sorted(
        f"{kind}:{_digest(value)}"
        for kind, values in event.indicators.items()
        for value in values
    )
    raw = "|".join([
        event.source.casefold(),
        event.event_type.casefold(),
        str(event.occurred_at),
        event.incident_id or "",
        *indicators,
    ])
    return _digest(raw)


def _safe_indicators(event: SecurityEventCreate) -> dict:
    return {
        kind: [_digest(value)[:16] for value in values]
        for kind, values in event.indicators.items()
    }


def _confidence(shared: set[str], event_count: int) -> float:
    kinds = {item.split(":", 1)[0] for item in shared}
    score = min(0.95, 0.35 + 0.15 * len(kinds) + 0.05 * min(event_count, 5))
    return round(score, 2)


def ingest_event(payload: SecurityEventCreate) -> dict:
    now = int(time.time() * 1000)
    if payload.occurred_at > now + 300_000:
        raise ValueError("Event timestamp cannot be in the future")
    if payload.occurred_at < now - 30 * 24 * 60 * 60 * 1000:
        raise ValueError("Event timestamp is outside the retention window")

    fingerprint = _fingerprint(payload)

    if _database_enabled():
        with _lock:
            return _ingest_database(payload, fingerprint)

    with _lock:
        existing = _fingerprints.get(fingerprint)
        if existing:
            return {"event_id": existing, "duplicate": True, "campaigns": []}

        event_id = str(uuid.uuid4())
        safe = _safe_indicators(payload)
        event = {
            "event_id": event_id,
            "source": payload.source,
            "event_type": payload.event_type,
            "occurred_at": payload.occurred_at,
            "incident_id": payload.incident_id,
            "indicators": safe,
            "status": "NEW",
        }
        _events[event_id] = event
        _fingerprints[fingerprint] = event_id

        current = {
            f"{kind}:{digest}"
            for kind, values in safe.items()
            for digest in values
        }
        matches = []

        for campaign in _campaigns.values():
            if campaign["status"] == "DISMISSED":
                continue
            gap = abs(payload.occurred_at - campaign["last_seen"])
            if gap > get_correlation_config()["window_ms"]:
                continue

            shared = current & campaign["_indicator_keys"]
            if not shared:
                continue

            campaign["event_ids"].append(event_id)
            campaign["last_seen"] = max(
                campaign["last_seen"], payload.occurred_at
            )
            campaign["first_seen"] = min(
                campaign["first_seen"], payload.occurred_at
            )
            campaign["_indicator_keys"].update(current)
            evidence = _score_relationship(
                shared, campaign, payload,
                abs(payload.occurred_at - campaign["last_seen"]),
            )
            campaign["confidence"] = evidence["confidence"]
            campaign["confidence_level"] = evidence["confidence_level"]
            campaign["score_breakdown"] = evidence["score_breakdown"]
            campaign.setdefault("relationships", []).append({
                "event_id": event_id,
                **evidence,
            })
            campaign["timeline"].append({
                "event_id": event_id,
                "occurred_at": payload.occurred_at,
                "event_type": payload.event_type,
                "source": payload.source,
            })
            matches.append(campaign["campaign_id"])

        if not matches and current:
            campaign_id = str(uuid.uuid4())
            campaign = {
                "campaign_id": campaign_id,
                "event_ids": [event_id],
                "first_seen": payload.occurred_at,
                "last_seen": payload.occurred_at,
                "confidence": 0.35,
                "confidence_level": "UNCERTAIN",
                "score_breakdown": {
                    "base_score": 0.35,
                    "indicator_contribution": 0.0,
                    "temporal_contribution": 0.0,
                    "cross_source_contribution": 0.0,
                },
                "relationships": [],
                "status": "PENDING_REVIEW",
                "timeline": [{
                    "event_id": event_id,
                    "occurred_at": payload.occurred_at,
                    "event_type": payload.event_type,
                    "source": payload.source,
                }],
                "_indicator_keys": set(current),
            }
            _campaigns[campaign_id] = campaign
            matches.append(campaign_id)

        return {
            "event_id": event_id,
            "duplicate": False,
            "campaigns": matches,
        }


def list_campaigns() -> list[dict]:
    if _database_enabled():
        session, Event, Campaign, Audit = _database_context()
        try:
            result = [
                _public_campaign(dict(record.payload))
                for record in session.query(Campaign).all()
            ]
            for campaign in result:
                campaign["timeline"] = sorted(
                    campaign["timeline"],
                    key=lambda item: item["occurred_at"],
                )
            return result
        finally:
            session.close()

    with _lock:
        result = []
        for campaign in _campaigns.values():
            result.append({
                **{k: v for k, v in campaign.items() if not k.startswith("_")},
                "timeline": sorted(
                    campaign["timeline"],
                    key=lambda item: item["occurred_at"],
                ),
            })
        return result


def review_campaign(campaign_id: str, action: Literal["confirm", "dismiss"],
                    actor: str, notes: str = "") -> dict | None:
    if _database_enabled():
        session, Event, Campaign, Audit = _database_context()
        try:
            record = session.get(Campaign, campaign_id)
            if record is None:
                return None

            campaign = dict(record.payload)
            if campaign["status"] in {"CONFIRMED", "DISMISSED"}:
                raise ValueError("Campaign has already been reviewed")

            campaign["status"] = (
                "CONFIRMED" if action == "confirm" else "DISMISSED"
            )
            record.payload = campaign

            now = int(time.time() * 1000)
            session.add(Audit(
                payload={
                    "campaign_id": campaign_id,
                    "action": action,
                    "actor": actor,
                    "notes": notes[:500],
                    "timestamp": now,
                },
                created_at=now,
            ))
            session.commit()
            return _public_campaign(campaign)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    with _lock:
        campaign = _campaigns.get(campaign_id)
        if campaign is None:
            return None
        if campaign["status"] in {"CONFIRMED", "DISMISSED"}:
            raise ValueError("Campaign has already been reviewed")

        campaign["status"] = (
            "CONFIRMED" if action == "confirm" else "DISMISSED"
        )
        _history.append({
            "campaign_id": campaign_id,
            "action": action,
            "actor": actor,
            "notes": notes[:500],
            "timestamp": int(time.time() * 1000),
        })
        return {k: v for k, v in campaign.items() if not k.startswith("_")}


def audit_history() -> list[dict]:
    if _database_enabled():
        session, Event, Campaign, Audit = _database_context()
        try:
            return [
                dict(record.payload)
                for record in session.query(Audit).order_by(Audit.id).all()
            ]
        finally:
            session.close()

    with _lock:
        return [dict(item) for item in _history]


def reset_state() -> None:
    with _lock:
        _events.clear()
        _fingerprints.clear()
        _campaigns.clear()
        _history.clear()
        _correlation_config.update({
            **_DEFAULT_CONFIG,
            "indicator_weights": dict(_DEFAULT_CONFIG["indicator_weights"]),
        })
