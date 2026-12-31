import re
from urllib.parse import urlparse

OFFICIAL_ECHALLAN_DOMAINS = {
    "echallan.parivahan.gov.in",
    "parivahan.gov.in",
    "mparivahan.parivahan.gov.in",
    "vahan.parivahan.gov.in",
    "mahatrafficechallan.gov.in",
}

# Standard Indian e-Challan format examples:
# MH12345678901234 (2-letter state code + 10-16 alphanumeric/digits)
# or DL2026123012345
CHALLAN_NUMBER_PATTERN = re.compile(r"^[A-Z]{2}[0-9A-Z]{10,18}$", re.I)

URL_EXTRACT_PATTERN = re.compile(
    r"(?:https?://)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?:/[^\s]*)?)",
    re.I,
)
APK_PATTERN = re.compile(r"\b[\w.\-]+\.apk\b", re.I)

SUSPICIOUS_URL_TLDS = (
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
)

LOOKALIKE_KEYWORDS = (
    "parivahan",
    "echallan",
    "e-challan",
    "mparivahan",
    "vahan",
    "traffic-challan",
    "rto",
    "challan",
)

URGENCY_SMS_KEYWORDS = [
    "licence suspended",
    "license suspended",
    "rc blocked",
    "vehicle seized",
    "court summons",
    "pay immediately",
    "pay today",
    "within 24 hours",
    "warrant issued",
    "install app",
    "download apk",
    "update apk",
    "pending fine",
    "rto officer",
]

OFFICIAL_ECHALLAN_GUIDE = {
    "official_portal": "https://echallan.parivahan.gov.in",
    "maha_portal": "https://mahatrafficechallan.gov.in",
    "sanchar_saathi": "https://sancharsaathi.gov.in",
    "cybercrime_portal": "https://cybercrime.gov.in",
    "helpline": "1930",
    "safety_rules": [
        "Only pay traffic fines on official .gov.in portals such as echallan.parivahan.gov.in or your state traffic police site.",
        "Official RTO and traffic police departments never send .apk files over SMS or WhatsApp.",
        "If you tapped a link and installed an unknown .apk, turn ON Airplane Mode immediately, uninstall the app, and call your bank + 1930 from another phone.",
        "Report scam SMS numbers, sender headers, and phishing URLs on Sanchar Saathi (Chakshu) without clicking the links.",
    ],
}


def _inspect_urls(raw_url: str, message_text: str) -> tuple[list[dict], bool]:
    candidates = []
    if (raw_url or "").strip():
        candidates.append(raw_url.strip())
    for match in URL_EXTRACT_PATTERN.findall(message_text or ""):
        if match not in candidates:
            candidates.append(match)

    results = []
    has_official = False

    for raw in candidates[:6]:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").lower().rstrip(".")
        if not host:
            continue

        is_official = host in OFFICIAL_ECHALLAN_DOMAINS or any(
            host.endswith(f".{dom}") for dom in OFFICIAL_ECHALLAN_DOMAINS
        )
        if is_official:
            has_official = True

        looks_like_parivahan = any(kw in host for kw in LOOKALIKE_KEYWORDS) and not is_official
        disposable_tld = any(host.endswith(tld) for tld in SUSPICIOUS_URL_TLDS)
        is_apk_link = raw.lower().endswith(".apk") or ".apk?" in raw.lower()
        is_insecure_http = parsed.scheme.lower() == "http"

        results.append(
            {
                "raw_url": raw,
                "hostname": host,
                "is_official_gov_domain": is_official,
                "is_lookalike_domain": looks_like_parivahan,
                "has_disposable_tld": disposable_tld,
                "is_apk_link": is_apk_link,
                "is_insecure_http": is_insecure_http,
            }
        )

    return results, has_official


def _validate_challan_number(challan_number: str) -> dict:
    cleaned = re.sub(r"[\s\-]", "", (challan_number or "").strip().upper())
    if not cleaned:
        return {
            "provided": False,
            "challan_number": None,
            "format_valid": False,
            "state_prefix": None,
            "note": "No challan number provided.",
        }

    is_valid = bool(CHALLAN_NUMBER_PATTERN.match(cleaned))
    state_prefix = cleaned[:2] if len(cleaned) >= 2 and cleaned[:2].isalpha() else None
    return {
        "provided": True,
        "challan_number": cleaned,
        "format_valid": is_valid,
        "state_prefix": state_prefix,
        "note": (
            f"Matches standard alphanumeric challan syntax (state prefix: {state_prefix}). Always verify directly on echallan.parivahan.gov.in."
            if is_valid
            else "Challan number does not match standard 12–20 character state-prefixed format (e.g., MH12345678901234)."
        ),
    }


