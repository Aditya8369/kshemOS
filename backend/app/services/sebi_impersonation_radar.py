import re
from urllib.parse import urlparse

# Standard SEBI intermediary registration number formats
# Examples: INH000001234 (Research Analyst), INA000005678 (Investment Adviser), INZ000001234 (Stock Broker)
SEBI_REG_PATTERNS = {
    "Research Analyst (RA)": re.compile(r"^INH\d{9}$", re.I),
    "Investment Adviser (IA)": re.compile(r"^INA\d{9}$", re.I),
    "Stock Broker (SB)": re.compile(r"^INZ\d{9}$", re.I),
    "Portfolio Manager (PMS)": re.compile(r"^INP\d{9}$", re.I),
    "Foreign Portfolio Investor (FPI)": re.compile(r"^IN[A-Z]{2}FPI\d{4,}$", re.I),
}

EXTRACT_SEBI_ID_PATTERN = re.compile(r"\b(IN[HAZPB]\d{6,12})\b", re.I)

GUARANTEED_RETURN_KEYWORDS = [
    "guaranteed return",
    "100% profit",
    "assured profit",
    "daily profit",
    "double your money",
    "no loss",
    "risk-free",
    "fixed return",
    "multibagger sure shot",
    "10x return",
    "500% return",
    "weekly 30%",
    "daily 5%",
    "daily 10%",
    "sure shot call",
]

BLOCK_TRADE_AND_VIP_LURES = [
    "institutional block trade",
    "block deal",
    "qualified institutional",
    "qib quota",
    "pre-ipo allotment",
    "vip trading group",
    "fii desk",
    "upper circuit lock",
    "exclusive ipo quota",
    "special institutional account",
    "direct settlement pool",
    "margin discount",
    "zero brokerage vip",
    "whatsapp trading group",
    "professor's group",
    "assistant will guide",
]

CLONED_APP_AND_PAYMENT_CUES = [
    "download apk",
    "install from link",
    "transfer to current account",
    "third party bank account",
    "personal upi",
    "send screenshot of deposit",
    "withdraw tax first",
    "account frozen",
    "capital gains fee",
    "vip upgrade deposit",
]

SUSPICIOUS_URL_TLDS = (
    ".xyz",
    ".top",
    ".vip",
    ".club",
    ".shop",
    ".site",
    ".online",
    ".click",
    ".icu",
    ".live",
    ".apk",
)

SEBI_REPORTING_LINKS = {
    "scores_portal": "https://scores.sebi.gov.in",
    "intermediary_check": "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&intmId=14",
    "check_upi_info": "https://www.sebi.gov.in",
    "cybercrime_portal": "https://cybercrime.gov.in",
    "helpline": "1930",
    "checklist": [
        "Verify the claimed INH / INA / INZ registration number directly on SEBI's official recognised-intermediary directory.",
        "Genuine SEBI-registered brokers and advisers NEVER run WhatsApp/Telegram 'VIP institutional block-trade' groups.",
        "Never install trading apps from direct .apk links or transfer funds into third-party / personal bank accounts.",
        "Confirm the official SEBI-registered intermediary email domain matches the contact details listed on sebi.gov.in.",
        "Report impersonation, fake certificates, and cloned apps on SEBI SCORES (scores.sebi.gov.in) and dial 1930.",
    ],
}


def _validate_sebi_registration_id(raw_id: str) -> dict:
    cleaned = (raw_id or "").strip().upper()
    if not cleaned:
        return {
            "provided": False,
            "reg_id": None,
            "category": None,
            "format_valid": False,
            "note": "No SEBI registration number provided.",
        }

    for category, pattern in SEBI_REG_PATTERNS.items():
        if pattern.match(cleaned):
            return {
                "provided": True,
                "reg_id": cleaned,
                "category": category,
                "format_valid": True,
                "note": f"Matches standard SEBI {category} syntax. Cross-check legal entity name and domain on sebi.gov.in.",
            }

    return {
        "provided": True,
        "reg_id": cleaned,
        "category": "Unrecognized / Malformed",
        "format_valid": False,
        "note": "Does not match standard 12-character SEBI registration ID formats (e.g., INH000001234, INA000005678, INZ000001234).",
    }


def _inspect_app_url(raw_url: str) -> dict:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return {"provided": False, "hostname": None, "is_suspicious": False, "reason": None}

    parsed = urlparse(cleaned if "://" in cleaned else f"https://{cleaned}")
    host = (parsed.hostname or "").lower()
    lower_full = cleaned.lower()

    if lower_full.endswith(".apk") or "download-apk" in lower_full:
        return {
            "provided": True,
            "hostname": host or None,
            "is_suspicious": True,
            "reason": "Direct APK sideload link detected instead of official Google Play / Apple App Store listing.",
        }

    if any(host.endswith(tld) for tld in SUSPICIOUS_URL_TLDS):
        return {
            "provided": True,
            "hostname": host,
            "is_suspicious": True,
            "reason": f"High-risk disposable TLD ({host}) commonly used by cloned brokerage portals.",
        }

    if parsed.scheme.lower() == "http":
        return {
            "provided": True,
            "hostname": host or None,
            "is_suspicious": True,
            "reason": "Unencrypted HTTP link; legitimate trading platforms enforce HTTPS.",
        }

    return {"provided": True, "hostname": host or None, "is_suspicious": False, "reason": None}


