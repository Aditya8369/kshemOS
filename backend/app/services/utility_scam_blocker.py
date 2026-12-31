import re

DISCOM_HELPLINE_DIRECTORY = [
    {
        "code": "MSEDCL",
        "name": "MSEDCL (Mahavitaran)",
        "state": "Maharashtra",
        "helpline": "1912 / 19120 / 1800-212-3435",
        "portal": "https://www.mahadiscom.in",
    },
    {
        "code": "BESCOM",
        "name": "BESCOM",
        "state": "Karnataka",
        "helpline": "1912",
        "portal": "https://bescom.karnataka.gov.in",
    },
    {
        "code": "TATA_POWER",
        "name": "Tata Power (Mumbai / Delhi)",
        "state": "Maharashtra / Delhi",
        "helpline": "19123 / 1800-209-5161",
        "portal": "https://www.tatapower.com",
    },
    {
        "code": "ADANI_ELEC",
        "name": "Adani Electricity Mumbai",
        "state": "Maharashtra",
        "helpline": "19122 / 1800-532-9998",
        "portal": "https://www.adanielectricity.com",
    },
    {
        "code": "BSES",
        "name": "BSES Rajdhani / Yamuna",
        "state": "Delhi",
        "helpline": "19123 / 19122",
        "portal": "https://www.bsesdelhi.com",
    },
    {
        "code": "TANGEDCO",
        "name": "TANGEDCO (TNEB)",
        "state": "Tamil Nadu",
        "helpline": "1912 / 94987-94987",
        "portal": "https://www.tangedco.org",
    },
    {
        "code": "UPPCL",
        "name": "UPPCL",
        "state": "Uttar Pradesh",
        "helpline": "1912",
        "portal": "https://www.uppcl.org",
    },
    {
        "code": "CESC",
        "name": "CESC Limited",
        "state": "West Bengal",
        "helpline": "1912 / 033-3501-1912",
        "portal": "https://www.cesc.co.in",
    },
    {
        "code": "TSSPDCL",
        "name": "TGSPDCL / TSSPDCL",
        "state": "Telangana",
        "helpline": "1912",
        "portal": "https://www.tssouthernpower.com",
    },
    {
        "code": "NATIONAL",
        "name": "National Power Helpline / Cyber Fraud",
        "state": "All India",
        "helpline": "1912 (Power) / 1930 (Cyber Fraud)",
        "portal": "https://cybercrime.gov.in",
    },
]

DISCONNECTION_URGENCY_KEYWORDS = [
    "disconnected tonight",
    "disconnect tonight",
    "will be disconnected",
    "power will be disconnected",
    "electricity will be disconnected",
    "9.30 pm",
    "9:30 pm",
    "10:30 pm",
    "10.30 pm",
    "previous month bill",
    "not updated",
    "bill not updated",
    "update your bill",
    "dear consumer",
    "dear customer",
    "electricity officer",
    "immediately contact",
    "call our electricity officer",
]

REMOTE_ACCESS_APP_KEYWORDS = [
    "anydesk",
    "quicksupport",
    "teamviewer",
    "rustdesk",
    "airdroid",
    "screen share",
    "install support app",
    "electricity bill update apk",
    ".apk",
]

PAYMENT_LURE_KEYWORDS = [
    "pay ₹10",
    "pay rs 10",
    "pay 10 rs",
    "rs.10",
    "rs 10",
    "inr 10",
    "₹10",
    "₹5",
    "send screenshot",
    "personal upi",
    "update fee",
    "verification payment",
]

INDIAN_MOBILE_PATTERN = re.compile(r"(?:\+?91[\s\-]?)?0?([6-9]\d{4}[\s\-]?\d{5})\b")
OFFICIAL_SHORTCODE_PATTERN = re.compile(r"\b(?:1912\d?|1800[\s\-]?\d{3}[\s\-]?\d{4})\b")


def _extract_mobile_numbers(text: str) -> list[str]:
    found = set()
    for match in INDIAN_MOBILE_PATTERN.findall(text or ""):
        digits = re.sub(r"\D", "", match)
        if len(digits) == 10:
            found.add(f"+91-{digits}")
    return sorted(found)


def _detect_mentioned_discom(text: str) -> str | None:
    lower = (text or "").lower()
    mapping = {
        "msedcl": "MSEDCL (Mahavitaran)",
        "mahavitaran": "MSEDCL (Mahavitaran)",
        "mahadiscom": "MSEDCL (Mahavitaran)",
        "bescom": "BESCOM",
        "tata power": "Tata Power",
        "adani": "Adani Electricity Mumbai",
        "bses": "BSES Rajdhani / Yamuna",
        "tangedco": "TANGEDCO (TNEB)",
        "uppcl": "UPPCL",
        "cesc": "CESC Limited",
    }
    for key, label in mapping.items():
        if key in lower:
            return label
    return None


