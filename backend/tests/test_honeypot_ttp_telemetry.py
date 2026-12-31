import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.honeypot_ttp_telemetry import extract_honeypot_ttp_telemetry  # noqa: E402


def test_extracts_deduplicated_iocs_tactics_and_engagement_telemetry():
    messages = [
        {
            "speaker": "scammer",
            "text": "I am a CBI officer. Your Customs parcel is seized, stay on video call.",
            "timestamp": "2026-12-29T10:00:00Z",
        },
        {
            "speaker": "scammer",
            "text": "Transfer to safe account a/c 123456789012 or UPI refund.desk@ybl immediately. Call 9876543210.",
            "timestamp": "2026-12-29T10:05:30Z",
        },
        {
            "speaker": "scammer",
            "text": "Transfer to safe account a/c 123456789012 or UPI refund.desk@ybl immediately. Call 9876543210.",
            "timestamp": "2026-12-29T10:05:30Z",
        },
        {
            "speaker": "scammer",
            "text": "Repeat: pay refund.desk@ybl or call +91 9876543210.",
            "timestamp": "2026-12-29T10:08:00Z",
        },
    ]

    result = extract_honeypot_ttp_telemetry(
        messages,
        session_id="HP-101",
        syndicate_id="SYN-ALPHA",
    )

    assert result["session_id"] == "HP-101"
    assert result["syndicate_id"] == "SYN-ALPHA"
    assert result["telemetry"]["turn_count"] == 3
    assert result["telemetry"]["duplicates_ignored"] == 1
    assert result["telemetry"]["duration_seconds"] == 480.0
    assert result["observed_iocs"]["upi_vpas"] == ["refund.desk@ybl"]
    assert result["observed_iocs"]["bank_accounts"] == ["123456789012"]
    assert result["observed_iocs"]["callback_numbers"] == ["9876543210"]
    assert result["observed_iocs"]["impersonated_agencies"] == ["CBI", "Customs"]
    assert result["telemetry"]["intelligence_yield"] == 5
    assert "authority_impersonation" in result["inferred_tactics"]
    assert "digital_arrest_coercion" in result["inferred_tactics"]
    assert "escrow_safe_account_lure" in result["inferred_tactics"]


def test_requires_session_id():
    with pytest.raises(ValueError, match="session_id"):
        extract_honeypot_ttp_telemetry([], session_id="")
