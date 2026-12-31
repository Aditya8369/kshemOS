"""Deterministic CLI spoofing & VoIP trunk anomaly scoring pipeline."""

from __future__ import annotations

import re
from typing import Any

_SPOOF_PREFIXES = ("+140", "140", "0000", "+000", "+9100")


def normalize_cli(raw: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", (raw or "").strip())
    if not cleaned:
        return ""
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    return cleaned


def score_cli_trunk_anomaly(
    *,
    claimed_cli: str,
    trunk_country_code: str = "IN",
    asserted_identity: str = "",
    calls_last_5m: int = 0,
    is_voip_ingress: bool = False,
) -> dict[str, Any]:
    """Deterministically score caller-ID format, trunk mismatch, and rapid-redial anomalies."""
    cli = normalize_cli(claimed_cli)
    asserted = normalize_cli(asserted_identity)
    cc = (trunk_country_code or "").strip().upper()

    score = 0
    reason_codes: list[str] = []

    if not cli or not re.fullmatch(r"\+?\d{6,15}", cli):
        score += 35
        reason_codes.append("MALFORMED_CLI_FORMAT")
    elif any(cli.startswith(pfx) for pfx in _SPOOF_PREFIXES):
        score += 45
        reason_codes.append("SPOOFED_PREFIX_PATTERN")

    if asserted and cli and asserted != cli:
        score += 35
        reason_codes.append("PAI_CLI_MISMATCH")

    if cc and cc != "IN" and cli.startswith("+91"):
        score += 30
        reason_codes.append("COUNTRY_TRUNK_MISMATCH")

    if is_voip_ingress and cli.startswith("+91"):
        score += 15
        reason_codes.append("INTERNATIONAL_VOIP_INDIA_CLI")

    if calls_last_5m >= 10:
        score += 25
        reason_codes.append("RAPID_REDIAL_BURST")
    elif calls_last_5m >= 5:
        score += 12
        reason_codes.append("ELEVATED_REDIAL_VELOCITY")

    final_score = min(100, score)
    severity = "critical" if final_score >= 70 else "high" if final_score >= 45 else "medium" if final_score >= 25 else "low"

    return {
        "normalized_cli": cli,
        "risk_score": final_score,
        "severity": severity,
        "reason_codes": sorted(set(reason_codes)),
        "uncertainty_note": "Anomaly indicator only; does not establish fraud without carrier attestation.",
    }