def verify_echallan_notice(
    sms_text: str = "",
    payment_url: str = "",
    challan_number: str = "",
    attachment_name: str = "",
    sender_number_or_header: str = "",
) -> dict:
    clean_text = (sms_text or "").strip()
    clean_url = (payment_url or "").strip()
    clean_attachment = (attachment_name or "").strip()
    clean_sender = (sender_number_or_header or "").strip()

    if not clean_text and not clean_url and not challan_number.strip() and not clean_attachment:
        raise ValueError(
            "Provide an e-Challan SMS/WhatsApp message, payment URL, challan number, or attachment name to verify."
        )

    url_reports, has_official_url = _inspect_urls(clean_url, clean_text)
    challan_check = _validate_challan_number(challan_number)

    apk_hits = set(APK_PATTERN.findall(f"{clean_text} {clean_attachment} {clean_url}"))
    if clean_attachment.lower().endswith(".apk"):
        apk_hits.add(clean_attachment)

    lower_text = clean_text.lower()
    risk_score = 0
    flags = []

    if apk_hits:
        risk_score += 55
        flags.append(
            {
                "code": "MALICIOUS_APK_ATTACHMENT",
                "severity": "critical",
                "title": f"Malicious .APK Attachment / Sideload Detected ({', '.join(sorted(apk_hits))})",
                "detail": "Traffic police and Parivahan never send .apk files over SMS or WhatsApp. Installing this can grant silent SMS/OTP theft access.",
            }
        )

    for u in url_reports:
        if u["is_lookalike_domain"]:
            risk_score += 40
            flags.append(
                {
                    "code": "LOOKALIKE_PARIVAHAN_DOMAIN",
                    "severity": "critical",
                    "title": f"Lookalike Parivahan / RTO Domain ({u['hostname']})",
                    "detail": f"Domain '{u['hostname']}' imitates an official portal but is NOT an authorized .gov.in domain.",
                }
            )
        elif u["has_disposable_tld"]:
            risk_score += 28
            flags.append(
                {
                    "code": "DISPOSABLE_PHISHING_TLD",
                    "severity": "high",
                    "title": f"High-Risk Disposable TLD ({u['hostname']})",
                    "detail": "Short-lived domains on low-cost TLDs are frequently used for smishing payment portals.",
                }
            )
        if u["is_insecure_http"]:
            risk_score += 12
            flags.append(
                {
                    "code": "INSECURE_HTTP_LINK",
                    "severity": "medium",
                    "title": f"Unencrypted HTTP Link ({u['hostname']})",
                    "detail": "Official government payment portals enforce HTTPS.",
                }
            )

    if challan_check["provided"] and not challan_check["format_valid"]:
        risk_score += 18
        flags.append(
            {
                "code": "INVALID_CHALLAN_SYNTAX",
                "severity": "medium",
                "title": f"Invalid Challan Number Syntax ({challan_check['challan_number']})",
                "detail": challan_check["note"],
            }
        )

    if clean_sender and re.match(r"^(?:\+91[\s\-]?|0)?[6-9]\d{9}$", re.sub(r"[\s\-]", "", clean_sender)):
        risk_score += 20
        flags.append(
            {
                "code": "PERSONAL_MOBILE_SENDER",
                "severity": "high",
                "title": f"Personal Mobile Number Sender ({clean_sender})",
                "detail": "Official e-Challan alerts are sent via registered TRAI DLT headers (e.g., VM-VAHAN-G / JK-ECHALN), not personal 10-digit numbers.",
            }
        )

    urgency_hits = sorted({kw for kw in URGENCY_SMS_KEYWORDS if kw in lower_text})
    if urgency_hits:
        risk_score += min(28, 12 + len(urgency_hits) * 5)
        flags.append(
            {
                "code": "URGENCY_THREAT_LANGUAGE",
                "severity": "high",
                "title": "Coercive / Urgent Threat Language in Notice",
                "detail": f"Matched pressure terms: {', '.join(urgency_hits)}.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "fake_echallan_phishing"
        recommendation = (
            "DO NOT CLICK THE LINK OR INSTALL ANY .APK FILE. Delete the notice and verify your vehicle number "
            "directly on echallan.parivahan.gov.in. Report the sender on Sanchar Saathi (Chakshu) / 1930."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "suspicious_echallan_notice"
        recommendation = (
            "High caution advised. Do not pay through the message link; open echallan.parivahan.gov.in manually instead."
        )
    elif has_official_url and not apk_hits:
        risk_band = "low"
        verdict = "official_domain_matched"
        recommendation = (
            "Link matches an official .gov.in domain and no .apk markers were found. Still type echallan.parivahan.gov.in manually when paying."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_phishing_markers"
        recommendation = (
            "No .apk attachments or lookalike domains detected. Always verify pending challans on echallan.parivahan.gov.in."
        )

    return {
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "sender": clean_sender or None,
        "detected_apks": sorted(apk_hits),
        "url_reports": url_reports,
        "challan_check": challan_check,
        "flags": flags,
        "official_guide": OFFICIAL_ECHALLAN_GUIDE,
    }