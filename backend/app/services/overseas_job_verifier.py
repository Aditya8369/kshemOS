import re

# Standard eMigrate Recruiting Agent (RA) Registration Certificate format
# e.g., B-0123/MUM/PER/1000+/5/1234/2019 or B-1234/DEL/COM/1000+/3/9876/2022
RA_LICENSE_PATTERN = re.compile(
    r"^B-\d{3,5}/[A-Z]{3,4}/(?:PER|COM|PART)/[0-9+]+/\d+/\d{3,5}/\d{4}$",
    re.I,
)

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})")

FREEMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "rediffmail.com",
    "proton.me",
    "protonmail.com",
    "zoho.com",
    "mail.com",
}

ADVANCE_FEE_KEYWORDS = [
    "visa processing fee",
    "embassy fee to personal",
    "security deposit",
    "refundable deposit",
    "air ticket advance",
    "medical clearance fee",
    "gamca fee via upi",
    "offer letter confirmation fee",
    "work permit fee",
    "poe clearance fee",
    "emigrate registration fee",
    "pay before interview",
    "transfer via western union",
    "pay to agent upi",
]

COERCIVE_CLAUSE_KEYWORDS = [
    "no interview required",
    "direct joining",
    "guaranteed visa",
    "100% visa",
    "tourist visa to work",
    "visit visa convert",
    "submit original passport immediately",
    "pay within 24 hours",
    "non-refundable if cancelled",
    "strictly confidential",
    "whatsapp only",
]

KNOWN_TARGET_COUNTRIES = {
    "uae",
    "dubai",
    "saudi",
    "qatar",
    "kuwait",
    "oman",
    "bahrain",
    "canada",
    "uk",
    "poland",
    "malta",
    "romania",
    "singapore",
    "malaysia",
}

EMIGRATE_CHECKLIST = [
    "Verify the Recruiting Agent (RA) Registration Certificate number directly on https://emigrate.gov.in.",
    "Remember: Under the Emigration Act, 1983, licensed RAs can charge no more than INR 30,000 + GST (for standard recruitment), and NEVER into personal UPI/savings accounts.",
    "Confirm the visa status independently on the destination country's official embassy or immigration portal (never trust PDF screenshots).",
    "Never travel abroad on a Tourist/Visit Visa with the promise of converting it to a Work Permit on arrival.",
    "Keep your original passport safe; do not courier it to unverified agents demanding advance cash deposits.",
    "For suspected overseas job fraud or PoE impersonation, report on https://emigrate.gov.in, 1930, or cybercrime.gov.in.",
]


def _extract_email_domain(email_or_text: str) -> str | None:
    match = EMAIL_PATTERN.search(email_or_text or "")
    return match.group(1).lower() if match else None


