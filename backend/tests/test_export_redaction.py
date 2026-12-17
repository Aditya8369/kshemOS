import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.export_redaction import ExportRedactionService


def test_redaction_preserves_original_and_fails_closed():
    svc = ExportRedactionService()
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
