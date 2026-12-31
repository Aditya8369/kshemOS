import re

EMAIL_DOMAIN_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})")
IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$", re.I)

URGENT_BEC_KEYWORDS = [
    "updated bank details",
    "new bank account",
    "account has changed",
    "old account frozen",
    "under audit",
    "audit freeze",
    "please remit to",
    "urgent payment",
    "overdue invoice",
    "pay today",
    "wire transfer",
    "rtgs immediately",
    "neft immediately",
    "do not call",
    "currently travelling",
    "in a meeting",
    "confidential payment",
    "revised invoice",
    "beneficiary change",
]

HOMOGLYPH_MAP = str.maketrans(
    {
        "0": "o",
        "1": "l",
        "3": "e",
        "5": "s",
        "@": "a",
        "$": "s",
    }
)

BEC_VERIFICATION_CHECKLIST = [
    "Call the supplier's finance desk using a pre-verified phone number from your ERP vendor master (do NOT use numbers inside the email signature).",
    "Require dual-control approval (CFO / Controller + AP Lead) before modifying beneficiary account numbers or IFSC codes in the ERP.",
    "Verify SPF, DKIM, and DMARC alignment directly from raw SMTP headers; reject emails where `Reply-To` diverges from `From`.",
    "Send a small INR 1 / penny-drop verification transfer only after out-of-band voice confirmation.",
    "If funds were already wired to a spoofed account, immediately alert your bank's nodal officer for an RTGS/NEFT recall, dial 1930, and report on cybercrime.gov.in.",
]


def _extract_domain(email_or_domain: str) -> str:
    cleaned = (email_or_domain or "").strip().lower()
    if not cleaned:
        return ""
    match = EMAIL_DOMAIN_PATTERN.search(cleaned)
    if match:
        return match.group(1).lower()
    return cleaned.split("/")[0].split(":")[0]


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _check_domain_lookalike(sender_domain: str, known_domain: str) -> dict:
    s_dom = _extract_domain(sender_domain)
    k_dom = _extract_domain(known_domain)
    if not s_dom or not k_dom:
        return {"is_exact_match": False, "is_lookalike": False, "distance": None, "note": "Insufficient domain data."}
    if s_dom == k_dom:
        return {"is_exact_match": True, "is_lookalike": False, "distance": 0, "note": "Sender domain matches ERP vendor master."}

    s_norm = s_dom.translate(HOMOGLYPH_MAP).replace("rn", "m")
    k_norm = k_dom.translate(HOMOGLYPH_MAP).replace("rn", "m")
    dist = _levenshtein(s_dom, k_dom)
    norm_dist = _levenshtein(s_norm, k_norm)

    is_lookalike = dist <= 2 or norm_dist <= 1 or k_dom.split(".")[0] in s_dom.split(".")[0]
    return {
        "is_exact_match": False,
        "is_lookalike": is_lookalike,
        "distance": dist,
        "sender_domain": s_dom,
        "known_domain": k_dom,
        "note": (
            f"Domain '{s_dom}' closely mimics known vendor domain '{k_dom}' (edit distance: {dist})."
            if is_lookalike
            else f"Sender domain '{s_dom}' differs from ERP vendor master domain '{k_dom}'."
        ),
    }


def _check_header_auth(raw_headers: str, spf_status: str, dkim_status: str, dmarc_status: str) -> dict:
    lower_hdr = (raw_headers or "").lower()
    spf = (spf_status or "").strip().lower()
    dkim = (dkim_status or "").strip().lower()
    dmarc = (dmarc_status or "").strip().lower()

    if not spf and "spf=" in lower_hdr:
        m = re.search(r"spf=(pass|fail|softfail|neutral|none|permerror|temperror)", lower_hdr)
        if m:
            spf = m.group(1)
    if not dkim and "dkim=" in lower_hdr:
        m = re.search(r"dkim=(pass|fail|neutral|none|permerror|temperror)", lower_hdr)
        if m:
            dkim = m.group(1)
    if not dmarc and "dmarc=" in lower_hdr:
        m = re.search(r"dmarc=(pass|fail|bestguesspass|none|permerror|temperror)", lower_hdr)
        if m:
            dmarc = m.group(1)

    return {
        "spf": spf or "unknown",
        "dkim": dkim or "unknown",
        "dmarc": dmarc or "unknown",
    }


