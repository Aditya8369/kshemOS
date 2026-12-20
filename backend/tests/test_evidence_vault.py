"""Unit tests for the tamper-evident evidence vault custody ledger."""

from app.services.custody_ledger import EvidenceVaultLedger


def test_intake_transfer_and_verify_chain():
    ledger = EvidenceVaultLedger()
    rec = ledger.intake_artifact("receipt.txt", b"UTR:433812345678", "citizen-1")
    aid = rec["artifact_id"]
    assert len(rec["events"]) == 1

    ledger.transfer_custody(aid, "citizen-1", "cyber-cell-nodal")
    verification = ledger.verify_chain(aid)
    assert verification["valid"] is True
    assert verification["event_count"] == 2


def test_tampered_chain_fails_verification():
    ledger = EvidenceVaultLedger()
    rec = ledger.intake_artifact("call.log", b"suspect:+919999888877", "citizen-1")
    aid = rec["artifact_id"]
    ledger._artifacts[aid]["events"][0]["actor"] = "tampered-actor"
    verification = ledger.verify_chain(aid)
    assert verification["valid"] is False
    assert verification["failed_at"] == 0