def check_utility_scam_sms(
    sms_text: str = "",
    sender_number_or_header: str = "",
    callback_number: str = "",
) -> dict:
    clean_text = (sms_text or "").strip()
    clean_sender = (sender_number_or_header or "").strip()
    clean_callback = (callback_number or "").strip()

    if not clean_text and not clean_sender and not clean_callback:
        raise ValueError("Provide a utility bill SMS message, sender number, or callback number to check.")

    combined = f"{clean_text} {clean_callback} {clean_sender}".strip()
    lower = combined.lower()

    extracted_mobiles = _extract_mobile_numbers(combined)
    official_shortcodes = sorted(set(OFFICIAL_SHORTCODE_PATTERN.findall(combined)))
    mentioned_discom = _detect_mentioned_discom(combined)

    risk_score = 0
    flags = []

    urgency_hits = sorted({kw for kw in DISCONNECTION_URGENCY_KEYWORDS if kw in lower})
    if urgency_hits:
        risk_score += min(45, 22 + len(urgency_hits) * 6)
        flags.append(
            {
                "code": "DISCONNECTION_URGENCY_TEMPLATE",
                "severity": "critical",
                "title": "Classic Same-Night Disconnection Threat Template",
                "detail": f"Matched urgency phrases: {', '.join(urgency_hits)}.",
            }
        )

    if extracted_mobiles:
        risk_score += 32
        flags.append(
            {
                "code": "PERSONAL_MOBILE_UTILITY_OFFICER",
                "severity": "critical",
                "title": f"Personal 10-Digit Mobile Posing as Utility Officer ({', '.join(extracted_mobiles)})",
                "detail": "Official DISCOMs (MSEDCL, BESCOM, Tata Power) use 1912 / 1800 toll-free numbers—never personal 10-digit mobile numbers.",
            }
        )

    if clean_sender and re.match(r"^(?:\+91|0)?[6-9]\d{9}$", re.sub(r"[\s\-]", "", clean_sender)):
        risk_score += 18
        flags.append(
            {
                "code": "PERSONAL_SMS_SENDER",
                "severity": "high",
                "title": f"Sent from Personal Mobile Number ({clean_sender})",
                "detail": "Genuine electricity board alerts arrive via registered TRAI DLT alphanumeric headers (e.g., VM-MSEDCL, JK-BESCOM).",
            }
        )

    rat_hits = sorted({kw for kw in REMOTE_ACCESS_APP_KEYWORDS if kw in lower})
    if rat_hits:
        risk_score += 40
        flags.append(
            {
                "code": "REMOTE_ACCESS_OR_APK_COERCION",
                "severity": "critical",
                "title": "Remote-Access App / APK Sideload Lure",
                "detail": f"Detected dangerous app cues ({', '.join(rat_hits)}). Never install AnyDesk/QuickSupport or APKs for bill updates.",
            }
        )

    pay_hits = sorted({kw for kw in PAYMENT_LURE_KEYWORDS if kw in lower})
    if pay_hits:
        risk_score += 24
        flags.append(
            {
                "code": "TOKEN_FEE_PAYMENT_TRAP",
                "severity": "high",
                "title": "Fake ₹5 / ₹10 'Bill Update' Payment Trap",
                "detail": f"Matched payment lure ({', '.join(pay_hits)}). Scammers use tiny ₹10 payments to capture card/UPI details or trigger screen-share theft.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "confirmed_utility_scam_sms"
        recommendation = (
            "DO NOT CALL THE NUMBER OR PAY ANYTHING. Your electricity will NOT be disconnected based on a personal SMS. "
            "Verify your consumer number directly on your official DISCOM app/portal or dial 1912. Report the sender on Sanchar Saathi (Chakshu) / 1930."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "suspicious_utility_notice"
        recommendation = (
            "Treat as unverified. Never call personal numbers listed inside SMS messages; dial 1912 directly."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_utility_scam_markers"
        recommendation = (
            "No disconnection urgency template or personal mobile officer cues detected. Still pay bills only via official DISCOM portals."
        )

    return {
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "mentioned_discom": mentioned_discom,
        "extracted_mobile_numbers": extracted_mobiles,
        "official_shortcodes_found": official_shortcodes,
        "recommendation": recommendation,
        "flags": flags,
        "discom_directory": DISCOM_HELPLINE_DIRECTORY,
    }