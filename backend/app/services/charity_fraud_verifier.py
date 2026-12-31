import re
from urllib.parse import urlparse

OFFICIAL_CROWDFUNDING_DOMAINS = {
    "ketto.org",
    "milaap.org",
    "impactguru.com",
    "giveindia.org",
    "give.do",
    "pmcares.gov.in",
    "cmrf.maharashtra.gov.in",
    "donation.cmdrf.kerala.gov.in",
    "redcrossindia.org",
    "indianredcross.org",
    "unicef.in",
}

# Standard Indian 80G Unique Registration Number (URN) format:
# 10-char PAN + 1 alpha (E/F/G/etc.) + 4 digits (e.g., AAACT1234FE20214)
URN_80G_PATTERN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]{5,7}$", re.I)

# Standard FCRA registration number format (9-digit numeric, e.g., 231661234)
FCRA_PATTERN = re.compile(r"^\d{9}$")

VPA_PATTERN = re.compile(r"\b([a-zA-Z0-9._\-]{2,256}@[a-zA-Z][a-zA-Z0-9.\-]{1,64})\b")

PERSONAL_UPI_HANDLES = {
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
    "icici",
}

DISPOSABLE_TLDS = (
    ".xyz",
    ".top",
    ".shop",
    ".site",
    ".online",
    ".club",
    ".click",
    ".icu",
    ".live",
    ".vip",
    ".tk",
    ".ml",
    ".store",
)

EMERGENCY_LURE_KEYWORDS = [
    "urgent surgery",
    "last 2 hours",
    "child dying",
    "ventilator",
    "icu bill",
    "flood relief",
    "earthquake relief",
    "disaster fund",
    "donate immediately",
    "forward to 10 groups",
    "send screenshot on whatsapp",
    "double blessings",
    "100% tax free",
    "instant 80g receipt",
]

OFFICIAL_CHARITY_DIRECTORY = [
    {
        "platform": "PM CARES Fund",
        "portal": "https://www.pmcares.gov.in",
        "notes": "Official national emergency relief fund.",
    },
    {
        "platform": "GiveIndia / Give.do",
        "portal": "https://www.give.do",
        "notes": "Verified NGO and disaster relief fundraisers.",
    },
    {
        "platform": "Milaap",
        "portal": "https://milaap.org",
        "notes": "Medical and emergency crowdfunding with hospital checks.",
    },
    {
        "platform": "Ketto",
        "portal": "https://www.ketto.org",
        "notes": "Verified medical and social cause fundraisers.",
    },
    {
        "platform": "ImpactGuru",
        "portal": "https://www.impactguru.com",
        "notes": "Hospital-verified medical fundraising.",
    },
]

VERIFICATION_CHECKLIST = [
    "Verify the 80G / 12A Unique Registration Number (URN) on the official Income Tax portal (incometax.gov.in).",
    "For foreign-contribution claims, verify the 9-digit FCRA registration number on fcraonline.nic.in.",
    "Check that the UPI payee name (pn) or bank beneficiary matches a registered Trust / NGO / Hospital—avoid personal savings accounts for disaster relief.",
    "Be cautious of newly registered domains (< 30 days old) copied from viral WhatsApp disaster or medical messages.",
    "If you spot a cloned QR code or fake charity link, preserve screenshots/UTRs and report on 1930 / cybercrime.gov.in.",
]


