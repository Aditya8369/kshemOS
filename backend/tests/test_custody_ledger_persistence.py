"""Tests for persistent custody ledger, concurrency safety, checkpointing & Merkle inclusion proofs."""

from concurrent.futures import ThreadPoolExecutor

from app.services.custody_ledger import EvidenceVaultLedger, verify_inclusion_proof


def test_custody_persistence_merkle_proof_and_concurrency(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'custody.db'}"
    l1 = EvidenceVaultLedger(database_url=db_url)
    rec = l1.intake_artifact("dump.pcap", b"packet-bytes", "officer-0")
    aid = rec["artifact_id"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(l1.transfer_custody, aid, "officer-0", f"analyst-{i}") for i in range(10)]
        for f in futures:
            f.result()

    ckpt = l1.create_checkpoint(aid)
    proof = l1.generate_inclusion_proof(aid, event_index=4)
    assert proof["merkle_root"] == ckpt["merkle_root"]
    assert verify_inclusion_proof(proof["leaf_hash"], proof["proof"], ckpt["merkle_root"]) is True
    assert verify_inclusion_proof("0" * 64, proof["proof"], ckpt["merkle_root"]) is False

    # Restart simulation: chain must rehydrate cleanly with all 11 events intact.
    l2 = EvidenceVaultLedger(database_url=db_url)
    verified = l2.verify_chain(aid)
    assert verified["valid"] is True
    assert verified["event_count"] == 11
