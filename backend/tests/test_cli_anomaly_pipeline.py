"""Unit tests for CLI spoofing & VoIP trunk anomaly scoring pipeline (#1104)."""

from __future__ import annotations

from app.services.cli_anomaly_pipeline import score_cli_trunk_anomaly


def test_spoofed_prefix_and_trunk_mismatch_score_high():
    res = score_cli_trunk_anomaly(
        claimed_cli="+14098765432",
        trunk_country_code="US",
        asserted_identity="+19991112222",
        calls_last_5m=12,
        is_voip_ingress=True,
    )
    assert res["severity"] == "critical"
    assert "SPOOFED_PREFIX_PATTERN" in res["reason_codes"]
    assert "PAI_CLI_MISMATCH" in res["reason_codes"]
    assert "RAPID_REDIAL_BURST" in res["reason_codes"]


def test_clean_indian_cli_scores_low():
    res = score_cli_trunk_anomaly(
        claimed_cli="+91-98765-43210",
        trunk_country_code="IN",
        asserted_identity="+919876543210",
        calls_last_5m=1,
    )
    assert res["risk_score"] == 0
    assert res["severity"] == "low"
