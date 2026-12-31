"""Deterministic field-level LWW / Lamport-clock offline sync engine with idempotent replay."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

SEMANTIC_CONFLICT_FIELDS: frozenset[str] = frozenset({"status", "disputed_amount_inr"})


@dataclass
class FieldVersion:
    value: Any
    lamport_clock: int
    actor_id: str
    node_id: str = ""


@dataclass
class IncidentCRDTState:
    incident_id: str
    fields: dict[str, FieldVersion] = field(default_factory=dict)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    deleted: bool = False
    tombstone_version: tuple[int, str, str] | None = None
    deleted_at_ms: int | None = None


class CRDTSyncEngine:
    """Thread-safe, commutative, idempotent batch-sync engine with deterministic tie-breaking and tombstone compaction."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._incidents: dict[str, IncidentCRDTState] = {}
        self._processed_ops: set[str] = set()
        self._compacted_watermarks: dict[str, int] = {}

    def reset(self) -> None:
        with self._lock:
            self._incidents.clear()
            self._processed_ops.clear()
            self._compacted_watermarks.clear()

    def apply_batch(self, operations: list[dict[str, Any]]) -> dict[str, Any]:
        """Apply a batch of offline field mutations idempotently and deterministically."""
        applied = 0
        deduplicated = 0
        tombstoned = 0
        rejected_stale = 0
        touched_ids: set[str] = set()

        with self._lock:
            for op in operations:
                op_id = str(op["operation_id"])
                if op_id in self._processed_ops:
                    deduplicated += 1
                    continue

                inc_id = str(op["incident_id"])
                actor_id = str(op["actor_id"])
                node_id = str(op.get("node_id") or actor_id)
                clock = int(op["lamport_clock"])
                version_key = (clock, node_id, actor_id)
                is_tombstone = bool(op.get("tombstone", False))

                watermark = self._compacted_watermarks.get(inc_id)
                if watermark is not None and clock <= watermark:
                    self._processed_ops.add(op_id)
                    rejected_stale += 1
                    continue

                state = self._incidents.setdefault(inc_id, IncidentCRDTState(incident_id=inc_id))

                if is_tombstone:
                    if state.tombstone_version is None or version_key > state.tombstone_version:
                        state.deleted = True
                        state.tombstone_version = version_key
                        state.deleted_at_ms = (
                            int(op["deleted_at_ms"])
                            if op.get("deleted_at_ms") is not None
                            else int(time.time() * 1000)
                        )
                        tombstoned += 1
                    self._processed_ops.add(op_id)
                    touched_ids.add(inc_id)
                    applied += 1
                    continue

                # Do not resurrect a tombstoned record from an older/concurrent-losing update
                if state.deleted and state.tombstone_version is not None and version_key <= state.tombstone_version:
                    self._processed_ops.add(op_id)
                    rejected_stale += 1
                    continue

                updates: dict[str, Any] = dict(op.get("fields") or {})
                if state.deleted and state.tombstone_version is not None and version_key > state.tombstone_version:
                    state.deleted = False
                    state.tombstone_version = None
                    state.deleted_at_ms = None

                for field_name, new_val in updates.items():
                    current = state.fields.get(field_name)
                    if current is None:
                        state.fields[field_name] = FieldVersion(new_val, clock, actor_id, node_id)
                        continue

                    if (
                        field_name in SEMANTIC_CONFLICT_FIELDS
                        and current.value != new_val
                        and current.actor_id != actor_id
                    ):
                        state.conflicts.append(
                            {
                                "field": field_name,
                                "existing": {
                                    "value": current.value,
                                    "clock": current.lamport_clock,
                                    "actor_id": current.actor_id,
                                    "node_id": current.node_id,
                                },
                                "incoming": {
                                    "value": new_val,
                                    "clock": clock,
                                    "actor_id": actor_id,
                                    "node_id": node_id,
                                },
                            }
                        )

                    if version_key > (current.lamport_clock, current.node_id, current.actor_id):
                        state.fields[field_name] = FieldVersion(new_val, clock, actor_id, node_id)

                self._processed_ops.add(op_id)
                touched_ids.add(inc_id)
                applied += 1

            snapshots = {
                inc_id: {
                    "incident_id": inc_id,
                    "fields": {k: v.value for k, v in self._incidents[inc_id].fields.items()},
                    "conflicts": list(self._incidents[inc_id].conflicts),
                    "deleted": self._incidents[inc_id].deleted,
                    "deleted_at_ms": self._incidents[inc_id].deleted_at_ms,
                }
                for inc_id in sorted(touched_ids)
                if inc_id in self._incidents
            }

        return {
            "applied": applied,
            "deduplicated": deduplicated,
            "tombstoned": tombstoned,
            "rejected_stale": rejected_stale,
            "incidents": snapshots,
        }

    def compact_tombstones(
        self,
        *,
        retention_horizon_ms: int = 7 * 86_400_000,
        now_ms: int | None = None,
    ) -> dict[str, Any]:
        """Prune tombstones older than retention_horizon_ms while recording anti-resurrection watermarks."""
        if retention_horizon_ms < 0:
            raise ValueError("retention_horizon_ms must be >= 0")

        current_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
        cutoff_ms = current_ms - retention_horizon_ms
        compacted_ids: list[str] = []

        with self._lock:
            for inc_id, state in list(self._incidents.items()):
                if (
                    state.deleted
                    and state.deleted_at_ms is not None
                    and state.tombstone_version is not None
                    and state.deleted_at_ms <= cutoff_ms
                ):
                    self._compacted_watermarks[inc_id] = max(
                        self._compacted_watermarks.get(inc_id, -1),
                        state.tombstone_version[0],
                    )
                    del self._incidents[inc_id]
                    compacted_ids.append(inc_id)

        compacted_ids.sort()
        return {
            "compacted_count": len(compacted_ids),
            "compacted_ids": compacted_ids,
            "cutoff_ms": cutoff_ms,
            "remaining_records": len(self._incidents),
        }


crdt_sync_engine = CRDTSyncEngine()

_SEIZURE_LWW_SET: dict[str, dict[str, Any]] = {}


def merge_seizure_lww_batch(items: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Last-Write-Wins (LWW) element set merge for offline field seizure items
    keyed by device_id and ordered by timestamp_ms.
    """
    merged_count = 0
    conflicts_resolved = 0

    with crdt_sync_engine._lock:
        for item in items:
            dev_id = str(item.get("device_id") or item.get("seizure_id") or "DEV-UNKNOWN")
            ts_ms = int(item.get("timestamp_ms") or 0)
            existing = _SEIZURE_LWW_SET.get(dev_id)

            if existing is None:
                _SEIZURE_LWW_SET[dev_id] = {**item, "device_id": dev_id, "timestamp_ms": ts_ms}
                merged_count += 1
            elif ts_ms > int(existing.get("timestamp_ms") or 0):
                _SEIZURE_LWW_SET[dev_id] = {**existing, **item, "device_id": dev_id, "timestamp_ms": ts_ms}
                merged_count += 1
                conflicts_resolved += 1
            elif ts_ms == int(existing.get("timestamp_ms") or 0) and item != existing:
                conflicts_resolved += 1

    return {
        "merged_count": merged_count,
        "conflicts_resolved": conflicts_resolved,
        "total_devices": len(_SEIZURE_LWW_SET),
        "merged_state": list(_SEIZURE_LWW_SET.values()),
    }
