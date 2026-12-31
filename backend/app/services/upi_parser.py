import math
import re
from urllib.parse import parse_qs, unquote, urlparse

UPI_VPA_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9.-]{1,64}$")

TRUSTED_MERCHANT_HANDLES = {
    "ybl",
    "ibl",
    "axl",
    "okaxis",
    "okhdfcbank",
    "okicici",
    "oksbi",
    "paytm",
    "upi",
    "icici",
    "hdfcbank",
    "sbi",
    "kotak",
    "indus",
}

SUSPICIOUS_VPA_KEYWORDS = {
    "refund",
    "cashback",
    "reward",
    "prize",
    "lottery",
    "olx",
    "army",
    "customs",
    "cbi",
    "police",
    "rbi",
    "court",
    "kyc",
    "helpdesk",
    "support",
    "verify",
    "clearance",
    "escrow",
    "parcel",
}

COLLECT_LURE_NOTE_KEYWORDS = {
    "receive",
    "refund",
    "cashback",
    "prize",
    "won",
    "winner",
    "claim",
    "reward",
    "salary",
    "bonus",
    "reversal",
    "verification",
    "pin to receive",
    "scan to get",
    "release amount",
    "olx payment",
}

HIGH_RISK_MCC_CODES = {
    "0000": "Unverified / Personal P2P Transfer (No Merchant Category)",
    "4829": "Money Transfer / Quasi-Cash",
    "6012": "Financial Institutions — Manual Cash",
    "7995": "Betting / Gambling",
}

KNOWN_SAFE_MCC_CODES = {
    "5411": "Grocery Stores / Supermarkets",
    "5812": "Eating Places / Restaurants",
    "5912": "Drug Stores / Pharmacies",
    "4111": "Local / Suburban Commuter Transport",
    "4900": "Utilities (Electric, Gas, Water)",
    "5311": "Department Stores",
    "5732": "Electronics Stores",
}


def _bounded_unquote(raw_uri: str, max_passes: int = 2) -> tuple[str, bool]:
    current = (raw_uri or "").strip()
    changed_multi = False
    for pass_idx in range(max_passes):
        decoded = unquote(current)
        if decoded == current:
            break
        if pass_idx > 0:
            changed_multi = True
        current = decoded
    return current, changed_multi


def _validate_upi_amount(am_raw: str) -> tuple[float | None, bool]:
    if not am_raw:
        return None, False
    try:
        amount = float(am_raw)
    except ValueError:
        return None, True
    if not math.isfinite(amount) or amount <= 0:
        return None, True
    if "." in am_raw and len(am_raw.split(".", 1)[1]) > 2:
        return amount, True
    return amount, False


def _detect_duplicate_params(raw_params: dict[str, list[str]]) -> list[str]:
    collisions: list[str] = []
    seen_values: dict[str, set[str]] = {}
    for key, values in raw_params.items():
        lk = key.lower()
        bucket = seen_values.setdefault(lk, set())
        for v in values:
            bucket.add(v.strip())
    for lk in sorted(seen_values):
        if len(seen_values[lk]) > 1:
            collisions.append(lk)
    return collisions


