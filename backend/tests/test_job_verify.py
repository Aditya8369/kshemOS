"""Tests for upgraded Job Scam Radar company, recruiter, offer-letter, and website verification."""

from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import job_verify as job_verify_router
from app.services.job_verification_service import (
    MAX_OFFER_FILE_BYTES,
    OfferDocumentValidationError,
    evaluate_job_opportunity,
    extract_offer_document_text,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    monkeypatch.setenv("JOB_VERIFY_LIVE_PROBE", "0")
    monkeypatch.setenv("URL_CHECK_LIVE_PROBE", "0")
    job_verify_router.job_verify_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def test_company_impersonation_and_recruiter_free_email_detection():
    res = evaluate_job_opportunity(
        company_name="Infosys Technologies",
        company_website="https://infosys-careers-portal.xyz",
        recruiter_email="hr.infosys@gmail.com",
        communication_channel="telegram",
        message="Pay registration fee today for immediate joining.",
    )
    ids = {i["id"] for i in res["indicators"]}
    assert "company_website_impersonation" in ids
    assert "free_recruiter_email" in ids
    assert "messaging_only_recruitment" in ids
    assert res["risk_level"] == "High Risk"
    assert res["risk_score"] >= 65
    assert "not guarantees" in res["disclaimer"]


def test_lookalike_recruiter_email_domain_mismatch():
    res = evaluate_job_opportunity(
        company_name="Acme Corp",
        company_website="https://acmecorp.com",
        recruiter_email="talent@acmec0rp.com",
    )
    ids = {i["id"] for i in res["indicators"]}
    assert "lookalike_recruiter_email_domain" in ids


def test_recruitment_portal_impersonation_and_ssrf_block(monkeypatch):
    res = evaluate_job_opportunity(
        company_name="Hiring Desk",
        job_url="https://naukri-jobs-verify.xyz/apply",
    )
    ids = {i["id"] for i in res["indicators"]}
    assert "job_portal_impersonation" in ids

    monkeypatch.setenv("JOB_VERIFY_LIVE_PROBE", "1")
    ssrf_res = evaluate_job_opportunity(
        company_name="Internal Co",
        company_website="http://127.0.0.1/admin",
    )
    ssrf_ids = {i["id"] for i in ssrf_res["indicators"]}
    assert "company_website_ssrf_blocked" in ssrf_ids


def test_offer_document_validation_rejects_bad_extensions_oversize_and_fake_pdf():
    with pytest.raises(OfferDocumentValidationError):
        extract_offer_document_text("malware.exe", b"MZ...")

    with pytest.raises(OfferDocumentValidationError):
        extract_offer_document_text("huge.txt", b"A" * (MAX_OFFER_FILE_BYTES + 1))

    with pytest.raises(OfferDocumentValidationError):
        extract_offer_document_text("fake.pdf", b"not-a-pdf-header")


def test_offer_document_txt_and_docx_extraction_and_analysis():
    txt_bytes = (
        b"Offer Letter from QuickHire\n"
        b"Please pay a security deposit of Rs. 2500 before joining.\n"
        b"Contact: quickhire.hr@gmail.com\n"
    )
    res_txt = evaluate_job_opportunity(
        company_name="QuickHire",
        offer_filename="offer.txt",
        offer_bytes=txt_bytes,
    )
    assert res_txt["offer_letter_analysis"]["uploaded"] is True
    assert "quickhire.hr@gmail.com" in res_txt["offer_letter_analysis"]["extracted_emails"]
    ids = {i["id"] for i in res_txt["indicators"]}
    assert "offer_fee_security_deposit" in ids
    assert "offer_free_email_contact" in ids

    # Build minimal valid DOCX archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            "<w:document><w:body><w:p><w:r><w:t>Offer from Acme Ltd. No interview required, pay training fee.</w:t></w:r></w:p></w:body></w:document>",
        )
    extracted = extract_offer_document_text("offer.docx", buf.getvalue())
    assert "Acme Ltd" in extracted
    assert "training fee" in extracted


def test_api_analyze_and_analyze_offer_endpoints(client):
    bad = client.post("/api/job-verify/analyze", json={})
    assert bad.status_code == 400

    ok = client.post(
        "/api/job-verify/analyze",
        json={
            "company_name": "TCS",
            "company_website": "https://tcs.com",
            "recruiter_email": "careers@tcs.com",
            "salary": "₹8,00,000/year",
            "message": "Your technical interview is scheduled via official video call.",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["company_verification"]["verification_status"] == "known_official_domain"
    assert ok.json()["risk_level"] == "Low Risk"

    upload_bad = client.post(
        "/api/job-verify/analyze-offer",
        data={"company_name": "Test"},
        files={"offer_file": ("script.js", b"alert(1)", "application/javascript")},
    )
    assert upload_bad.status_code == 400

    upload_ok = client.post(
        "/api/job-verify/analyze-offer",
        data={"company_name": "TestCorp", "recruiter_email": "hr@gmail.com"},
        files={"offer_file": ("offer.txt", b"Pay registration fee of Rs 1500.", "text/plain")},
    )
    assert upload_ok.status_code == 200
    assert upload_ok.json()["offer_letter_analysis"]["uploaded"] is True
    assert upload_ok.json()["risk_score"] >= 50
