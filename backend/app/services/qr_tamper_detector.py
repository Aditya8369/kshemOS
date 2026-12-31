import re
from urllib.parse import parse_qs, unquote, urlparse

UPI_SCHEME_PREFIX = "upi://pay"

PERSONAL_VPA_HANDLES = {
    "ybl",
    "okicici",
    "okhdfcbank",
    "oksbi",
    "okaxis",
    "paytm",
    "ibl",
    "axl",
    "fbl",
    "upi",
    "apl",
    "abfspay",
    "icici",
}

MERCHANT_HANDLE_HINTS = (
    "bharatpe",
    "paytmqr",
    "gpay",
    "merchant",
    "razorpay",
    "pinelabs",
    "m swipe",
    "mswipe",
    "pos",
    "biz",
    "store",
)

STOP_WORDS = {"the", "and", "of", "in", "pvt", "ltd", "limited", "llp", "store", "shop", "mart", "enterprises", "traders", "ms"}

SAFETY_CHECKLIST = [
    "Always verify the Payee Name (pn) displayed inside your UPI app before entering your PIN—it must match the physical shop name.",
    "Run a finger lightly over the printed QR standee to check for thin translucent or glossy replacement stickers pasted on top.",
    "Shopkeepers should inspect counter standees each morning and evening, especially on outdoor or unmanned billing counters.",
    "Enable a voice-box / soundbox payment alert so staff immediately hear the credited amount and recipient account.",
    "If you discover a tampered QR sticker, preserve a clear photo of the standee, note the decoded VPA (pa), report to your bank/PSP and dial 1930.",
]


def _normalize_tokens(name: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (name or "").lower())
    return {tok for tok in cleaned.split() if len(tok) >= 2 and tok not in STOP_WORDS}


def _name_similarity(expected: str, decoded: str) -> float:
    exp_tokens = _normalize_tokens(expected)
    dec_tokens = _normalize_tokens(decoded)
    if not exp_tokens or not dec_tokens:
        return 0.0
    overlap = exp_tokens.intersection(dec_tokens)
    return round(len(overlap) / max(len(exp_tokens), len(dec_tokens)), 2)


def _parse_upi_uri(raw_uri: str) -> dict:
    cleaned = (raw_uri or "").strip()
    if not cleaned:
        return {"valid_uri": False, "pa": None, "pn": None, "mc": None, "am": None, "tn": None, "raw": ""}

    if cleaned.lower().startswith(UPI_SCHEME_PREFIX):
        parsed = urlparse(cleaned)
        params = parse_qs(parsed.query)
        return {
            "valid_uri": True,
            "pa": unquote((params.get("pa") or [""])[0]).strip().lower() or None,
            "pn": unquote((params.get("pn") or [""])[0]).strip() or None,
            "mc": (params.get("mc") or [None])[0],
            "am": (params.get("am") or [None])[0],
            "tn": unquote((params.get("tn") or [""])[0]).strip() or None,
            "raw": cleaned,
        }

    # Allow bare VPA fallback if user only pasted the address
    if "@" in cleaned and " " not in cleaned:
        return {
            "valid_uri": False,
            "pa": cleaned.lower(),
            "pn": None,
            "mc": None,
            "am": None,
            "tn": None,
            "raw": cleaned,
        }

    return {"valid_uri": False, "pa": None, "pn": None, "mc": None, "am": None, "tn": None, "raw": cleaned}


