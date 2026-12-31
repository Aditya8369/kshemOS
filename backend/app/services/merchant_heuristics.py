import math
import re
from urllib.parse import urlparse

GSTIN_PATTERN = re.compile(
    r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$"
)

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_VALID_GSTIN_STATE_CODES = {
    *(f"{i:02d}" for i in range(1, 39)),
    "97",
    "99",
}

URL_DISPOSABLE_TLDS = {
    ".xyz",
    ".top",
    ".shop",
    ".site",
    ".online",
    ".club",
    ".store",
    ".click",
    ".icu",
    ".live",
    ".tk",
    ".ml",
}

TEMPLATE_POLICY_PHRASES = [
    "lorem ipsum",
    "insert company name",
    "[store name]",
    "yourstore.myshopify.com",
    "no returns or exchanges under any circumstances",
    "refund not applicable on sale items",
    "email us at gmail.com",
    "we reserve the right to change policy without notice",
]

HIGH_PRESSURE_CHECKOUT_CUES = [
    "prepaid only",
    "no cod",
    "cod not available",
    "pay via upi screenshot",
    "send payment screenshot on whatsapp",
    "only 2 left",
    "offer ends in 10 minutes",
    "hurry sale ends tonight",
    "limited stock grab fast",
]

FREEMAIL_DOMAINS = (
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "rediffmail.com",
)


