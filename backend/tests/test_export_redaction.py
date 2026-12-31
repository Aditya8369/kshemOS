import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.export_redaction import ExportRedactionService, ResidualPIILeakageError


def test_redaction_preserves_original_and_fails_closed(tmp_path):
    svc = ExportRedactionService(database_url=f"sqlite:///{tmp_path / 'redact1.db'}")
    original = {"aadhaar": "123456789012", "phone": "9876543210", "case_id": "C-1"}
    res = svc.generate_redacted_export(
        profile_id="inter_agency_brief",
        file_format="json",
        metadata=original,
        actor_id="officer-1",
        confirmed=True,
    )
    assert "aadhaar" not in res["redacted_metadata"]
    assert res["redacted_metadata"]["phone"] == "******3210"
    assert original["aadhaar"] == "123456789012"
    with pytest.raises(ValueError):
        svc.preflight(profile_id="inter_agency_brief", file_format="exe", metadata=original)


def test_version_pinning_pii_gate_and_restart_durability(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'redact_persist.db'}"
    svc1 = ExportRedactionService(database_url=db_url)
    p1 = svc1.save_profile(
        tenant_id="tenant-a",
        profile_id="custom_brief",
        purpose="Custom agency brief v1",
        remove_fields=["secret_note"],
        mask_fields=["phone"],
    )
    assert p1["version"] == "1.0"
    out = svc1.generate_redacted_export(
        tenant_id="tenant-a",
        profile_id="custom_brief",
        file_format="json",
        metadata={"secret_note": "drop me", "phone": "9876543210", "summary": "safe"},
        actor_id="cmd-a",
        confirmed=True,
    )
    assert out["manifest"]["profile_version"] == "1.0"

    # Residual unredacted PII inside an unmapped field must fail closed.
    with pytest.raises(ResidualPIILeakageError):
        svc1.generate_redacted_export(
            tenant_id="tenant-a",
            profile_id="custom_brief",
            file_format="json",
            metadata={"summary": "Call victim at 9876543210 immediately"},
            actor_id="cmd-a",
            confirmed=True,
        )

    # New version increments monotonically without mutating historical receipt.
    p2 = svc1.save_profile(
        tenant_id="tenant-a",
        profile_id="custom_brief",
        purpose="Custom agency brief v2",
        remove_fields=["secret_note", "summary"],
        mask_fields=["phone"],
    )
    assert p2["version"] == "2.0"

    # Restart simulation & tenant isolation check.
    svc2 = ExportRedactionService(database_url=db_url)
    receipts_a = svc2.list_receipts(tenant_id="tenant-a")
    assert len(receipts_a) == 1
    assert receipts_a[0]["profile_version"] == "1.0"
    assert svc2.list_receipts(tenant_id="tenant-b") == []
    with pytest.raises(KeyError):
        svc2.preflight(profile_id="custom_brief", file_format="json", metadata={}, tenant_id="tenant-b")


def test_removed_fields_take_precedence_over_masked_fields(tmp_path):
    svc = ExportRedactionService(
        database_url=f"sqlite:///{tmp_path / 'redact_overlap.db'}"
    )
    svc.save_profile(
        tenant_id="tenant-a",
        profile_id="overlap",
        purpose="Test overlapping fields",
        remove_fields=["phone"],
        mask_fields=["phone", "email"],
    )

    result = svc.generate_redacted_export(
        tenant_id="tenant-a",
        profile_id="overlap",
        file_format="json",
        metadata={"phone": "9876543210", "email": "test@example.com"},
        actor_id="officer-1",
        confirmed=True,
        enforce_pii_gate=False,
    )

    assert "phone" not in result["redacted_metadata"]
    assert result["redacted_metadata"]["email"] == "test@example.com"
    assert result["manifest"]["removed_fields"] == ["phone"]
    assert result["manifest"]["masked_fields"] == ["email"]
