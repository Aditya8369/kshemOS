"""Permutation, idempotency, and semantic conflict tests for CRDTSyncEngine."""

from app.services.crdt_sync_engine import CRDTSyncEngine


def test_disjoint_edits_converge_across_shuffled_orders():
    ops = [
        {
            "operation_id": "op-1",
            "incident_id": "INC-100",
            "actor_id": "responder-a",
            "lamport_clock": 1,
            "fields": {"suspect_vpa": "fraud@okicici"},
        },
        {
            "operation_id": "op-2",
            "incident_id": "INC-100",
            "actor_id": "responder-b",
            "lamport_clock": 1,
            "fields": {"witness_notes": "Caller claimed CBI"},
        },
        {
            "operation_id": "op-3",
            "incident_id": "INC-100",
            "actor_id": "responder-c",
            "lamport_clock": 2,
            "fields": {"bank_ifsc": "SBIN0001234"},
        },
    ]

    e1 = CRDTSyncEngine()
    r1 = e1.apply_batch(ops)

    e2 = CRDTSyncEngine()
    r2 = e2.apply_batch(list(reversed(ops)))

    assert r1["incidents"]["INC-100"]["fields"] == r2["incidents"]["INC-100"]["fields"]
    assert len(r1["incidents"]["INC-100"]["fields"]) == 3


def test_idempotent_replay_and_semantic_conflict():
    engine = CRDTSyncEngine()
    batch = [
        {
            "operation_id": "op-a",
            "incident_id": "INC-200",
            "actor_id": "responder-a",
            "lamport_clock": 1,
            "fields": {"disputed_amount_inr": 50000},
        },
        {
            "operation_id": "op-b",
            "incident_id": "INC-200",
            "actor_id": "responder-b",
            "lamport_clock": 2,
            "fields": {"disputed_amount_inr": 75000},
        },
    ]
    res1 = engine.apply_batch(batch)
    assert res1["applied"] == 2
    assert res1["incidents"]["INC-200"]["fields"]["disputed_amount_inr"] == 75000
    assert len(res1["incidents"]["INC-200"]["conflicts"]) == 1

    res2 = engine.apply_batch(batch)
    assert res2["applied"] == 0
    assert res2["deduplicated"] == 2