def _compute_gstin_check_digit(gstin_prefix14: str) -> str:
    factor = 2
    total = 0
    for ch in reversed(gstin_prefix14):
        code_point = _GSTIN_CHARS.index(ch)
        addend = factor * code_point
        factor = 1 if factor == 2 else 2
        addend = (addend // 36) + (addend % 36)
        total += addend
    remainder = total % 36
    check_code_point = (36 - remainder) % 36
    return _GSTIN_CHARS[check_code_point]


def _validate_gstin_syntax(gstin: str) -> dict:
    cleaned = (gstin or "").strip().upper()
    if not cleaned:
        return {
            "provided": False,
            "is_valid": False,
            "state_code": None,
            "state_code_valid": False,
            "checksum_valid": False,
        }
    regex_ok = bool(GSTIN_PATTERN.match(cleaned))
    state_code = cleaned[:2] if len(cleaned) >= 2 and cleaned[:2].isdigit() else None
    state_code_valid = state_code in _VALID_GSTIN_STATE_CODES if state_code else False
    checksum_valid = False
    if regex_ok:
        checksum_valid = _compute_gstin_check_digit(cleaned[:14]) == cleaned[14]
    is_valid = regex_ok and state_code_valid and checksum_valid
    return {
        "provided": True,
        "gstin": cleaned,
        "is_valid": is_valid,
        "state_code": state_code,
        "state_code_valid": state_code_valid,
        "checksum_valid": checksum_valid,
    }


def _safe_non_negative_price(value: float) -> tuple[float, bool]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0, False
    if not math.isfinite(num) or num < 0.0:
        return 0.0, False
    return num, True


def _email_matches_store_domain(support_email: str, store_url: str) -> bool | None:
    if not support_email or "@" not in support_email or not store_url:
        return None
    email_domain = support_email.split("@", 1)[1].strip().lower().rstrip(".")
    if email_domain in FREEMAIL_DOMAINS:
        return False
    parsed = urlparse(store_url if "://" in store_url else f"https://{store_url}")
    store_host = (parsed.hostname or "").strip().lower().rstrip(".")
    if store_host.startswith("www."):
        store_host = store_host[4:]
    if not store_host or not email_domain:
        return None
    return email_domain == store_host or store_host.endswith(f".{email_domain}") or email_domain.endswith(f".{store_host}")


def audit_storefront_risk(
    store_name: str,
    store_url: str = "",
    gstin: str = "",
    registered_address: str = "",
    support_email: str = "",
    return_policy_text: str = "",
    mrp_inr: float = 0.0,
    sale_price_inr: float = 0.0,
    prepaid_only: bool = False,
    cod_available: bool = True,
    whatsapp_checkout_only: bool = False,
    has_social_proof_only: bool = False,
) -> dict:
    clean_name = (store_name or "").strip()
    clean_url = (store_url or "").strip()
    clean_policy = (return_policy_text or "").strip()
    clean_address = (registered_address or "").strip()
    clean_email = (support_email or "").strip().lower()

    if not clean_name and not clean_url:
        raise ValueError("Provide a storefront name or URL to audit.")

    risk_score = 0
    flags = []

    gstin_check = _validate_gstin_syntax(gstin)
    if not gstin_check["provided"]:
        risk_score += 22
        flags.append(
            {
                "code": "MISSING_GSTIN_DISCLOSURE",
                "severity": "high",
                "title": "Missing GSTIN / Tax Registration Disclosure",
                "detail": "Indian e-commerce entities under Consumer Protection (E-Commerce) Rules must disclose legal entity details and GSTIN.",
            }
        )
    elif not gstin_check["is_valid"]:
        risk_score += 25
        flags.append(
            {
                "code": "MALFORMED_GSTIN",
                "severity": "critical",
                "title": f"Invalid GSTIN Format ({gstin_check['gstin']})",
                "detail": "GSTIN does not conform to the 15-character Indian tax registration pattern.",
            }
        )

    if len(clean_address) < 12:
        risk_score += 18
        flags.append(
            {
                "code": "MISSING_REGISTERED_ADDRESS",
                "severity": "high",
                "title": "Missing or Incomplete Physical Registered Address",
                "detail": "Storefront lacks a verifiable street-level registered business address.",
            }
        )

    hostname = ""
    if clean_url:
        parsed = urlparse(clean_url if "://" in clean_url else f"https://{clean_url}")
        hostname = (parsed.hostname or "").lower()
        if any(hostname.endswith(tld) for tld in URL_DISPOSABLE_TLDS):
            risk_score += 20
            flags.append(
                {
                    "code": "DISPOSABLE_STOREFRONT_TLD",
                    "severity": "medium",
                    "title": f"High-Risk Storefront TLD ({hostname})",
                    "detail": "Uses a low-cost TLD frequently seen in short-lived fake Instagram/Shopify stores.",
                }
            )
        if parsed.scheme.lower() == "http":
            risk_score += 15
            flags.append(
                {
                    "code": "UNENCRYPTED_HTTP_CHECKOUT",
                    "severity": "medium",
                    "title": "Unencrypted HTTP Storefront URL",
                    "detail": "Legitimate payment checkouts operate exclusively over HTTPS.",
                }
            )

    if clean_email and any(clean_email.endswith(f"@{dom}") for dom in FREEMAIL_DOMAINS):
        risk_score += 12
        flags.append(
            {
                "code": "FREEMAIL_SUPPORT_ADDRESS",
                "severity": "medium",
                "title": "Generic Freemail Used for Customer Support",
                "detail": f"Support email '{clean_email}' uses a free personal provider instead of a domain-matched address.",
            }
        )

    if prepaid_only or not cod_available:
        risk_score += 22
        flags.append(
            {
                "code": "PREPAID_ONLY_CHECKOUT",
                "severity": "high",
                "title": "Prepaid-Only Checkout / No Cash-on-Delivery",
                "detail": "Refusal of COD combined with new or unverified store disclosures elevates non-delivery fraud risk.",
            }
        )

    if whatsapp_checkout_only:
        risk_score += 28
        flags.append(
            {
                "code": "WHATSAPP_DIRECT_UPI_CHECKOUT",
                "severity": "critical",
                "title": "Off-Platform WhatsApp / Direct UPI Payment Only",
                "detail": "Direct personal UPI transfers bypass payment-gateway chargeback and buyer-protection mechanisms.",
            }
        )

    if has_social_proof_only:
        risk_score += 12
        flags.append(
            {
                "code": "SOCIAL_DM_STOREFRONT_ONLY",
                "severity": "medium",
                "title": "Instagram / Social DM Storefront Without Independent Reviews",
                "detail": "Scammers disable comments and recycle curated story highlights to fake credibility.",
            }
        )

    discount_pct = 0.0
    if mrp_inr > 0 and sale_price_inr > 0 and sale_price_inr < mrp_inr:
        discount_pct = round(((mrp_inr - sale_price_inr) / mrp_inr) * 100, 1)
        if discount_pct >= 75:
            risk_score += 30
            flags.append(
                {
                    "code": "UNREALISTIC_DEEP_DISCOUNT",
                    "severity": "critical",
                    "title": f"Unrealistic Deep Discount ({discount_pct}% Off MRP)",
                    "detail": f"Priced at INR {sale_price_inr:,.0f} vs. MRP INR {mrp_inr:,.0f} — classic bait pricing in non-delivery storefronts.",
                }
            )
        elif discount_pct >= 60:
            risk_score += 16
            flags.append(
                {
                    "code": "STEEP_BAIT_DISCOUNT",
                    "severity": "medium",
                    "title": f"Steep Discount Ratio ({discount_pct}% Off MRP)",
                    "detail": "Verify brand authorization and seller ratings before placing prepaid orders.",
                }
            )

    lower_policy = clean_policy.lower()
    copied_hits = sorted({p for p in TEMPLATE_POLICY_PHRASES if p in lower_policy})
    pressure_hits = sorted({p for p in HIGH_PRESSURE_CHECKOUT_CUES if p in lower_policy})

    if copied_hits:
        risk_score += 22
        flags.append(
            {
                "code": "COPIED_OR_HOSTILE_RETURN_POLICY",
                "severity": "high",
                "title": "Template / Placeholder or No-Refund Policy Detected",
                "detail": f"Matched suspicious policy text: {', '.join(copied_hits)}.",
            }
        )

    if pressure_hits:
        risk_score += 18
        flags.append(
            {
                "code": "HIGH_PRESSURE_CHECKOUT_COPY",
                "severity": "high",
                "title": "Urgency / Prepaid Pressure Language Detected",
                "detail": f"Detected pressure phrases: {', '.join(pressure_hits)}.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        verdict = "high_risk_fake_storefront"
        recommendation = "DO NOT PAY VIA UPI OR PREPAID CARD. Store exhibits multiple non-delivery fraud signatures. Report suspicious URL/handle on NCH (1915) / 1930."
    elif clamped_score >= 35:
        risk_band = "high"
        verdict = "unverified_merchant_caution"
        recommendation = "Use Cash-on-Delivery only if available, or verify GSTIN on the official GST portal before ordering."
    else:
        risk_band = "low"
        verdict = "baseline_disclosures_present"
        recommendation = "Core business disclosures look present. Still prefer gateway-backed payment methods over direct personal UPI."

    return {
        "store_name": clean_name or hostname or "Unnamed Storefront",
        "hostname": hostname or None,
        "gstin_validation": gstin_check,
        "discount_pct": discount_pct,
        "merchant_risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
    }