def verify_overseas_job_offer(
    company_name: str = "",
    agent_name: str = "",
    ra_license_number: str = "",
    hr_email: str = "",
    destination_country: str = "",
    offer_letter_text: str = "",
    demanded_fee_inr: float = 0.0,
    visa_type: str = "work_visa",
) -> dict:
    clean_company = (company_name or "").strip()
    clean_agent = (agent_name or "").strip()
    clean_ra = (ra_license_number or "").strip().upper()
    clean_email = (hr_email or "").strip().lower()
    clean_text = (offer_letter_text or "").strip()
    clean_country = (destination_country or "").strip()

    if not clean_company and not clean_text and not clean_ra:
        raise ValueError("Provide a company name, RA license number, or offer letter text to verify.")

    lower_corpus = f"{clean_company} {clean_agent} {clean_text}".lower()
    risk_score = 0
    flags = []

    ra_valid_format = bool(RA_LICENSE_PATTERN.match(clean_ra)) if clean_ra else False
    if not clean_ra:
        risk_score += 22
        flags.append(
            {
                "code": "MISSING_RA_LICENSE",
                "severity": "high",
                "title": "Missing eMigrate Recruiting Agent (RA) License Number",
                "detail": "Recruiting Indian citizens for ECR countries legally requires an MEA-issued RA Registration Certificate.",
            }
        )
    elif not ra_valid_format:
        risk_score += 32
        flags.append(
            {
                "code": "INVALID_RA_LICENSE_FORMAT",
                "severity": "critical",
                "title": f"Malformed RA License Number ({clean_ra})",
                "detail": "Does not match the standard MEA eMigrate format (e.g., B-0123/MUM/PER/1000+/5/1234/2024).",
            }
        )

    email_domain = _extract_email_domain(clean_email) or _extract_email_domain(clean_text)
    if email_domain and email_domain in FREEMAIL_DOMAINS:
        risk_score += 28
        flags.append(
            {
                "code": "PERSONAL_DOMAIN_HR_EMAIL",
                "severity": "high",
                "title": f"Personal Freemail Used for Overseas HR ({email_domain})",
                "detail": "Genuine international employers and licensed RAs rarely issue official offer letters from Gmail/Yahoo/Outlook accounts.",
            }
        )

    fee_hits = sorted({kw for kw in ADVANCE_FEE_KEYWORDS if kw in lower_corpus})
    if fee_hits:
        risk_score += min(38, 18 + len(fee_hits) * 8)
        flags.append(
            {
                "code": "ADVANCE_FEE_EXTORTION_CLAUSE",
                "severity": "critical",
                "title": "Advance-Fee / Upfront Visa Processing Demand",
                "detail": f"Detected fee extortion clauses: {', '.join(fee_hits)}.",
            }
        )

    if demanded_fee_inr > 30000:
        risk_score += 25
        flags.append(
            {
                "code": "EXCEEDS_STATUTORY_FEE_CAP",
                "severity": "high",
                "title": f"Demanded Fee Exceeds Statutory Cap (INR {demanded_fee_inr:,.0f})",
                "detail": "Under Indian Emigration Rules, licensed RA service charges are typically capped around INR 30,000 + GST.",
            }
        )

    coercive_hits = sorted({kw for kw in COERCIVE_CLAUSE_KEYWORDS if kw in lower_corpus})
    if coercive_hits:
        risk_score += min(30, 14 + len(coercive_hits) * 6)
        flags.append(
            {
                "code": "COERCIVE_OFFER_TERMS",
                "severity": "high",
                "title": "High-Pressure / Illegal Recruitment Clauses",
                "detail": f"Matched suspicious terms: {', '.join(coercive_hits)}.",
            }
        )

    if visa_type.lower() in {"tourist_visa", "visit_visa"}:
        risk_score += 35
        flags.append(
            {
                "code": "TOURIST_TO_WORK_VISA_TRAP",
                "severity": "critical",
                "title": "Tourist / Visit Visa Offered for Employment",
                "detail": "Working abroad on a tourist/visit visa is generally illegal and a common human-trafficking / cyber-scam-compound lure.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        verdict = "likely_fraudulent_offer"
        risk_band = "critical"
        recommendation = (
            "DO NOT PAY ANY UPFRONT FEE OR SURRENDER YOUR PASSPORT. Offer letter exhibits multiple overseas "
            "job scam signatures. Verify the RA on emigrate.gov.in and report suspected fraud on 1930."
        )
    elif clamped_score >= 35:
        verdict = "unverified_high_caution"
        risk_band = "high"
        recommendation = (
            "Proceed with strong caution. Independently confirm the employer's domain and RA license status "
            "on emigrate.gov.in before signing or paying."
        )
    else:
        verdict = "baseline_format_aligned"
        risk_band = "low"
        recommendation = (
            "No overt advance-fee extortion cues detected in text. Still confirm the RA license directly on emigrate.gov.in."
        )

    return {
        "company_name": clean_company or "Unspecified Employer",
        "agent_name": clean_agent or "Unspecified Agent",
        "ra_license_number": clean_ra or None,
        "ra_format_valid": ra_valid_format,
        "hr_email_domain": email_domain,
        "destination_country": clean_country or "Unspecified",
        "demanded_fee_inr": round(max(0.0, float(demanded_fee_inr)), 2),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "emigrate_checklist": EMIGRATE_CHECKLIST,
    }