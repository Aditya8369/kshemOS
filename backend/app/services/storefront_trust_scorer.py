"""Deterministic fake e-commerce storefront domain-age & trust scorer (no remote URL fetching)."""

from __future__ import annotations

from typing import Any


def score_storefront_trust(
    *,
    domain: str,
    domain_age_days: int | None = None,
    has_return_policy: bool = True,
    has_legal_address: bool = True,
    discount_ratio: float = 0.0,
    upi_prepaid_only: bool = False,
    whatsapp_only_checkout: bool = False,
) -> dict[str, Any]:
    """Compute a deterministic 0-100 fraud-risk score with itemized trust deductions."""
    clean_domain = (domain or "").strip().lower()
    if not clean_domain:
        raise ValueError("domain is required")
    if not (0.0 <= discount_ratio <= 1.0):
        raise ValueError("discount_ratio must be between 0.0 and 1.0")
    if domain_age_days is not None and domain_age_days < 0:
        raise ValueError("domain_age_days must be >= 0")

    risk_score = 0
    deductions: list[dict[str, Any]] = []
    unknown_signals: list[str] = []

    if domain_age_days is None:
        unknown_signals.append("domain_age_days")
    elif domain_age_days < 30:
        risk_score += 30
        deductions.append({"code": "NEW_DOMAIN_UNDER_30D", "points": 30, "detail": f"Domain age is {domain_age_days} day(s)."})
    elif domain_age_days < 90:
        risk_score += 15
        deductions.append({"code": "YOUNG_DOMAIN_UNDER_90D", "points": 15, "detail": f"Domain age is {domain_age_days} day(s)."})

    if discount_ratio >= 0.70:
        risk_score += 30
        deductions.append({"code": "EXTREME_DISCOUNT_RATIO", "points": 30, "detail": f"Discount ratio is {discount_ratio:.0%}."})
    elif discount_ratio >= 0.50:
        risk_score += 15
        deductions.append({"code": "HIGH_DISCOUNT_RATIO", "points": 15, "detail": f"Discount ratio is {discount_ratio:.0%}."})

    if not has_return_policy:
        risk_score += 15
        deductions.append({"code": "MISSING_RETURN_POLICY", "points": 15, "detail": "No return/refund policy declared."})
    if not has_legal_address:
        risk_score += 10
        deductions.append({"code": "MISSING_LEGAL_ADDRESS", "points": 10, "detail": "No registered business address declared."})
    if upi_prepaid_only:
        risk_score += 15
        deductions.append({"code": "UPI_PREPAID_ONLY", "points": 15, "detail": "Accepts prepaid UPI only (no COD/card protection)."})
    if whatsapp_only_checkout:
        risk_score += 15
        deductions.append({"code": "WHATSAPP_ONLY_CHECKOUT", "points": 15, "detail": "Redirects checkout exclusively to WhatsApp."})

    final_score = min(100, risk_score)
    trust_score = 100 - final_score
    risk_band = "critical" if final_score >= 75 else "high" if final_score >= 50 else "medium" if final_score >= 25 else "low"

    return {
        "domain": clean_domain,
        "risk_score": final_score,
        "trust_score": trust_score,
        "risk_band": risk_band,
        "deductions": deductions,
        "unknown_signals": unknown_signals,
        "uncertainty_note": "Domain age alone does not determine fraud status; composite indicator only.",
    }
