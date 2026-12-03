"""Unit tests for 1930 NCRP & Cyber-Cell FIR complaint drafter."""

from app.services.fir_formatter import ComplaintInput, build_ncrp_packet


def test_build_ncrp_packet_valid():
    packet = build_ncrp_packet(
        ComplaintInput(
            complainant_name="Aarav Sharma",
            complainant_phone="+919876543210",
            incident_category="Digital Arrest",
            incident_timestamp="2026-12-03T18:30:00Z",
            amount_inr=75000.0,
            utr_number="433812345678",
            suspect_vpa_or_account="fraudster@okicici",
            suspect_phone="+919999888877",
            summary="Caller impersonated CBI officer and coerced UPI transfer.",
        )
    )
    assert packet["ready_for_submission"] is True
    assert packet["validation_issues"] == []
    assert "75,000.00" in packet["narrative_text"]
    assert "433812345678" in packet["narrative_text"]


def test_build_ncrp_packet_invalid_utr():
    packet = build_ncrp_packet(
        ComplaintInput(
            complainant_name="Aarav Sharma",
            complainant_phone="+919876543210",
            incident_category="UPI Fraud",
            incident_timestamp="2026-12-03T18:30:00Z",
            amount_inr=5000.0,
            utr_number="123",
            suspect_vpa_or_account="bad-vpa@",
            suspect_phone="",
            summary="Phishing link transfer.",
        )
    )
    assert packet["ready_for_submission"] is False
    assert len(packet["validation_issues"]) == 2
