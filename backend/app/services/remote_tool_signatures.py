"""Remote-access tool & banking screen-share threat evaluation."""

from __future__ import annotations

REMOTE_ACCESS_SIGNATURES: tuple[str, ...] = (
    "anydesk",
    "teamviewer",
    "rustdesk",
    "ultraviewer",
    "ammyy",
    "supremo",
    "awesun",
)

SENSITIVE_BANKING_DOMAINS: tuple[str, ...] = (
    "sbi.co.in",
    "onlinesbi.sbi",
    "hdfcbank.com",
    "icicibank.com",
    "axisbank.com",
    "paytm.com",
    "phonepe.com",
    "npci.org.in",
)


def evaluate_remote_risk(
    active_url: str,
    screen_share_active: bool = False,
    detected_processes_or_downloads: list[str] | None = None,
) -> dict:
    """Evaluate whether a user is exposed to remote-access or screen-share fraud."""
    url_lower = active_url.lower()
    items = [p.lower() for p in (detected_processes_or_downloads or [])]

    matched_tools = [
        sig for sig in REMOTE_ACCESS_SIGNATURES if any(sig in item for item in items) or sig in url_lower
    ]
    on_sensitive_tab = any(dom in url_lower for dom in SENSITIVE_BANKING_DOMAINS)

    score = 0
    triggers: list[str] = []

    if matched_tools:
        score += 55
        triggers.append(f"remote_tool_detected:{','.join(matched_tools)}")
    if screen_share_active and on_sensitive_tab:
        score += 45
        triggers.append("screen_share_on_sensitive_banking_tab")
    elif screen_share_active:
        score += 20
        triggers.append("screen_share_active")

    score = min(score, 100)
    verdict = "critical" if score >= 70 else "warning" if score >= 40 else "safe"
    return {
        "active_url": active_url,
        "on_sensitive_tab": on_sensitive_tab,
        "matched_tools": matched_tools,
        "risk_score": score,
        "verdict": verdict,
        "triggers": triggers,
        "panic_overlay_recommended": verdict == "critical",
    }
