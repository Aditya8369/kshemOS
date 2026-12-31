"""Unified detector for RAT / screen-share coercion combined with active banking/UPI sessions."""

from __future__ import annotations

from typing import Any

KNOWN_RAT_SIGNATURES: tuple[str, ...] = (
    "anydesk",
    "teamviewer",
    "quicksupport",
    "rustdesk",
    "supremo",
    "ammyy",
    "splashtop",
    "airmirror",
)

COERCION_PHRASES: tuple[str, ...] = (
    "share your screen",
    "install anydesk",
    "download anydesk",
    "teamviewer",
    "quicksupport",
    "read the 9-digit",
    "9 digit code",
    "grant accessibility",
    "don't disconnect",
    "do not disconnect",
    "verify your kyc",
    "open your banking app",
    "open upi",
)

BANKING_URL_MARKERS: tuple[str, ...] = (
    "sbi", "hdfc", "icici", "axis", "kotak", "pnb", "upi", "paytm", "phonepe", "gpay", "netbanking", "bank"
)


def evaluate_unified_rat_coercion(
    *,
    transcript: str = "",
    active_url: str = "",
    detected_packages: list[str] | None = None,
    screen_share_active: bool = False,
    banking_session_active: bool = False,
    active_phone_call: bool = False,
    accessibility_granted: bool = False,
) -> dict[str, Any]:
    """Correlate RAT presence, coercion language, and active financial session state."""
    lower_text = (transcript or "").lower()
    lower_url = (active_url or "").lower()
    pkgs = [str(p).strip().lower() for p in (detected_packages or []) if str(p).strip()]

    matched_rat_tools = sorted(
        {
            sig
            for sig in KNOWN_RAT_SIGNATURES
            if any(sig in p for p in pkgs) or sig in lower_text
        }
    )
    matched_coercion = sorted({phrase for phrase in COERCION_PHRASES if phrase in lower_text})
    url_is_banking = any(marker in lower_url for marker in BANKING_URL_MARKERS)
    effective_banking = bool(banking_session_active or url_is_banking)

    score = 0
    reasons: list[str] = []

    if matched_rat_tools:
        # Software presence alone is NOT sufficient for high risk
        score += 20
        reasons.append(f"rat_tool_detected:{','.join(matched_rat_tools)}")
    if screen_share_active:
        score += 20
        reasons.append("screen_share_active")
    if active_phone_call:
        score += 10
        reasons.append("active_phone_call")
    if accessibility_granted:
        score += 20
        reasons.append("accessibility_permission_granted")
    if matched_coercion:
        score += min(25, 10 + 5 * len(matched_coercion))
        reasons.append("coercive_instruction_detected")

    if effective_banking and (matched_rat_tools or screen_share_active):
        score += 35
        reasons.append("active_banking_with_remote_access")

    risk_score = min(100, score)
    if risk_score >= 70:
        severity = "critical"
        intervention = "kill_switch_disconnect"
        guidance = (
            "IMMEDIATE ACTION: Disconnect the call, stop screen sharing, turn on Airplane Mode, "
            "close banking/UPI apps, and uninstall the remote-access tool immediately."
        )
    elif risk_score >= 45:
        severity = "high"
        intervention = "warn_and_pause_financial_flow"
        guidance = (
            "HIGH RISK: Do not open banking/UPI apps or read out remote-access codes while on a call."
        )
    elif matched_rat_tools and not effective_banking and not screen_share_active and not matched_coercion:
        severity = "low"
        intervention = "informational_only"
        guidance = (
            "Remote-access software detected without active banking or coercion signals. "
            "Confirm this is an authorized IT support session."
        )
    else:
        severity = "low"
        intervention = "none"
        guidance = "No active RAT coercion pattern detected."

    return {
        "risk_score": risk_score,
        "severity": severity,
        "intervention": intervention,
        "banking_session_active": effective_banking,
        "matched_rat_tools": matched_rat_tools,
        "matched_coercion_phrases": matched_coercion,
        "reasons": reasons,
        "guidance": guidance,
        "uncertainty_note": "Indicator-based risk assessment; software presence alone does not prove malicious intent.",
    }
