"""Unit and API tests for email forensics DKIM/SPF/DMARC alignment scorer (#1109)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import email_forensics
from app.services.email_alignment_scorer import score_email_alignment


def test_detects_misaligned_from_return_path_and_failed_auth():
    headers = (
        "From: \"support@sbi.co.in\" <alert@evil-phish.xyz>\n"
        "Return-Path: <bounce@mailer.ru>\n"
        "Authentication-Results: mx.example.com; spf=fail; dkim=fail; dmarc=fail\n"
        "Received: from a by b\n"
        "Received: from b by c\n"
    )
    res = score_email_alignment(headers)
    assert res["severity"] == "critical"
    assert res["alignment"]["from_return_aligned"] is False
    assert "from_return_path_mismatch" in res["flags"]
    assert "display_name_domain_mismatch" in res["flags"]
    assert res["received_hop_count"] == 2


def test_clean_aligned_headers_score_low():
    headers = (
        "From: Alerts <no-reply@sbi.co.in>\n"
        "Return-Path: <bounce@sbi.co.in>\n"
        "Authentication-Results: mx.example.com; spf=pass; dkim=pass; dmarc=pass\n"
    )
    res = score_email_alignment(headers)
    assert res["spoof_score"] == 0
    assert res["severity"] == "low"
    assert res["alignment"]["from_return_aligned"] is True


def test_email_alignment_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(email_forensics.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/email-forensics/alignment",
        json={"raw_headers": "From: a@bank.in\nReturn-Path: <x@attacker.xyz>\n"},
    )
    assert resp.status_code == 200
    assert "from_return_path_mismatch" in resp.json()["flags"]