def _extract_host(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
    return parsed.scheme.lower(), (parsed.hostname or "").lower().rstrip(".")


def _is_official_domain(host: str) -> bool:
    if not host:
        return False
    return host in OFFICIAL_CROWDFUNDING_DOMAINS or any(
        host.endswith(f".{dom}") for dom in OFFICIAL_CROWDFUNDING_DOMAINS
    )


def _validate_80g(raw_80g: str) -> dict:
    cleaned = re.sub(r"[\s\-]", "", (raw_80g or "").strip().upper())
    if not cleaned:
        return {"provided": False, "value": None, "format_valid": False}
    return {
        "provided": True,
        "value": cleaned,
        "format_valid": bool(URN_80G_PATTERN.match(cleaned)),
    }


def _validate_fcra(raw_fcra: str) -> dict:
    cleaned = re.sub(r"[\s\-]", "", (raw_fcra or "").strip())
    if not cleaned:
        return {"provided": False, "value": None, "format_valid": False}
    return {
        "provided": True,
        "value": cleaned,
        "format_valid": bool(FCRA_PATTERN.match(cleaned)),
    }


def verify_charity_campaign(
    campaign_name: str = "",
    campaign_url: str = "",
    claimed_80g_urn: str = "",
    claimed_fcra_id: str = "",
    domain_age_days: int = 365,
    beneficiary_account_type: str = "trust_or_hospital",
    upi_vpa: str = "",
    payee_name: str = "",
    appeal_text: str = "",
) -> dict:
    clean_name = (campaign_name or "").strip()
    clean_url = (campaign_url or "").strip()
    clean_vpa = (upi_vpa or "").strip().lower()
    clean_payee = (payee_name or "").strip()
    clean_text = (appeal_text or "").strip()

    if not clean_name and not clean_url and not clean_vpa and not clean_text:
        raise ValueError(
            "Provide a campaign name, URL, UPI VPA, or appeal text to verify."
        )

    risk_score = 0
    flags = []

    check_80g = _validate_80g(claimed_80g_urn)
    if check_80g["provided"] and not check_80g["format_valid"]:
        risk_score += 28
        flags.append(
            {
                "code": "INVALID_80G_URN_FORMAT",
                "severity": "critical",
                "title": f"Malformed 80G Tax Exemption URN ({check_80g['value']})",
                "detail": "Does not match typical 15–17 character CBDT 80G Unique Registration Number syntax.",
            }
        )

    check_fcra = _validate_fcra(claimed_fcra_id)
    if check_fcra["provided"] and not check_fcra["format_valid"]:
        risk_score += 28
        flags.append(
            {
                "code": "INVALID_FCRA_FORMAT",
                "severity": "critical",
                "title": f"Malformed FCRA Registration ID ({check_fcra['value']})",
                "detail": "Standard FCRA registration numbers are typically 9-digit numeric identifiers.",
            }
        )

    scheme = ""
    host = ""
    is_official = False
    if clean_url:
        scheme, host = _extract_host(clean_url)
        is_official = _is_official_domain(host)
        if not is_official and host:
            risk_score += 18
            flags.append(
                {
                    "code": "UNLISTED_CROWDFUNDING_DOMAIN",
                    "severity": "medium",
                    "title": f"Unlisted Fundraising Domain ({host})",
                    "detail": "Domain is not on the curated whitelist of major Indian crowdfunding or official relief portals.",
                }
            )
        if any(host.endswith(tld) for tld in DISPOSABLE_TLDS):
            risk_score += 28
            flags.append(
                {
                    "code": "DISPOSABLE_CHARITY_TLD",
                    "severity": "high",
                    "title": f"High-Risk Disposable TLD ({host})",
                    "detail": "Low-cost TLDs are frequently used in short-lived disaster-relief phishing sites.",
                }
            )
        if scheme == "http":
            risk_score += 14
            flags.append(
                {
                    "code": "INSECURE_HTTP_DONATION_SITE",
                    "severity": "medium",
                    "title": f"Unencrypted HTTP Donation Link ({host})",
                    "detail": "Legitimate fundraising portals enforce HTTPS.",
                }
            )

    if domain_age_days < 30 and not is_official:
        risk_score += 32
        flags.append(
            {
                "code": "NEWLY_REGISTERED_DOMAIN",
                "severity": "critical",
                "title": f"Newly Registered Domain (~{domain_age_days} day(s) old)",
                "detail": "Freshly created domains launched right after a disaster or viral post carry high fraud risk.",
            }
        )
    elif domain_age_days < 90 and not is_official:
        risk_score += 16
        flags.append(
            {
                "code": "YOUNG_DOMAIN_AGE",
                "severity": "medium",
                "title": f"Young Fundraising Domain (~{domain_age_days} days old)",
                "detail": "Verify NGO registration and independent media references before donating.",
            }
        )

    if beneficiary_account_type == "personal_savings":
        risk_score += 34
        flags.append(
            {
                "code": "PERSONAL_VS_TRUST_ACCOUNT_MISMATCH",
                "severity": "critical",
                "title": "Personal Savings Account Used for Trust / Disaster Relief",
                "detail": "Verified NGOs and relief drives typically collect into registered trust, society, or hospital escrow accounts.",
            }
        )

    vpa_list = set(VPA_PATTERN.findall(f"{clean_vpa} {clean_text}"))
    if clean_vpa and "@" in clean_vpa:
        vpa_list.add(clean_vpa)

    personal_vpas = [
        v for v in sorted(vpa_list) if "@" in v and v.split("@", 1)[1].lower() in PERSONAL_UPI_HANDLES
    ]
    if personal_vpas:
        risk_score += 30
        flags.append(
            {
                "code": "PERSONAL_UPI_VPA_ON_APPEAL",
                "severity": "high",
                "title": f"Personal Consumer UPI Handle ({', '.join(personal_vpas)})",
                "detail": "Confirm that the UPI payee name matches the intended hospital or registered NGO before paying.",
            }
        )

    lower_text = f"{clean_name} {clean_text}".lower()
    urgency_hits = sorted({kw for kw in EMERGENCY_LURE_KEYWORDS if kw in lower_text})
    if urgency_hits:
        risk_score += min(28, 12 + len(urgency_hits) * 5)
        flags.append(
            {
                "code": "EMOTIONAL_URGENCY_AND_FORWARDING",
                "severity": "high",
                "title": "High-Pressure Emotional Urgency / Forwarding Language",
                "detail": f"Matched cues: {', '.join(urgency_hits)}.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "likely_fraudulent_charity_appeal"
        recommendation = (
            "Do not donate via this link or personal UPI QR. Verify the cause directly through an official relief fund "
            "or hospital-verified platform. Report suspected charity fraud on 1930 / cybercrime.gov.in."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "unverified_campaign_caution"
        recommendation = (
            "Verify the 80G/FCRA number and hospital/NGO contact independently before contributing."
        )
    elif is_official and clamped_score < 20:
        risk_band = "low"
        verdict = "official_platform_matched"
        recommendation = (
            "Domain matches a known crowdfunding or official relief platform. Still review individual fundraiser documents inside the platform."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_charity_fraud_markers"
        recommendation = (
            "No overt tax-ID mismatch or personal-account red flags detected. Confirm the beneficiary independently."
        )

    return {
        "campaign_name": clean_name or "Unnamed Campaign",
        "hostname": host or None,
        "is_official_domain": is_official,
        "domain_age_days": max(0, int(domain_age_days)),
        "check_80g": check_80g,
        "check_fcra": check_fcra,
        "payee_name": clean_payee or None,
        "personal_vpas_found": personal_vpas,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "official_directory": OFFICIAL_CHARITY_DIRECTORY,
        "verification_checklist": VERIFICATION_CHECKLIST,
    }