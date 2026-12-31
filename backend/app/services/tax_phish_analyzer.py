import re
from urllib.parse import urlparse

OFFICIAL_TAX_DOMAINS = {
    "incometax.gov.in",
    "incometaxindia.gov.in",
    "eportal.incometax.gov.in",
    "tin-nsdl.com",
    "onlineservices.nsdl.com",
    "utiitsl.com",
    "gst.gov.in",
    "services.gst.gov.in",
    "einvoice1.gst.gov.in",
    "ewaybillgst.gov.in",
    "cbic.gov.in",
    "tdscpc.gov.in",
}

LOOKALIKE_TAX_KEYWORDS = (
    "incometax",
    "income-tax",
    "itrefund",
    "taxrefund",
    "cbdt",
    "efiling",
    "gst-refund",
    "gstportal",
    "gstn",
    "tax-india",
)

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
)

FREEMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "rediffmail.com",
    "proton.me",
}

REFUND_URGENCY_KEYWORDS = [
    "refund approved",
    "tax refund",
    "gst refund",
    "pending refund",
    "unclaimed refund",
    "claim your refund",
    "verify bank account",
    "link expires in 24 hours",
    "will be forfeited",
    "final reminder",
    "assessment year",
    "account blocked",
    "penalty notice",
    "demand notice",
    "urgent tax action",
]

CREDENTIAL_HARVEST_KEYWORDS = [
    "netbanking password",
    "internet banking login",
    "login id and password",
    "enter atm pin",
    "cvv",
    "card number",
    "enter otp",
    "submit pan and password",
    "verify aadhaar otp",
    "upload pan card",
    "bank login credentials",
    "re-verify kyc",
]

URL_EXTRACT_PATTERN = re.compile(
    r"(?:https?://)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?:/[^\s]*)?)",
    re.I,
)
EMAIL_DOMAIN_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})")

OFFICIAL_TAX_GUIDE = {
    "income_tax_portal": "https://www.incometax.gov.in",
    "gst_portal": "https://www.gst.gov.in",
    "phishing_report_email": "webmanager@incometax.gov.in",
    "cybercrime_portal": "https://cybercrime.gov.in",
    "helpline": "1930",
    "safety_rules": [
        "CBDT (Income Tax) and GSTN generally issue refunds only to pre-validated bank accounts via the official portal—never through SMS/email links.",
        "Official Income Tax and GST portals end in `.gov.in` (`incometax.gov.in` / `gst.gov.in`).",
        "Tax authorities do not ask for NetBanking passwords, ATM PINs, CVVs, or OTPs via email or SMS.",
        "Forward suspicious tax phishing emails to `webmanager@incometax.gov.in` and report financial attempts on 1930 / cybercrime.gov.in.",
    ],
}


