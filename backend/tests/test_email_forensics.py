"""Tests for Advanced Email Forensics & Sender Identity Investigation."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import email_forensics as ef_router
from app.services.email_forensics_service import (
    MAX_EML_BYTES,
    EmlValidationError,
    analyze_eml_bytes,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

USER_TOKEN = "ef-citizen-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_TOKEN: {"subject": "ef-citizen", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    ef_router.email_forensics_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield


@pytest.fixture
def client():
    return TestClient(app)


SAMPLE_PHISH_EML = (
    b"From: SBI Security <alert@xn--sbi-90a.com>\r\n"
    b"To: victim@example.com\r\n"
    b"Reply-To: collect@evil-reply.xyz\r\n"
    b"Return-Path: <bounce@mailer-spoof.tk>\r\n"
    b"Subject: Urgent: Verify your account\r\n"
    b"Date: Thu, 18 Dec 2026 10:00:00 +0530\r\n"
    b"Authentication-Results: mx.example.com; spf=fail; dkim=none; dmarc=fail\r\n"
    b"Received: from unknown.evil (unknown [203.0.113.55]) by mx.example.com with ESMTP; Thu, 18 Dec 2026 10:00:00 +0530\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"\r\n"
    b"Click https://sbi-kyc-verify.xyz/login or https://sbi-kyc-verify.xyz/login to update.\r\n"
)


def test_eml_validation_rejects_bad_extension_empty_oversize_and_binary():
    with pytest.raises(EmlValidationError):
        analyze_eml_bytes("bad.txt", b"hello")
    with pytest.raises(EmlValidationError):
        analyze_eml_bytes("empty.eml", b"")
    with pytest.raises(EmlValidationError):
        analyze_eml_bytes("huge.eml", b"A" * (MAX_EML_BYTES + 1))
    with pytest.raises(EmlValidationError):
        analyze_eml_bytes("bin.eml", b"\x00\x01\x02\x03")


def test_eml_forensics_parses_headers_auth_impersonation_and_deduplicated_iocs():
    report = analyze_eml_bytes("phish.eml", SAMPLE_PHISH_EML)
    assert report["metadata"]["from_email"] == "alert@xn--sbi-90a.com"
    assert report["metadata"]["reply_to"] == "collect@evil-reply.xyz"
    assert report["metadata"]["return_path"] == "bounce@mailer-spoof.tk"
    assert report["header_forensics"]["received_hop_count"] == 1
    assert report["authentication_analysis"]["spf"]["status"] == "fail"
    assert report["authentication_analysis"]["dkim"]["status"] == "none"
    assert report["authentication_analysis"]["dmarc"]["status"] == "fail"
    assert "not independently re-verified" in report["authentication_analysis"]["trust_note"]

    ids = {f["id"] for f in report["findings"]}
    assert "return_path_mismatch" in ids
    assert "reply_to_mismatch" in ids
    assert "auth_spf_fail" in ids
    assert "auth_dmarc_fail" in ids
    assert "punycode_sender_domain" in ids
    assert report["risk_level"] == "High Risk"

    # IOCs deduplicated
    assert report["iocs"]["urls"] == ["https://sbi-kyc-verify.xyz/login"]
    assert "203.0.113.55" in report["iocs"]["ips"]


def test_api_analyze_eml_and_vault_preservation_auth(client):
    # Public analysis works without vault preservation
    ok = client.post(
        "/api/email-forensics/analyze-eml",
        data={"preserve_in_vault": "false"},
        files={"file": ("phish.eml", SAMPLE_PHISH_EML, "message/rfc822")},
    )
    assert ok.status_code == 200
    assert ok.json()["vault_preservation"]["preserved"] is False

    # Vault preservation requires authentication
    unauth = client.post(
        "/api/email-forensics/analyze-eml",
        data={"preserve_in_vault": "true"},
        files={"file": ("phish.eml", SAMPLE_PHISH_EML, "message/rfc822")},
    )
    assert unauth.status_code == 401

    # Authenticated vault preservation succeeds
    authed = client.post(
        "/api/email-forensics/analyze-eml",
        data={"preserve_in_vault": "true"},
        files={"file": ("phish.eml", SAMPLE_PHISH_EML, "message/rfc822")},
        headers={"Authorization": f"Bearer {USER_TOKEN}"},
    )
    assert authed.status_code == 200
    vp = authed.json()["vault_preservation"]
    assert vp["preserved"] is True
    assert vp["eml_artifact_id"]
    assert vp["report_artifact_id"]
