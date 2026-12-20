from app.services.custody_ledger import EvidenceVaultLedger


def test_returned_intake_record_cannot_mutate_internal_custody_chain():
    ledger = EvidenceVaultLedger()
    record = ledger.intake_artifact("proof.txt", b"original evidence", "officer-1")
    artifact_id = record["artifact_id"]

    original_hash = record["events"][0]["event_hash"]

    record["events"][0]["actor"] = "tampered"
    record["events"][0]["event_hash"] = "0" * 64
    record["filename"] = "replaced.txt"

    verification = ledger.verify_chain(artifact_id)

    assert verification["valid"] is True
    assert ledger._artifacts[artifact_id]["events"][0]["actor"] == "officer-1"
    assert ledger._artifacts[artifact_id]["events"][0]["event_hash"] == original_hash
    assert ledger._artifacts[artifact_id]["filename"] == "proof.txt"


def test_returned_transfer_record_cannot_mutate_internal_history():
    ledger = EvidenceVaultLedger()
    record = ledger.intake_artifact("proof.txt", b"original", "officer-1")
    artifact_id = record["artifact_id"]

    transferred = ledger.transfer_custody(
        artifact_id,
        "officer-1",
        "officer-2",
    )

    transferred["events"][1]["recipient"] = "attacker"
    transferred["events"].clear()

    verification = ledger.verify_chain(artifact_id)

    assert verification["valid"] is True
    assert verification["event_count"] == 2
    assert ledger._artifacts[artifact_id]["events"][1]["recipient"] == "officer-2"


def test_export_and_verification_actions_are_supported():
    ledger = EvidenceVaultLedger()
    record = ledger.intake_artifact("proof.txt", b"evidence", "officer-1")
    artifact_id = record["artifact_id"]

    ledger.transfer_custody(
        artifact_id,
        "officer-1",
        "forensic-team",
        action="EXPORT",
    )
    ledger.transfer_custody(
        artifact_id,
        "forensic-team",
        "forensic-team",
        action="VERIFY",
    )

    verification = ledger.verify_chain(artifact_id)

    assert verification["valid"] is True
    assert verification["event_count"] == 3
