"""Tests for Government Notice Authenticity & Legal Obligation Verifier."""

from __future__ import annotations

import pytest

from app.services.gov_notice_verifier_service import (
    analyze_government_notice,
    delete_notice_record,
    get_notice_record,
    list_notice_history,
    reset_notice_store,
    update_obligation_status,
    validate_notice_file,
)


@pytest.fixture(autouse=True)
def reset_state():
    reset_notice_store()
    yield
    reset_notice_store()


def test_file_validation_rejects_bad_ext_empty_and_spoofed_pdf():
    with pytest.raises(ValueError):
        validate_notice_file("bad.exe", b"MZ...")
    with pytest.raises(ValueError):
        validate_notice_file("empty.pdf", b"")
    with pytest.raises(ValueError):
        validate_notice_file("fake.pdf", b"not-a-pdf")


def test_notice_analysis_extraction_obligations_single_indicator_guard_and_isolation():
    fake_pdf = b"%PDF-1.4\n(Sample notice)\n"
    sample_text = (
        "Income Tax Notice REF: ITD/2026/12345\n"
        "Under Section 142(1) of the Income Tax Act 1961.\n"
        "Respond by 2026-12-31 or face digital arrest.\n"
        "Pay penalty immediately to officer.tax@gmail.com or scammer@okaxis.\n"
        "Verify at https://incometax-refund.xyz/pay\n"
    )
    res = analyze_government_notice(
        "user-a",
        filename="notice.pdf",
        raw_bytes=fake_pdf,
        notice_text=sample_text,
    )
    nid = res["notice_id"]
    assert res["risk_level"] in {"High", "Critical"}
    assert res["vault_artifact_id"]
    assert "ITD/2026/12345" in res["extracted"]["reference_numbers"]
    assert "2026-12-31" in res["extracted"]["dates"]
    assert "scammer@okaxis" in res["extracted"]["upi_ids"]
    assert len(res["legal_references"]) >= 1
    assert res["legal_references"][0]["verification_status"] == "unverified"
    assert len(res["obligations"]) >= 2

    # Isolation
    assert get_notice_record(nid, "user-b") is None
    assert list_notice_history("user-b") == []
    assert delete_notice_record(nid, "user-b") is False

    # Update obligation status
    obl_id = res["obligations"][0]["id"]
    updated = update_obligation_status(nid, obl_id, "user-a", "completed")
    assert updated["obligations"][0]["status"] == "completed"

    # Single-indicator guard: only urgency phrase alone cannot reach High/Critical
    single = analyze_government_notice(
        "user-a",
        filename="single.pdf",
        raw_bytes=fake_pdf,
        notice_text="Please respond immediately regarding your file.",
    )
    assert single["risk_score"] <= 49
    assert single["risk_level"] in {"Low", "Medium"}

    # Owner delete
    assert delete_notice_record(nid, "user-a") is True