def verify_qr_standee_integrity(
    decoded_qr_uri: str = "",
    decoded_pa: str = "",
    decoded_pn: str = "",
    expected_shop_name: str = "",
    expected_vpa: str = "",
    merchant_category_code: str = "",
) -> dict:
    parsed = _parse_upi_uri(decoded_qr_uri)
    pa = (decoded_pa or parsed["pa"] or "").strip().lower()
    pn = (decoded_pn or parsed["pn"] or "").strip()
    mc = (merchant_category_code or parsed["mc"] or "").strip()
    expected_name = (expected_shop_name or "").strip()
    expected_addr = (expected_vpa or "").strip().lower()

    if not pa and not pn:
        raise ValueError("Provide a decoded UPI QR URI (upi://pay?pa=...&pn=...) or a Payee VPA (pa).")

    risk_score = 0
    flags = []

    handle = pa.split("@", 1)[1] if "@" in pa else ""
    user_part = pa.split("@", 1)[0] if "@" in pa else pa

    if expected_addr and pa and pa != expected_addr:
        risk_score += 55
        flags.append(
            {
                "code": "EXPECTED_VPA_MISMATCH",
                "severity": "critical",
                "title": f"Decoded VPA Mismatch ({pa} ≠ {expected_addr})",
                "detail": "The scanned QR routes funds to a different VPA than the shopkeeper's registered standee VPA. High likelihood of a sticker overlay.",
            }
        )

    similarity = _name_similarity(expected_name, pn) if (expected_name and pn) else 1.0
    if expected_name and pn and similarity < 0.35:
        risk_score += 42
        flags.append(
            {
                "code": "PAYEE_NAME_MISMATCH",
                "severity": "critical",
                "title": f"Payee Name Mismatch ('{pn}' vs '{expected_name}')",
                "detail": "The decoded payee name does not match the registered shop name. Verify before paying or allowing customers to scan.",
            }
        )
    elif expected_name and pn and similarity < 0.7:
        risk_score += 18
        flags.append(
            {
                "code": "PARTIAL_PAYEE_NAME_DRIFT",
                "severity": "medium",
                "title": f"Partial Payee Name Difference ('{pn}' vs '{expected_name}')",
                "detail": "Some words differ between the QR payee name and shop signage. Confirm with the cashier.",
            }
        )

    is_personal_handle = handle in PERSONAL_VPA_HANDLES
    is_merchant_vpa = any(hint in pa for hint in MERCHANT_HANDLE_HINTS) or (mc and mc != "0000")

    if is_personal_handle and not is_merchant_vpa:
        if expected_name and (not pn or similarity < 0.7):
            risk_score += 28
            flags.append(
                {
                    "code": "PERSONAL_VPA_ON_MERCHANT_STANDEE",
                    "severity": "high",
                    "title": f"Personal Consumer UPI Handle Detected ({pa})",
                    "detail": "Commercial standees typically carry merchant category codes (mc) or PSP merchant handles rather than mismatched personal handles.",
                }
            )
        else:
            risk_score += 12
            flags.append(
                {
                    "code": "PERSONAL_HANDLE_NO_MCC",
                    "severity": "low",
                    "title": f"Personal Handle Without Merchant Code ({pa})",
                    "detail": "Small shops sometimes use personal UPI handles; confirm the owner's full name matches before paying.",
                }
            )

    if parsed["am"]:
        risk_score += 20
        flags.append(
            {
                "code": "HARDCODED_AMOUNT_IN_STANDEE",
                "severity": "high",
                "title": f"Pre-filled Hardcoded Amount in Static Standee (INR {parsed['am']})",
                "detail": "Static countertop QR standees generally do not embed a fixed payment amount unless printed for a specific bill.",
            }
        )

    if re.search(r"^\d{10}$", user_part) and expected_name and similarity < 0.5:
        risk_score += 18
        flags.append(
            {
                "code": "NUMERIC_MOBILE_ALIAS_MISMATCH",
                "severity": "high",
                "title": f"Personal 10-Digit Mobile VPA on Mismatched Name ({pa})",
                "detail": "Overlay stickers commonly point to a disposable 10-digit mobile-linked UPI account.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "likely_tampered_qr_overlay"
        recommendation = (
            "STOP — DO NOT PAY. Strong indicators of a fraudulent sticker overlay. "
            "Alert the shopkeeper immediately, photograph the standee, and report the decoded VPA to 1930 / the bank."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "suspicious_qr_mismatch"
        recommendation = (
            "Confirm the payee name and last 4 digits of the owner's account verbally with the cashier before entering your UPI PIN."
        )
    else:
        risk_band = "low"
        verdict = "qr_matches_registered_merchant"
        recommendation = (
            "Decoded VPA and payee name align with the expected merchant details. Still verify the name displayed on the UPI PIN screen."
        )

    return {
        "decoded": {
            "pa": pa or None,
            "pn": pn or None,
            "mc": mc or None,
            "am": parsed["am"],
            "tn": parsed["tn"],
            "handle": handle or None,
            "is_valid_upi_uri": parsed["valid_uri"],
        },
        "expected": {
            "shop_name": expected_name or None,
            "vpa": expected_addr or None,
        },
        "name_similarity": similarity,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "safety_checklist": SAFETY_CHECKLIST,
    }