def inspect_sebi_impersonation(
    group_name: str = "",
    claimed_entity: str = "",
    sebi_reg_id: str = "",
    app_or_site_url: str = "",
    chat_or_cert_text: str = "",
    promised_monthly_return_pct: float = 0.0,
) -> dict:
    clean_group = (group_name or "").strip()
    clean_entity = (claimed_entity or "").strip()
    clean_text = (chat_or_cert_text or "").strip()
    clean_reg = (sebi_reg_id or "").strip().upper()

    if not clean_reg and clean_text:
        found = EXTRACT_SEBI_ID_PATTERN.findall(clean_text)
        if found:
            clean_reg = found[0].upper()

    if not clean_entity and not clean_text and not clean_reg and not app_or_site_url.strip():
        raise ValueError(
            "Provide a group/entity name, SEBI registration ID, app URL, or chat/certificate text to inspect."
        )

    lower_corpus = f"{clean_group} {clean_entity} {clean_text}".lower()
    reg_check = _validate_sebi_registration_id(clean_reg)
    url_check = _inspect_app_url(app_or_site_url)

    risk_score = 0
    flags = []

    if not reg_check["provided"]:
        risk_score += 20
        flags.append(
            {
                "code": "MISSING_SEBI_REG_ID",
                "severity": "high",
                "title": "Missing SEBI Registration Number (INH / INA / INZ)",
                "detail": "Unregistered groups offering stock tips, PMS, or block-trade access violate SEBI regulations.",
            }
        )
    elif not reg_check["format_valid"]:
        risk_score += 32
        flags.append(
            {
                "code": "INVALID_SEBI_REG_FORMAT",
                "severity": "critical",
                "title": f"Malformed / Fake SEBI Registration ID ({reg_check['reg_id']})",
                "detail": reg_check["note"],
            }
        )

    if url_check["is_suspicious"]:
        risk_score += 30
        flags.append(
            {
                "code": "CLONED_OR_SIDELOAD_APP_URL",
                "severity": "critical",
                "title": "Suspicious / Cloned Trading App Link",
                "detail": url_check["reason"],
            }
        )

    guaranteed_hits = sorted({kw for kw in GUARANTEED_RETURN_KEYWORDS if kw in lower_corpus})
    if guaranteed_hits:
        risk_score += min(35, 18 + len(guaranteed_hits) * 6)
        flags.append(
            {
                "code": "GUARANTEED_RETURN_LURE",
                "severity": "critical",
                "title": "Illegal 'Guaranteed / Assured Return' Promise",
                "detail": f"Matched prohibited promises: {', '.join(guaranteed_hits)}. SEBI prohibits intermediaries from promising assured returns.",
            }
        )

    block_hits = sorted({kw for kw in BLOCK_TRADE_AND_VIP_LURES if kw in lower_corpus})
    if block_hits:
        risk_score += min(35, 16 + len(block_hits) * 6)
        flags.append(
            {
                "code": "VIP_BLOCK_TRADE_LURE",
                "severity": "critical",
                "title": "Fake 'VIP Group / Institutional Block-Trade' Lure",
                "detail": f"Matched pig-butchering investment cues: {', '.join(block_hits)}.",
            }
        )

    payment_hits = sorted({kw for kw in CLONED_APP_AND_PAYMENT_CUES if kw in lower_corpus})
    if payment_hits:
        risk_score += min(35, 18 + len(payment_hits) * 7)
        flags.append(
            {
                "code": "OFF_PLATFORM_DEPOSIT_OR_LOCK",
                "severity": "critical",
                "title": "Off-Platform Deposit / Withdrawal-Tax Trap",
                "detail": f"Detected unsafe settlement cues: {', '.join(payment_hits)}.",
            }
        )

    if promised_monthly_return_pct >= 15.0:
        risk_score += 26
        flags.append(
            {
                "code": "UNREALISTIC_MONTHLY_ROI",
                "severity": "high",
                "title": f"Unrealistic Promised Monthly Return ({promised_monthly_return_pct:.1f}%)",
                "detail": "Consistent double-digit monthly returns are a hallmark of simulated-profit pig-butchering apps.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        verdict = "likely_sebi_impersonation_scam"
        recommendation = (
            "DO NOT DEPOSIT FUNDS OR INSTALL THIS APP. Preserve group screenshots, bank UTRs, and claimed certificate images. "
            "Report immediately on SEBI SCORES (scores.sebi.gov.in) and dial 1930 / cybercrime.gov.in."
        )
    elif clamped_score >= 35:
        risk_band = "high"
        verdict = "unverified_high_caution"
        recommendation = (
            "Strong impersonation indicators. Verify the registration ID, official website, and registered bank account "
            "directly on sebi.gov.in before transferring money."
        )
    else:
        risk_band = "low"
        verdict = "baseline_format_checked"
        recommendation = (
            "No overt guaranteed-return or block-trade scam markers found. Always cross-verify the intermediary directly on sebi.gov.in."
        )

    return {
        "group_name": clean_group or "Unspecified Group",
        "claimed_entity": clean_entity or "Unspecified Entity",
        "registration_check": reg_check,
        "url_check": url_check,
        "promised_monthly_return_pct": round(max(0.0, float(promised_monthly_return_pct)), 2),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "reporting_links": SEBI_REPORTING_LINKS,
    }