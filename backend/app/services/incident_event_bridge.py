"""Transactional domain-event outbox & operational reconciliation bridge for incidents, triage, SLA, CRDT, and WebSocket pub/sub."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from app.services.crdt_sync_engine import crdt_sync_engine
from app.services.persistence import IncidentDomainEventRecord, get_session, is_database_backend
from app.services.sla_escalation import severity_to_sla_priority, sla_engine
from app.services.ws_pubsub_broker import default_event_broker

_bridge_lock = threading.RLock()
_outbox_events: list[dict[str, Any]] = []
_last_broadcast_escalation_level: dict[str, int] = {}

_INCIDENT_DIRECT_FIELDS = {
    "severity",
    "status",
    "assigned_to",
    "linked_account",
}
_INCIDENT_EXTENDED_FIELDS = {
    "disputed_amount_inr",
    "suspect_vpa",
    "bank_ifsc",
    "witness_notes",
}


def reset_bridge_state() -> None:
    with _bridge_lock:
        _outbox_events.clear()
        _last_broadcast_escalation_level.clear()


def _now_ms() -> int:
    return int(time.time() * 1000)


def record_outbox_in_session(
    session: Any,
    *,
    channel: str,
    event_type: str,
    incident_id: str,
    payload: dict[str, Any],
    created_at: int | None = None,
) -> None:
    """Persist a domain event into the transactional outbox inside an open DB session."""
    if session is None:
        return
    session.add(
        IncidentDomainEventRecord(
            channel=channel,
            event_type=event_type,
            incident_id=incident_id,
            payload=dict(payload),
            created_at=created_at if created_at is not None else _now_ms(),
        )
    )


def publish_domain_event(
    *,
    event_type: str,
    incident_id: str,
    region: str | None = None,
    payload: dict[str, Any] | None = None,
    record_to_outbox: bool = True,
) -> list[dict[str, Any]]:
    """Persist (when requested) and fan out a domain event across WebSocket pub/sub channels."""
    ts_ms = _now_ms()
    body = {
        "event_type": event_type,
        "incident_id": incident_id,
        "region": region or "Unspecified",
        "timestamp_ms": ts_ms,
        **(payload or {}),
    }

    if record_to_outbox:
        with _bridge_lock:
            _outbox_events.append({"event_type": event_type, "incident_id": incident_id, "body": dict(body)})
        if is_database_backend():
            with get_session() as session:
                record_outbox_in_session(
                    session,
                    channel=f"region:{region or 'Unspecified'}",
                    event_type=event_type,
                    incident_id=incident_id,
                    payload=body,
                    created_at=ts_ms,
                )
                session.commit()

    channels = ["incidents:all", f"incident:{incident_id}"]
    if region:
        channels.append(f"region:{region}")
        channels.append(region)

    published: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ch in channels:
        if ch in seen:
            continue
        seen.add(ch)
        published.append(default_event_broker.publish(ch, body))
    return published


def list_outbox_events(incident_id: str | None = None) -> list[dict[str, Any]]:
    if is_database_backend():
        from sqlalchemy import select

        with get_session() as session:
            stmt = select(IncidentDomainEventRecord).order_by(IncidentDomainEventRecord.id.asc())
            if incident_id:
                stmt = stmt.where(IncidentDomainEventRecord.incident_id == incident_id)
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "id": row.id,
                    "channel": row.channel,
                    "event_type": row.event_type,
                    "incident_id": row.incident_id,
                    "payload": dict(row.payload),
                    "created_at": row.created_at,
                }
                for row in rows
            ]
    with _bridge_lock:
        if incident_id:
            return [dict(e) for e in _outbox_events if e["incident_id"] == incident_id]
        return [dict(e) for e in _outbox_events]


def on_incident_created(incident: dict[str, Any], *, outbox_recorded: bool = False) -> None:
    """Couple new incidents to SLA tracking and broadcast creation events."""
    created_dt = datetime.fromtimestamp(
        (incident.get("opened_at") or _now_ms()) / 1000.0,
        tz=timezone.utc,
    )
    sla_record = sla_engine.register_incident(
        incident_id=incident["id"],
        severity=incident.get("severity", "medium"),
        assigned_officer=incident.get("assigned_to") or "unassigned",
        created_at=created_dt,
    )
    publish_domain_event(
        event_type="incident.created",
        incident_id=incident["id"],
        region=incident.get("region"),
        payload={
            "severity": incident.get("severity"),
            "status": incident.get("status"),
            "version": incident.get("version", 1),
            "sla_due_at": sla_record["due_at"],
            "sla_priority": sla_record["severity"],
        },
        record_to_outbox=not outbox_recorded,
    )


def on_incident_updated(
    old_incident: dict[str, Any],
    updated_incident: dict[str, Any],
    *,
    outbox_recorded: bool = False,
) -> None:
    """Propagate incident status/severity/assignee changes to SLA engine and WS broker."""
    sla_snapshot = sla_engine.reprioritize(
        updated_incident["id"],
        severity=updated_incident.get("severity", "medium"),
        assigned_officer=updated_incident.get("assigned_to"),
        status=updated_incident.get("status"),
    )
    publish_domain_event(
        event_type="incident.updated",
        incident_id=updated_incident["id"],
        region=updated_incident.get("region"),
        payload={
            "previous_severity": old_incident.get("severity"),
            "severity": updated_incident.get("severity"),
            "previous_status": old_incident.get("status"),
            "status": updated_incident.get("status"),
            "previous_assigned_to": old_incident.get("assigned_to"),
            "assigned_to": updated_incident.get("assigned_to"),
            "version": updated_incident.get("version", 1),
            "sla": sla_snapshot,
        },
        record_to_outbox=not outbox_recorded,
    )


def on_triage_overridden(
    incident_id: str,
    *,
    new_severity: str,
    actor: str,
    reason: str,
) -> dict[str, Any]:
    """Propagate supervisor triage severity override into canonical incident, SLA, and WS broker."""
    from app.services import incidents

    updated_inc = incidents.update_incident(
        incident_id,
        {
            "severity": new_severity,
            "notes": f"[TRIAGE OVERRIDE by {actor}] {reason}",
        },
        force=True,
    )
    region = updated_inc.get("region") if updated_inc else None
    sla_snapshot = sla_engine.reprioritize(
        incident_id,
        severity=new_severity,
        assigned_officer=updated_inc.get("assigned_to") if updated_inc else None,
        status=updated_inc.get("status") if updated_inc else None,
    )
    publish_domain_event(
        event_type="triage.overridden",
        incident_id=incident_id,
        region=region,
        payload={
            "new_severity": new_severity,
            "sla_priority": severity_to_sla_priority(new_severity),
            "updated_by": actor,
            "reason": reason,
            "sla": sla_snapshot,
            "incident_version": updated_inc.get("version") if updated_inc else None,
        },
        record_to_outbox=True,
    )
    return {
        "incident": updated_inc,
        "sla": sla_snapshot,
    }


def reconcile_crdt_batch(operations: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply CRDT batch idempotently and converge resolved fields into canonical incident records."""
    from app.services import incidents

    result = crdt_sync_engine.apply_batch(operations)
    converged: dict[str, Any] = {}

    for inc_id, snap in result.get("incidents", {}).items():
        fields = dict(snap.get("fields") or {})
        conflicts = list(snap.get("conflicts") or [])
        direct_changes = {k: v for k, v in fields.items() if k in _INCIDENT_DIRECT_FIELDS}
        ext_fields = {k: v for k, v in fields.items() if k in _INCIDENT_EXTENDED_FIELDS}

        updated_inc = incidents.merge_crdt_fields(
            inc_id,
            direct_changes=direct_changes,
            extra_fields=ext_fields,
            conflicts=conflicts,
        )
        converged[inc_id] = updated_inc is not None
        region = updated_inc.get("region") if updated_inc else None

        publish_domain_event(
            event_type="crdt.synced",
            incident_id=inc_id,
            region=region,
            payload={
                "fields": fields,
                "conflict_count": len(conflicts),
                "incident_version": updated_inc.get("version") if updated_inc else None,
            },
            record_to_outbox=True,
        )
        if conflicts:
            publish_domain_event(
                event_type="sync.conflict_detected",
                incident_id=inc_id,
                region=region,
                payload={"conflicts": conflicts},
                record_to_outbox=True,
            )

    return {**result, "converged_to_incidents": converged}


def evaluate_sla_and_broadcast(now: datetime | None = None) -> dict[str, Any]:
    """Run SLA breach sweep and emit deduplicated monotonic escalation events."""
    from app.services import incidents

    res = sla_engine.evaluate_escalations(now=now)
    newly_broadcast: list[dict[str, Any]] = []

    with _bridge_lock:
        for esc in res.get("escalations", []):
            inc_id = esc["incident_id"]
            lvl = int(esc["escalation_level"])
            prev_lvl = _last_broadcast_escalation_level.get(inc_id, 0)
            if lvl > prev_lvl:
                _last_broadcast_escalation_level[inc_id] = lvl
                inc = incidents.get_incident(inc_id)
                region = inc.get("region") if inc else None
                publish_domain_event(
                    event_type="sla.escalated",
                    incident_id=inc_id,
                    region=region,
                    payload=esc,
                    record_to_outbox=True,
                )
                newly_broadcast.append(esc)

    return {**res, "newly_broadcast": newly_broadcast}