def _extract_host(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
    return parsed.scheme.lower(), (parsed.hostname or "").lower().rstrip(".")


def _is_official_domain(host: str) -> bool:
    if not host:
        return False
    return host in OFFICIAL_TAX_DOMAINS or any(
        host.endswith(f".{dom}") for dom in OFFICIAL_TAX_DOMAINS
    )


def analyze_tax_phish(
    message_text: str = "",
    sender_email_or_header: str = "",
    claimed_url: str = "",
    notice_type: str = "income_tax_refund",
    asks_netbanking_login: bool = False,
    asks_pan_or_aadhaar_form: bool = False,
) -> dict:
    clean_text = (message_text or "").strip()
    clean_sender = (sender_email_or_header or "").strip()
    clean_url = (claimed_url or "").strip()

    if not clean_text and not clean_sender and not clean_url:
        raise ValueError(
            "Provide a tax/GST email or SMS message, sender address, or refund URL to analyze."
        )

    lower_text = clean_text.lower()
    risk_score = 0
    flags = []

    sender_domain = None
    email_match = EMAIL_DOMAIN_PATTERN.search(clean_sender)
    if email_match:
        sender_domain = email_match.group(1).lower()
        if sender_domain in FREEMAIL_DOMAINS:
            risk_score += 34
            flags.append(
                {
                    "code": "FREEMAIL_TAX_SENDER",
                    "severity": "critical",
                    "title": f"Personal Freemail Posing as Tax Authority ({sender_domain})",
                    "detail": "CBDT/GSTN communications originate from official `.gov.in` domains rather than personal freemail providers.",
                }
            )
        elif not _is_official_domain(sender_domain):
            risk_score += 28
            flags.append(
                {
                    "code": "UNOFFICIAL_SENDER_DOMAIN",
                    "severity": "high",
                    "title": f"Unofficial Sender Domain ({sender_domain})",
                    "detail": f"Sender domain '{sender_domain}' does not match verified CBDT/GSTN domains.",
                }
            )
    elif clean_sender and re.match(r"^(?:\+91[\s\-]?|0)?[6-9]\d{9}$", re.sub(r"[\s\-]", "", clean_sender)):
        risk_score += 26
        flags.append(
            {
                "code": "PERSONAL_MOBILE_TAX_SENDER",
                "severity": "high",
                "title": f"Personal Mobile Number Sender ({clean_sender})",
                "detail": "Official tax/GST alerts typically arrive via registered DLT headers rather than personal 10-digit numbers.",
            }
        )

    candidates = []
    if clean_url:
        candidates.append(clean_url)
    for match in URL_EXTRACT_PATTERN.findall(clean_text):
        if match not in candidates:
            candidates.append(match)

    url_reports = []
    has_official_url = False
    for raw in candidates[:6]:
        scheme, host = _extract_host(raw)
        if not host:
            continue
        is_official = _is_official_domain(host)
        if is_official:
            has_official_url = True
        is_lookalike = any(kw in host for kw in LOOKALIKE_TAX_KEYWORDS) and not is_official
        disposable = any(host.endswith(tld) for tld in DISPOSABLE_TLDS)
        is_http = scheme == "http"

        url_reports.append(
            {
                "raw_url": raw,
                "hostname": host,
                "is_official_tax_domain": is_official,
                "is_lookalike_domain": is_lookalike,
                "has_disposable_tld": disposable,
                "is_insecure_http": is_http,
            }
        )

        if is_lookalike:
            risk_score += 40
            flags.append(
                {
                    "code": "LOOKALIKE_TAX_DOMAIN",
                    "severity": "critical",
                    "title": f"Lookalike Income Tax / GST Domain ({host})",
                    "detail": f"'{host}' spoofs official CBDT/GSTN branding but is not an authorized `.gov.in` domain.",
                }
            )
        elif disposable:
            risk_score += 26
            flags.append(
                {
                    "code": "DISPOSABLE_TAX_TLD",
                    "severity": "high",
                    "title": f"High-Risk Disposable TLD ({host})",
                    "detail": "Low-cost TLD commonly associated with short-lived credential-harvesting sites.",
                }
            )
        if is_http:
            risk_score += 12
            flags.append(
                {
                    "code": "INSECURE_HTTP_TAX_LINK",
                    "severity": "medium",
                    "title": f"Unencrypted HTTP Link ({host})",
                    "detail": "Official tax and GST portals enforce HTTPS.",
                }
            )

    urgency_hits = sorted({kw for kw in REFUND_URGENCY_KEYWORDS if kw in lower_text})
    if urgency_hits:
        risk_score += min(30, 14 + len(urgency_hits) * 5)
        flags.append(
            {
                "code": "REFUND_URGENCY_LURE",
                "severity": "high",
                "title": "Urgent Tax / GST Refund Claim Language",
                "detail": f"Detected urgency phrases: {', '.join(urgency_hits)}.",
            }
        )

    harvest_hits = sorted({kw for kw in CREDENTIAL_HARVEST_KEYWORDS if kw in lower_text})
    if harvest_hits or asks_netbanking_login:
        risk_score += 40
        flags.append(
            {
                "code": "NETBANKING_CREDENTIAL_HARVEST",
                "severity": "critical",
                "title": "NetBanking / Banking Credential Harvesting Detected",
                "detail": (
                    f"Matched harvesting cues: {', '.join(harvest_hits)}."
                    if harvest_hits
                    else "Form requests direct NetBanking login credentials to 'receive a refund'."
                ),
            }
        )

    if asks_pan_or_aadhaar_form:
        risk_score += 24
        flags.append(
            {
                "code": "PAN_AADHAAR_HARVEST_FORM",
                "severity": "high",
                "title": "External PAN / Aadhaar Data-Harvesting Form",
                "detail": "Verify refund status directly after logging into incometax.gov.in or gst.gov.in—avoid external web forms.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "likely_tax_phishing_scam"
        recommendation = (
            "Do not click the link or enter NetBanking, PAN, or OTP details. Check refund status directly on "
            "incometax.gov.in or gst.gov.in, forward phishing emails to webmanager@incometax.gov.in, and report losses on 1930."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "suspicious_tax_notice"
        recommendation = (
            "Treat this notice as unverified. Log in manually to the official e-Filing or GST portal to confirm any notice or refund."
        )
    elif has_official_url:
        risk_band = "low"
        verdict = "official_domain_matched"
        recommendation = (
            "Referenced domain matches an official CBDT/GSTN portal. Still navigate manually rather than clicking embedded links."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_tax_phishing_markers"
        recommendation = (
            "No obvious spoofed tax domains or credential-harvesting cues found. Always verify notices inside the official e-Filing portal."
        )

    return {
        "notice_type": notice_type,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "sender_domain": sender_domain,
        "url_reports": url_reports,
        "recommendation": recommendation,
        "flags": flags,
        "official_guide": OFFICIAL_TAX_GUIDE,
    }