def inspect_upi_uri(raw_uri: str) -> dict:
    cleaned, double_encoded = _bounded_unquote(raw_uri)
    if not cleaned:
        raise ValueError("Provide a upi://pay URI or QR payload string to inspect.")

    lower_raw = cleaned.lower()
    if not lower_raw.startswith("upi://"):
        if UPI_VPA_PATTERN.match(cleaned):
            cleaned = f"upi://pay?pa={cleaned}"
        else:
            raise ValueError(
                "Invalid UPI payload. Expected a 'upi://pay?pa=...' URI or a valid VPA handle."
            )

    parsed = urlparse(cleaned)
    action_type = (parsed.netloc or "pay").lower()
    raw_params = parse_qs(parsed.query, keep_blank_values=True)
    duplicate_param_keys = _detect_duplicate_params(raw_params)
    params = {k.lower(): (v[0].strip() if v else "") for k, v in raw_params.items()}

    pa = params.get("pa", "")
    pn = params.get("pn", "")
    am_raw = params.get("am", "")
    cu = params.get("cu", "INR").upper()
    tn = params.get("tn", "")
    mc = params.get("mc", "")
    tr = params.get("tr", "")
    mode = params.get("mode", "")

    amount, malformed_amount = _validate_upi_amount(am_raw)
    non_inr_currency = bool(cu and cu != "INR")
    unusual_action = action_type not in ("pay",)

    vpa_valid = bool(UPI_VPA_PATTERN.match(pa))
    vpa_user, vpa_handle = (pa.split("@", 1) if "@" in pa else (pa, ""))
    vpa_lower = pa.lower()
    note_lower = f"{tn} {pn}".lower()

    risk_score = 0
    flags = []

    if action_type not in {"pay", "collect"}:
        risk_score += 20
        flags.append(
            {
                "code": "NON_STANDARD_UPI_SCHEME_ACTION",
                "severity": "medium",
                "title": f"Unusual UPI Action Path (upi://{action_type})",
                "detail": "Standard QR payments use upi://pay. Alternate paths may indicate a tampered payload.",
            }
        )

    if action_type == "collect":
        risk_score += 35
        flags.append(
            {
                "code": "UPI_COLLECT_PULL_REQUEST",
                "severity": "critical",
                "title": "Debit Collect Request Detected",
                "detail": "Approving a collect request ALWAYS debits your account; it never credits money.",
            }
        )

    if not vpa_valid:
        risk_score += 35
        flags.append(
            {
                "code": "MALFORMED_PAYEE_VPA",
                "severity": "high",
                "title": "Malformed or Missing Payee VPA (pa)",
                "detail": f"Payee address '{pa or 'EMPTY'}' does not conform to standard user@bankhandle format.",
            }
        )
    elif vpa_handle.lower() not in TRUSTED_MERCHANT_HANDLES:
        risk_score += 15
        flags.append(
            {
                "code": "UNRECOGNIZED_PSP_HANDLE",
                "severity": "medium",
                "title": f"Uncommon PSP Handle (@{vpa_handle})",
                "detail": "Handle is not among common verified Indian banking PSP suffixes; double-check payee identity.",
            }
        )

    matched_vpa_kw = sorted(
        {kw for kw in SUSPICIOUS_VPA_KEYWORDS if kw in vpa_lower}
    )
    if matched_vpa_kw:
        risk_score += 35
        flags.append(
            {
                "code": "IMPERSONATION_VPA_KEYWORD",
                "severity": "critical",
                "title": "Suspicious Refund / Authority Keyword in VPA",
                "detail": f"Payee handle contains high-risk keywords ({', '.join(matched_vpa_kw)}). Legitimate refunds do not route via personal QR codes.",
            }
        )

    matched_note_lures = sorted(
        {kw for kw in COLLECT_LURE_NOTE_KEYWORDS if kw in note_lower}
    )
    if matched_note_lures:
        risk_score += 40
        flags.append(
            {
                "code": "RECEIVE_MONEY_LURE_NOTE",
                "severity": "critical",
                "title": "Classic 'Enter PIN to Receive Money' Lure Detected",
                "detail": (
                    f"Transaction note/payee name uses credit-lure wording ({', '.join(matched_note_lures)}). "
                    "A UPI PIN is ONLY used to send money OUT of your bank account."
                ),
            }
        )

    is_personal_p2p = (not mc) or mc == "0000"
    if is_personal_p2p:
        risk_score += 15
        flags.append(
            {
                "code": "UNVERIFIED_PERSONAL_P2P_VPA",
                "severity": "medium",
                "title": "Unverified Personal Account (No Merchant Category Code)",
                "detail": (
                    "Missing or 0000 merchant category code (mc). "
                    "Verified businesses usually expose a 4-digit MCC (e.g., 5411, 5812)."
                ),
            }
        )
    elif mc in HIGH_RISK_MCC_CODES:
        risk_score += 20
        flags.append(
            {
                "code": "HIGH_RISK_MCC_CATEGORY",
                "severity": "high",
                "title": f"High-Risk Merchant Category ({mc})",
                "detail": HIGH_RISK_MCC_CODES[mc],
            }
        )

    if amount is not None:
        if amount >= 25000:
            risk_score += 30
            flags.append(
                {
                    "code": "PREFILLED_HIGH_AMOUNT",
                    "severity": "high",
                    "title": f"Pre-Filled High Debit Amount (INR {amount:,.2f})",
                    "detail": "QR payload locks in a high transfer amount so rushed users accidentally authorize large debits.",
                }
            )
        elif amount >= 5000:
            risk_score += 15
            flags.append(
                {
                    "code": "PREFILLED_ELEVATED_AMOUNT",
                    "severity": "medium",
                    "title": f"Pre-Filled Transfer Amount (INR {amount:,.2f})",
                    "detail": "Confirm this exact amount before entering your UPI PIN.",
                }
            )
        if is_personal_p2p and amount >= 10000:
            risk_score += 15
            flags.append(
                {
                    "code": "HIGH_AMOUNT_TO_PERSONAL_VPA",
                    "severity": "high",
                    "title": "Large Pre-Filled Debit to Personal VPA",
                    "detail": "Pre-filled QR codes routing large amounts to non-merchant accounts are common in marketplace/OLX scams.",
                }
            )

    if cu != "INR":
        risk_score += 10
        flags.append(
            {
                "code": "NON_INR_CURRENCY_FIELD",
                "severity": "low",
                "title": f"Unexpected Currency Code ({cu})",
                "detail": "Domestic UPI payloads should specify INR.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        verdict = "dangerous_debit_trap"
        recommendation = (
            "DO NOT SCAN OR ENTER YOUR UPI PIN. This payload attempts to pull money from your account "
            "under a refund/reward/authority pretext. Block the sender and report on 1930."
        )
    elif clamped_score >= 35:
        verdict = "suspicious_unverified_payload"
        recommendation = (
            "High caution advised. Verify the payee's registered bank name independently before proceeding."
        )
    else:
        verdict = "standard_payment_payload"
        recommendation = (
            "No common collect-lure or impersonation markers found. Remember: UPI PIN is only for sending money."
        )

    mcc_description = (
        HIGH_RISK_MCC_CODES.get(mc)
        or KNOWN_SAFE_MCC_CODES.get(mc)
        or ("Unverified / Personal P2P" if is_personal_p2p else f"Merchant Category {mc}")
    )

    return {
        "raw_uri": raw_uri.strip(),
        "action_type": action_type,
        "verdict": verdict,
        "risk_score": clamped_score,
        "recommendation": recommendation,
        "fields": {
            "pa": pa,
            "pn": pn or "Not Provided",
            "am": amount,
            "cu": cu,
            "tn": tn or "None",
            "mc": mc or "0000",
            "mcc_description": mcc_description,
            "tr": tr or None,
            "mode": mode or None,
            "vpa_user": vpa_user,
            "vpa_handle": vpa_handle,
            "is_valid_vpa": vpa_valid,
            "is_verified_merchant": not is_personal_p2p,
        },
        "flags": flags,
    }


def parse_upi_intent_uri(raw_uri: str) -> dict:
    """
    Validate upi://pay intent parameters (pa, pn, am, cu, tn, mode) against
    known merchant whitelists and return risk flags and plain-language warnings.
    """
    base = inspect_upi_uri(raw_uri)
    fields = base.get("fields", {})
    pa = str(fields.get("pa") or "")
    vpa_user = str(fields.get("vpa_user") or "")
    vpa_handle = str(fields.get("vpa_handle") or "").lower()
    am = fields.get("am")
    cu = str(fields.get("cu") or "INR").upper()
    mode = str(fields.get("mode") or "")

    is_personal_phone_vpa = bool(re.match(r"^[6-9]\d{9}$", vpa_user))
    is_amount_locked = am is not None and float(am) > 0
    is_whitelisted_handle = vpa_handle in TRUSTED_MERCHANT_HANDLES
    is_qr_collect_mode = mode == "02"

    intent_warnings: list[str] = []
    if is_amount_locked:
        intent_warnings.append(
            f"Pre-filled locked amount (am=₹{am}): Scanning or approving this link will immediately debit ₹{am}."
        )
    if is_personal_phone_vpa:
        intent_warnings.append(
            f"Personal phone-linked VPA detected ({pa}): Not a verified commercial merchant account."
        )
    if is_qr_collect_mode:
        intent_warnings.append(
            "QR-Collect mode (mode=02) detected: Often abused in fake refund/OLX buyer traps."
        )
    if not is_whitelisted_handle:
        intent_warnings.append(
            f"Unrecognized PSP handle '@{vpa_handle}': Not in NPCI trusted merchant whitelist."
        )
    if cu != "INR":
        intent_warnings.append(f"Non-INR currency parameter (cu={cu}) detected.")

    return {
        **base,
        "is_amount_locked": is_amount_locked,
        "is_personal_phone_vpa": is_personal_phone_vpa,
        "is_whitelisted_handle": is_whitelisted_handle,
        "is_qr_collect_mode": is_qr_collect_mode,
        "intent_warnings": intent_warnings,
    }