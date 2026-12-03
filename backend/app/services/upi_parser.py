from urllib.parse import parse_qs, unquote, urlparse

SENSITIVE_KEYWORDS = {
    "refund",
    "cashback",
    "prize",
    "lottery",
    "kbc",
    "kyc",
    "block",
    "suspend",
    "customs",
    "cbi",
    "police",
    "arrest",
    "tax",
    "penalty",
    "bonus",
    "claim",
}

PERSONAL_HANDLES = {
    "okicici",
    "oksbi",
    "okaxis",
    "okhdfcbank",
    "ybl",
    "ibl",
    "axl",
    "paytm",
    "upi",
    "apl",
    "fbl",
}

OFFICIAL_IMPERSONATION_TERMS = {
    "rbi",
    "cbi",
    "ed",
    "ncb",
    "trai",
    "police",
    "cyber",
    "gov",
    "govt",
    "income",
    "tax",
    "customs",
    "uidai",
    "epfo",
    "irctc",
    "sbi",
    "hdfc",
    "icici",
    "refund",
    "support",
    "helpdesk",
}

COLLECT_MODES = {"01", "03", "04", "05"}


def _first_param(params: dict[str, list[str]], key: str) -> str:
    values = params.get(key) or params.get(key.upper()) or []
    return unquote(values[0]).strip() if values else ""


def inspect_upi_payload(raw_payload: str) -> dict:
    cleaned = (raw_payload or "").strip()
    if not cleaned:
        raise ValueError("Payload cannot be empty")

    if cleaned.lower().startswith("upi://"):
        parsed = urlparse(cleaned)
        scheme = parsed.scheme.lower()
        intent = parsed.netloc.lower()
        params = parse_qs(parsed.query, keep_blank_values=True)
    elif "@" in cleaned and "=" not in cleaned:
        scheme = "vpa"
        intent = "direct"
        params = {"pa": [cleaned]}
    else:
        scheme = "query"
        intent = "pay"
        params = parse_qs(cleaned.lstrip("?"), keep_blank_values=True)

    pa = _first_param(params, "pa").lower()
    pn = _first_param(params, "pn")
    am = _first_param(params, "am")
    tn = _first_param(params, "tn")
    mc = _first_param(params, "mc")
    mode = _first_param(params, "mode")
    orgid = _first_param(params, "orgid")
    url_param = _first_param(params, "url")

    risk_score = 0
    flags = []

    if intent == "collect" or mode in COLLECT_MODES:
        risk_score += 35
        flags.append({
            "code": "COLLECT_REQUEST",
            "severity": "high",
            "title": "Pull / Collect Payment Mechanism",
            "detail": "This payload initiates a debit request rather than sending money to you.",
        })

    handle = pa.split("@", 1)[1] if "@" in pa else ""
    vpa_user = pa.split("@", 1)[0] if "@" in pa else pa

    if not pa or "@" not in pa:
        risk_score += 25
        flags.append({
            "code": "INVALID_VPA",
            "severity": "medium",
            "title": "Malformed or Missing Payee VPA",
            "detail": "Standard UPI links must include a valid payee address (pa=user@bank).",
        })

    combined_identity = f"{vpa_user} {pn}".lower()
    impersonated = [
        term for term in OFFICIAL_IMPERSONATION_TERMS if term in combined_identity
    ]
    if impersonated and (handle in PERSONAL_HANDLES or not mc or mc == "0000"):
        risk_score += 35
        flags.append({
            "code": "AUTHORITY_IMPERSONATION",
            "severity": "critical",
            "title": "Official / Institutional Impersonation on Personal Handle",
            "detail": f"Uses official terms ({', '.join(sorted(set(impersonated)))}) without a verified merchant code.",
        })

    note_lower = tn.lower()
    matched_lures = [kw for kw in SENSITIVE_KEYWORDS if kw in note_lower]
    if matched_lures:
        risk_score += 30
        flags.append({
            "code": "LURE_TRANSACTION_NOTE",
            "severity": "high",
            "title": "Social-Engineering Lure in Payment Note",
            "detail": f"Transaction note contains bait keywords: {', '.join(sorted(set(matched_lures)))}.",
        })

    if am:
        try:
            amount_val = float(am)
            if amount_val >= 10000:
                risk_score += 20
                flags.append({
                    "code": "HIGH_LOCKED_AMOUNT",
                    "severity": "high",
                    "title": f"High Pre-Filled Amount (₹{amount_val:,.2f})",
                    "detail": "Amount is locked in the URI; approving PIN immediately debits this sum.",
                })
            elif amount_val > 0 and matched_lures:
                risk_score += 15
                flags.append({
                    "code": "REFUND_DEBIT_TRAP",
                    "severity": "high",
                    "title": "Classic 'Enter PIN to Receive Refund' Trap",
                    "detail": "Receiving money on UPI never requires scanning a QR or entering your UPI PIN.",
                })
        except ValueError:
            risk_score += 15
            flags.append({
                "code": "MALFORMED_AMOUNT",
                "severity": "medium",
                "title": "Invalid Amount Formatting",
                "detail": f"Non-numeric amount parameter detected: {am}",
            })

    if url_param and not url_param.lower().startswith("https://"):
        risk_score += 15
        flags.append({
            "code": "INSECURE_REFERENCE_URL",
            "severity": "medium",
            "title": "Non-HTTPS Invoice Reference URL",
            "detail": "Attached merchant reference URL lacks TLS encryption.",
        })

    risk_score = min(100, risk_score)

    if risk_score >= 70:
        risk_band = "critical"
        recommendation = "DO NOT ENTER UPI PIN. Receiving money never requires approving a UPI request or scanning a QR code."
    elif risk_score >= 40:
        risk_band = "high"
        recommendation = "High fraud probability. Verify the recipient independently before authorizing any transfer."
    elif risk_score >= 20:
        risk_band = "medium"
        recommendation = "Proceed with caution. Confirm payee name on your bank screen matches the intended recipient."
    else:
        risk_band = "low"
        recommendation = "No obvious malicious URI markers found. Still verify the recipient name before entering your PIN."

    return {
        "scheme": scheme,
        "intent": intent,
        "risk_score": risk_score,
        "risk_band": risk_band,
        "recommendation": recommendation,
        "parsed_fields": {
            "payee_vpa": pa or None,
            "payee_name": pn or None,
            "amount": am or None,
            "transaction_note": tn or None,
            "merchant_code": mc or None,
            "mode": mode or None,
            "org_id": orgid or None,
        },
        "flags": flags,
    }