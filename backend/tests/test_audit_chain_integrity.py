"""Focused unit tests for audit_chain thread safety, deep-copy isolation, and checkpoints."""

import threading

from app.services import audit_chain


def test_concurrent_appends_preserve_valid_contiguous_chain():
    audit_chain.reset_audit_ledger()

    def worker(i: int):
        audit_chain.append_audit_event(
            incident_id="INC-1208",
            actor=f"officer-{i}",
            actor_role="officer",
            action="update",
            from_state="open",
            to_state="in_progress",
            metadata={"worker": i},
        )

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    entries = audit_chain._AUDIT_LEDGER["INC-1208"]
    assert len(entries) == 12
    result = audit_chain.verify_hash_chain(entries)
    assert result["is_valid"] is True


def test_returned_entry_mutation_does_not_corrupt_ledger():
    audit_chain.reset_audit_ledger()
    entry = audit_chain.append_audit_event(
        "INC-MUT", "a", "officer", "create", "none", "open", metadata={"note": "orig"}
    )
    entry["metadata"]["note"] = "tampered"
    res = audit_chain.verify_hash_chain(audit_chain._AUDIT_LEDGER["INC-MUT"])
    assert res["is_valid"] is True


def test_checkpoint_and_malformed_entry_verification():
    audit_chain.reset_audit_ledger()
    e1 = audit_chain.append_audit_event("INC-CP", "a", "officer", "create", "none", "open")
    e2 = audit_chain.append_audit_event("INC-CP", "a", "officer", "escalate", "open", "high")

    ok = audit_chain.verify_chain_from_checkpoint([e2], expected_start_sequence=2, expected_prev_hash=e1["entry_hash"])
    assert ok["is_valid"] is True

    bad = audit_chain.verify_hash_chain([{"sequence": 1}])
    assert bad["is_valid"] is False
    assert bad["broken_at_sequence"] == 1
