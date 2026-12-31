"""Unit and API tests for vernacular template validation and fallback rendering (#960)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.data.vernacular_templates import (
    SUPPORTED_LANGUAGES,
    extract_placeholders,
    render_template_safely,
    resolve_vernacular_advisory,
    validate_all_templates,
    validate_template_entry,
)
from app.routers import vernacular_alerts


def test_all_builtin_vernacular_templates_are_valid():
    report = validate_all_templates()
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["scenarios_checked"] >= 3
    assert report["languages_checked"] == len(SUPPORTED_LANGUAGES)


def test_extract_and_validate_catches_malformed_and_missing_placeholders():
    assert extract_placeholders("Pay {amount} to {helpline}") == {"amount", "helpline"}
    with pytest.raises(ValueError):
        extract_placeholders("Broken {unclosed")

    bad_template = {
        "headline": "Alert {amount}",
        "banner": "Call {helpline}",
        "spoken_alert": "Type {scam_type}",
        "family_checklist": ["Check {amount}"],
    }
    errors = validate_template_entry(
        bad_template, expected_placeholders={"amount", "helpline", "scam_type", "extra"}
    )
    assert any("extra" in e for e in errors)

    malformed = {
        "headline": "Alert {broken",
        "banner": "ok",
        "spoken_alert": "ok",
        "family_checklist": ["ok"],
    }
    assert validate_template_entry(malformed)


def test_safe_rendering_escapes_html_and_tracks_missing_variables():
    tpl = {
        "headline": "Alert: {scam_type}",
        "banner": "Amount {amount}",
        "spoken_alert": "Call {helpline}",
        "family_checklist": ["Report {scam_type}"],
    }
    rendered, missing = render_template_safely(
        tpl,
        variables={"scam_type": "<script>alert(1)</script>", "amount": "5000"},
    )
    assert "<script>" not in rendered["headline"]
    assert "&lt;script&gt;" in rendered["headline"]
    assert missing == ["helpline"]
    assert "{helpline}" in rendered["spoken_alert"]


def test_deterministic_fallback_on_unsupported_or_invalid_locale():
    unsupported = resolve_vernacular_advisory("digital_arrest", "xx")
    assert unsupported["fallback_used"] is True
    assert unsupported["fallback_reason"] == "unsupported_language"
    assert unsupported["language"]["code"] == "en"
    assert unsupported["requested_language"] == "xx"

    # Simulated invalid regional template falls back to English
    custom_advisories = {
        "test_scam": {
            "risk_level": "high",
            "templates": {
                "en": {
                    "headline": "Stop {scam_type}",
                    "banner": "Call {helpline}",
                    "spoken_alert": "Amount {amount}",
                    "family_checklist": ["Do not pay {amount}"],
                },
                "hi": {
                    "headline": "Stop {broken",
                    "banner": "Call 1930",
                    "spoken_alert": "Wait",
                    "family_checklist": ["Stop"],
                },
            },
        }
    }
    fallback = resolve_vernacular_advisory(
        "test_scam",
        "hi",
        variables={"scam_type": "KYC", "helpline": "1930", "amount": "Rs 100"},
        advisories=custom_advisories,
    )
    assert fallback["fallback_used"] is True
    assert fallback["fallback_reason"] == "invalid_template"
    assert fallback["language"]["code"] == "en"
    assert "KYC" in fallback["advisory"]["headline"]


def test_vernacular_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(vernacular_alerts.router)
    client = TestClient(test_app)

    val_resp = client.get("/api/vernacular/validate")
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True

    adv_resp = client.get("/api/vernacular/advisory?scenario=digital_arrest&lang=hi")
    assert adv_resp.status_code == 200
    assert adv_resp.json()["fallback_used"] is False
    assert adv_resp.json()["language"]["code"] == "hi"

    fb_resp = client.get("/api/vernacular/advisory?scenario=digital_arrest&lang=zz")
    assert fb_resp.status_code == 200
    assert fb_resp.json()["fallback_used"] is True
    assert fb_resp.json()["language"]["code"] == "en"

    missing_scenario = client.get("/api/vernacular/advisory?scenario=nope&lang=en")
    assert missing_scenario.status_code == 404

    preview = client.post(
        "/api/vernacular/preview",
        json={"scenario": "upi_collect_pin", "lang": "fr", "variables": {"amount": "100"}},
    )
    assert preview.status_code == 200
    assert preview.json()["fallback_used"] is True
    assert preview.json()["language"]["code"] == "en"