def audit_bec_invoice_request(
    vendor_name: str = "",
    known_vendor_domain: str = "",
    sender_email: str = "",
    reply_to_email: str = "",
    raw_headers: str = "",
    spf_status: str = "",
    dkim_status: str = "",
    dmarc_status: str = "",
    known_account_last4: str = "",
    new_account_number: str = "",
    known_ifsc: str = "",
    new_ifsc: str = "",
    invoice_number: str = "",
    invoice_amount_inr: float = 0.0,
    email_body: str = "",
) -> dict:
    clean_sender = (sender_email or "").strip().lower()
    clean_reply = (reply_to_email or "").strip().lower()
    clean_known_ifsc = (known_ifsc or "").strip().upper()
    clean_new_ifsc = (new_ifsc or "").strip().upper()
    clean_new_acc = re.sub(r"\D", "", new_account_number or "")
    clean_known_last4 = re.sub(r"\D", "", known_account_last4 or "")[-4:]
    clean_body = (email_body or "").strip()

    if not clean_sender and not clean_body and not clean_new_ifsc and not clean_new_acc:
        raise ValueError("Provide a sender email, email body, or new beneficiary bank/IFSC details to audit.")

    risk_score = 0
    flags = []

    domain_check = _check_domain_lookalike(clean_sender, known_vendor_domain)
    if domain_check.get("is_lookalike"):
        risk_score += 42
        flags.append(
            {
                "code": "LOOKALIKE_SUPPLIER_DOMAIN",
                "severity": "critical",
                "title": f"Lookalike / Typosquatted Supplier Domain ({_extract_domain(clean_sender)})",
                "detail": domain_check["note"],
            }
        )
    elif known_vendor_domain and not domain_check.get("is_exact_match"):
        risk_score += 28
        flags.append(
            {
                "code": "SUPPLIER_DOMAIN_MISMATCH",
                "severity": "high",
                "title": f"Unmatched Supplier Domain ({_extract_domain(clean_sender)})",
                "detail": domain_check["note"],
            }
        )

    if clean_reply and _extract_domain(clean_reply) != _extract_domain(clean_sender):
        risk_score += 32
        flags.append(
            {
                "code": "REPLY_TO_DOMAIN_MISMATCH",
                "severity": "critical",
                "title": f"Reply-To Domain Mismatch ({clean_reply} ≠ {clean_sender})",
                "detail": "Replies are silently redirected to a different domain—a classic BEC thread-hijacking signature.",
            }
        )

    auth = _check_header_auth(raw_headers, spf_status, dkim_status, dmarc_status)
    failed_auth = [k.upper() for k, v in auth.items() if v in {"fail", "softfail", "permerror"}]
    if failed_auth:
        risk_score += min(36, 18 + len(failed_auth) * 8)
        flags.append(
            {
                "code": "EMAIL_AUTH_HEADER_FAILURE",
                "severity": "critical",
                "title": f"Email Authentication Failure ({', '.join(failed_auth)})",
                "detail": f"SPF={auth['spf']}, DKIM={auth['dkim']}, DMARC={auth['dmarc']} indicate potential sender spoofing.",
            }
        )

    if clean_new_ifsc and not IFSC_PATTERN.match(clean_new_ifsc):
        risk_score += 20
        flags.append(
            {
                "code": "MALFORMED_BENEFICIARY_IFSC",
                "severity": "high",
                "title": f"Malformed Beneficiary IFSC ({clean_new_ifsc})",
                "detail": "Does not match standard 11-character RBI IFSC format (e.g., HDFC0001234).",
            }
        )

    if clean_known_ifsc and clean_new_ifsc and clean_known_ifsc != clean_new_ifsc:
        bank_changed = clean_known_ifsc[:4] != clean_new_ifsc[:4]
        risk_score += 34 if bank_changed else 20
        flags.append(
            {
                "code": "BENEFICIARY_IFSC_CHANGE",
                "severity": "critical" if bank_changed else "high",
                "title": f"Beneficiary IFSC Changed ({clean_known_ifsc} → {clean_new_ifsc})",
                "detail": (
                    "Bank entity itself changed—requires mandatory out-of-band voice callback verification."
                    if bank_changed
                    else "Branch IFSC changed compared to ERP vendor master."
                ),
            }
        )

    if clean_known_last4 and clean_new_acc and not clean_new_acc.endswith(clean_known_last4):
        risk_score += 28
        flags.append(
            {
                "code": "BENEFICIARY_ACCOUNT_CHANGE",
                "severity": "critical",
                "title": f"Beneficiary Account Changed (***{clean_known_last4} → ***{clean_new_acc[-4:]})",
                "detail": "Do not release payment until the change is verified via dual-control ERP workflow.",
            }
        )

    urgency_hits = sorted({kw for kw in URGENT_BEC_KEYWORDS if kw in clean_body.lower()})
    if urgency_hits:
        risk_score += min(28, 12 + len(urgency_hits) * 5)
        flags.append(
            {
                "code": "BEC_URGENCY_AND_CHANGE_LANGUAGE",
                "severity": "high",
                "title": "Urgent Payment / Bank-Change Pressure Language",
                "detail": f"Detected BEC phrases: {', '.join(urgency_hits)}.",
            }
        )

    if invoice_amount_inr >= 500000 and (
        (clean_known_ifsc and clean_new_ifsc and clean_known_ifsc != clean_new_ifsc)
        or (clean_known_last4 and clean_new_acc and not clean_new_acc.endswith(clean_known_last4))
    ):
        risk_score += 14
        flags.append(
            {
                "code": "HIGH_VALUE_BANK_CHANGE_EXPOSURE",
                "severity": "high",
                "title": f"High-Value Invoice Exposure (INR {invoice_amount_inr:,.0f})",
                "detail": "Large pending invoices combined with bank-change requests carry severe diversion risk.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "hold_payment_likely_bec_spoof"
        recommendation = (
            "HOLD PAYMENT IMMEDIATELY. Do not update the vendor bank master or initiate RTGS/NEFT. "
            "Verify directly with the supplier on a pre-existing ERP phone number and preserve raw SMTP headers."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "require_out_of_band_callback"
        recommendation = (
            "Pause invoice release until dual-control approval and out-of-band voice confirmation are documented."
        )
    else:
        risk_band = "low"
        verdict = "baseline_checks_passed"
        recommendation = (
            "No overt header failures, lookalike domains, or unverified IFSC changes detected. Continue standard AP controls."
        )

    return {
        "vendor_name": (vendor_name or "Unspecified Vendor").strip(),
        "invoice_number": (invoice_number or "N/A").strip(),
        "invoice_amount_inr": round(max(0.0, float(invoice_amount_inr or 0)), 2),
        "auth_headers": auth,
        "domain_check": domain_check,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "verification_checklist": BEC_VERIFICATION_CHECKLIST,
    }