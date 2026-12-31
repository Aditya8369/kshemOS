"""Unit and API tests for loan-app harassment & contact-scraping classifier (#1117)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import loan_harassment
from app.services.loan_harassment_classifier import classify_loan_harassment_evidence


def test_classifies_extortion_and_contact_scraping_with_redaction():
    res = classify_loan_harassment_evidence(
        messages=["We will send morphed photo to your contact list and called my mother 9876543210"],
        call_count_24h=12,
        requested_permissions=["READ_CONTACTS"],
        third_party_contacted=True,
    )
    assert res["severity"] == "critical"
    assert "extortion_or_defamation" in res["categories"]
    assert "illegal_contact_scraping" in res["categories"]
    assert "third_party_harassment" in res["categories"]
    assert "9876543210" not in str(res["redacted_evidence_previews"])
    assert len(res["reporting_guidance"]) == 2


def test_benign_reminder_is_low_risk():
    res = classify_loan_harassment_evidence(
        messages=["Friendly EMI due repayment reminder via official portal."]
    )
    assert res["severity"] == "low"
    assert res["categories"] == ["standard_repayment_reminder"]


def test_loan_classify_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(loan_harassment.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/loan-guard/classify",
        json={"messages": ["Will share with your contacts unless paid"], "requested_permissions": ["contacts"]},
    )
    assert resp.status_code == 200
    assert "illegal_contact_scraping" in resp.json()["categories"]
