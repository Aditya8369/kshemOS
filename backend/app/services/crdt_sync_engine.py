"""Deterministic field-level LWW / Lamport-clock offline sync engine with idempotent replay."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

SEMANTIC_CONFLICT_FIELDS: frozenset[str] = frozenset({"status", "disputed_amount_inr"})


@dataclass
class FieldVersion:
    value: Any
    lamport_clock: int
    actor_id: str


@dataclass
class IncidentCRDTState:
    incident_id: str
    fields: dict[str, FieldVersion] = field(default_factory=dict)
    conflicts: list[dict[str, Any]] = field(default_factory=list)


class CRDTSyncEngine:
    """Thread-safe, commutative, idempotent batch-sync engine for offline field edits."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._incidents: dict[str, IncidentCRDTState] = {}
        self._processed_ops: set[str] = set()

    def reset(self) -> None:
        with self._lock:
            self._incidents.clear()
            self._processed_ops.clear()

    def apply_batch(self, operations: list[dict[str, Any]]) -> dict[str, Any]:
        """Apply a batch of offline field mutations idempotently and deterministically."""
        applied = 0
        deduplicated = 0
        touched_ids: set[str] = set()

        with self._lock:
            for op in operations:
                op_id = str(op["operation_id"])
                if op_id in self._processed_ops:
                    deduplicated += 1
                    continue

                inc_id = str(op["incident_id"])
                actor_id = str(op["actor_id"])
                clock = int(op["lamport_clock"])
                updates: dict[str, Any] = dict(op.get("fields") or {})

                state = self._incidents.setdefault(inc_id, IncidentCRDTState(incident_id=inc_id))
                for field_name, new_val in updates.items():
                    current = state.fields.get(field_name)
                    if current is None:
                        state.fields[field_name] = FieldVersion(new_val, clock, actor_id)
                        continue

                    if (
                        field_name in SEMANTIC_CONFLICT_FIELDS
                        and current.value != new_val
                        and current.actor_id != actor_id
                    ):
                        state.conflicts.append(
                            {
                                "field": field_name,
                                "existing": {"value": current.value, "clock": current.lamport_clock, "actor_id": current.actor_id},
                                "incoming": {"value": new_val, "clock": clock, "actor_id": actor_id},
                            }
                        )

                    if (clock, actor_id) > (current.lamport_clock, current.actor_id):
                        state.fields[field_name] = FieldVersion(new_val, clock, actor_id)

                self._processed_ops.add(op_id)
                touched_ids.add(inc_id)
                applied += 1

            snapshots = {
                inc_id: {
                    "incident_id": inc_id,
                    "fields": {k: v.value for k, v in self._incidents[inc_id].fields.items()},
                    "conflicts": list(self._incidents[inc_id].conflicts),
                }
                for inc_id in sorted(touched_ids)
            }

        return {
            "applied": applied,
            "deduplicated": deduplicated,
            "incidents": snapshots,
        }


crdt_sync_engine = CRDTSyncEngine()
