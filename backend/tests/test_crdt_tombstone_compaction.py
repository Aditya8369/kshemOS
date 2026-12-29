"""Unit tests for CRDT deterministic tie-breaking and tombstone compaction (#1011)."""

from __future__ import annotations

import pytest

from app.services.crdt_sync_engine import CRDTSyncEngine


def test_deterministic_node_id_tie_breaking_is_commutative_and_idempotent():
    op_a = {
        "operation_id": "op-a",
        "incident_id": "SEIZ-1",
        "actor_id": "off-1",
        "node_id": "node-alpha",
        "lamport_clock": 5,
        "fields": {"status": "sealed"},
    }
    op_b = {
        "operation_id": "op-b",
        "incident_id": "SEIZ-1",
        "actor_id": "off-2",
        "node_id": "node-zeta",
        "lamport_clock": 5,
        "fields": {"status": "archived"},
    }

    eng1 = CRDTSyncEngine()
    res1 = eng1.apply_batch([op_a, op_b])

    eng2 = CRDTSyncEngine()
    res2 = eng2.apply_batch([op_b, op_a])

    assert res1["incidents"]["SEIZ-1"]["fields"]["status"] == "archived"
    assert res2["incidents"]["SEIZ-1"]["fields"]["status"] == "archived"

    # Replaying duplicate op is idempotent
    dup = eng1.apply_batch([op_a])
    assert dup["deduplicated"] == 1
    assert dup["applied"] == 0


def test_tombstone_compaction_prevents_stale_offline_resurrection():
    engine = CRDTSyncEngine()
    engine.apply_batch(
        [
            {
                "operation_id": "op-create",
                "incident_id": "SEIZ-2",
                "actor_id": "off-1",
                "node_id": "node-a",
                "lamport_clock": 3,
                "fields": {"title": "Phone"},
            },
            {
                "operation_id": "op-del",
                "incident_id": "SEIZ-2",
                "actor_id": "off-1",
                "node_id": "node-a",
                "lamport_clock": 10,
                "tombstone": True,
                "deleted_at_ms": 1_000,
            },
        ]
    )

    compacted = engine.compact_tombstones(retention_horizon_ms=500, now_ms=2_000)
    assert compacted["compacted_count"] == 1
    assert compacted["compacted_ids"] == ["SEIZ-2"]

    # Stale replica tries to sync clock 8 -> must NOT resurrect
    stale = engine.apply_batch(
        [
            {
                "operation_id": "op-stale",
                "incident_id": "SEIZ-2",
                "actor_id": "off-2",
                "node_id": "node-b",
                "lamport_clock": 8,
                "fields": {"title": "Resurrected?"},
            }
        ]
    )
    assert stale["rejected_stale"] == 1
    assert stale["applied"] == 0

    with pytest.raises(ValueError):
        engine.compact_tombstones(retention_horizon_ms=-1)
