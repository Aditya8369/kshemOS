import re
from urllib.parse import parse_qs, unquote, urlparse

URL_EXTRACT_REGEX = re.compile(r"(https?://[^\s<>'\"()]+)", re.IGNORECASE)

URL_SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "rb.gy",
    "cutt.ly",
    "is.gd",
    "shorturl.at",
    "ow.ly",
    "tiny.cc",
    "v.gd",
    "rebrand.ly",
}

OFFICIAL_BRAND_DOMAINS = {
    "sbi": ("sbi.co.in", "onlinesbi.sbi"),
    "hdfc": ("hdfcbank.com",),
    "icici": ("icicibank.com",),
    "axis": ("axisbank.com",),
    "kotak": ("kotak.com",),
    "pnb": ("pnbindia.in",),
    "bob": ("bankofbaroda.in",),
    "canara": ("canarabank.com",),
    "rbi": ("rbi.org.in",),
    "uidai": ("uidai.gov.in", "myaadhaar.uidai.gov.in"),
    "epfo": ("epfindia.gov.in",),
    "irctc": ("irctc.co.in",),
    "incometax": ("incometax.gov.in",),
    "parivahan": ("parivahan.gov.in", "echallan.parivahan.gov.in"),
    "indiapost": ("indiapost.gov.in",),
    "cybercrime": ("cybercrime.gov.in",),
    "pmkisan": ("pmkisan.gov.in",),
}

HOMOGLYPH_SUBS = str.maketrans(
    {
        "0": "o",
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "8": "b",
        "@": "a",
        "$": "s",
    }
)

SUSPICIOUS_TLDS = {
    ".xyz",
    ".top",
    ".club",
    ".online",
    ".site",
    ".live",
    ".buzz",
    ".click",
    ".link",
    ".tk",
    ".ml",
    ".ga",
    ".cf",
    ".gq",
    ".shop",
    ".icu",
}

LURE_KEYWORDS = {
    "kyc",
    "pan",
    "account blocked",
    "account suspended",
    "challan",
    "rto",
    "pm kisan",
    "electricity bill",
    "power disconnect",
    "customs",
    "parcel",
    "reward points",
    "redeem",
    "apk",
    "update app",
    "urgent",
    "24 hours",
    "verify immediately",
}

DANGEROUS_EXTENSIONS = (".apk", ".exe", ".scr", ".bat", ".vbs", ".zip")


def _normalize_confusables(hostname: str) -> str:
    lower = hostname.lower()
    if lower.startswith("xn--") or ".xn--" in lower:
        try:
            lower = lower.encode("ascii").decode("idna")
        except Exception:
            pass
    return lower.translate(HOMOGLYPH_SUBS).replace("-", "")


def _inspect_single_url(raw_url: str) -> dict:
    cleaned = unquote(raw_url.strip().rstrip(".,;:!?"))
    parsed = urlparse(cleaned if "://" in cleaned else f"http://{cleaned}")
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    has_userinfo = "@" in netloc
    host_port = netloc.split("@")[-1]
    hostname = host_port.split(":")[0]
    path = parsed.path or "/"
    query_params = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}

    flags = []
    score = 0

    if has_userinfo:
        score += 35
        flags.append(
            {
                "code": "USERINFO_OBFUSCATION",
                "severity": "critical",
                "title": "URL Authority Masking (@ Trick)",
                "detail": "Embeds a trusted-looking prefix before '@' while redirecting to a different host.",
            }
        )

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", hostname):
        score += 35
        flags.append(
            {
                "code": "RAW_IP_HOST",
                "severity": "critical",
                "title": "Direct IPv4 Address Host",
                "detail": f"Uses raw IP ({hostname}) instead of an institutional domain.",
            }
        )

    if hostname.startswith("xn--") or ".xn--" in hostname:
        score += 35
        flags.append(
            {
                "code": "PUNYCODE_IDN_HOMOGLYPH",
                "severity": "critical",
                "title": "Internationalized Punycode Domain",
                "detail": "Uses xn-- encoding often abused for visual homoglyph spoofing.",
            }
        )

    if hostname in URL_SHORTENERS:
        score += 25
        flags.append(
            {
                "code": "SHORTENED_REDIRECT_LINK",
                "severity": "medium",
                "title": "Opaque URL Shortener",
                "detail": f"Hides final destination behind shortener ({hostname}).",
            }
        )

    lower_path = path.lower()
    if any(lower_path.endswith(ext) for ext in DANGEROUS_EXTENSIONS):
        score += 45
        flags.append(
            {
                "code": "APK_SIDELOAD_LURE",
                "severity": "critical",
                "title": "Malicious App / APK Sideloading Payload",
                "detail": f"Direct executable/package download detected in path ({path}). Banks and RTOs never distribute apps via SMS APK links.",
            }
        )

    if any(hostname.endswith(tld) for tld in SUSPICIOUS_TLDS):
        score += 20
        flags.append(
            {
                "code": "HIGH_RISK_TLD",
                "severity": "medium",
                "title": "High-Abuse Top-Level Domain",
                "detail": f"Domain ({hostname}) uses a TLD frequently associated with disposable phishing kits.",
            }
        )

    skeleton = _normalize_confusables(hostname)
    matched_brand = None
    is_official = False

    for brand, official_list in OFFICIAL_BRAND_DOMAINS.items():
        if any(hostname == dom or hostname.endswith(f".{dom}") for dom in official_list):
            matched_brand = brand
            is_official = True
            break
        if brand in skeleton:
            matched_brand = brand
            is_official = False
            score += 40
            flags.append(
                {
                    "code": "BRAND_HOMOGLYPH_IMPERSONATION",
                    "severity": "critical",
                    "title": f"Lookalike / Homoglyph Domain Impersonating {brand.upper()}",
                    "detail": f"Host '{hostname}' mimics '{brand}' (official: {', '.join(official_list)}).",
                }
            )
            break

    if scheme == "http" and not is_official:
        score += 15
        flags.append(
            {
                "code": "UNENCRYPTED_HTTP",
                "severity": "medium",
                "title": "Unencrypted HTTP Transport",
                "detail": "Link lacks HTTPS encryption.",
            }
        )

    if is_official and not flags:
        score = 0

    return {
        "raw_url": raw_url,
        "scheme": scheme,
        "hostname": hostname,
        "path": path,
        "query_params": query_params,
        "matched_brand": matched_brand,
        "is_verified_official_domain": is_official,
        "url_risk_score": min(100, score),
        "flags": flags,
    }


def analyze_smishing_payload(message_text: str = "", url: str | None = None) -> dict:
    combined_text = (message_text or "").strip()
    explicit_url = (url or "").strip()

    extracted_urls = URL_EXTRACT_REGEX.findall(combined_text)
    if explicit_url and explicit_url not in extracted_urls:
        extracted_urls.insert(0, explicit_url)

    if not combined_text and not extracted_urls:
        raise ValueError("Provide an SMS/WhatsApp message body or a URL to inspect.")

    inspected_urls = [_inspect_single_url(u) for u in extracted_urls[:8]]

    lower_msg = f"{combined_text} {explicit_url}".lower()
    matched_lures = sorted({kw for kw in LURE_KEYWORDS if kw in lower_msg})

    max_url_score = max((u["url_risk_score"] for u in inspected_urls), default=0)
    lure_bonus = min(35, len(matched_lures) * 10)
    if inspected_urls and all(u["is_verified_official_domain"] for u in inspected_urls) and max_url_score == 0:
        total_score = min(20, lure_bonus // 2)
    else:
        total_score = min(100, max_url_score + lure_bonus)

    all_flags = []
    for item in inspected_urls:
        all_flags.extend(item["flags"])

    if matched_lures:
        all_flags.append(
            {
                "code": "URGENCY_SOCIAL_ENGINEERING",
                "severity": "high" if len(matched_lures) >= 2 else "medium",
                "title": "Social-Engineering Urgency / Lure Keywords",
                "detail": f"Detected smishing triggers: {', '.join(matched_lures)}.",
            }
        )

    if total_score >= 70:
        risk_band = "critical"
        recommendation = "DO NOT TAP LINK OR INSTALL APK. Delete the message and report the sender on Sanchar Saathi (Chakshu) / 1930."
    elif total_score >= 40:
        risk_band = "high"
        recommendation = "Likely smishing attempt. Open your official bank or government app directly instead of using this link."
    elif total_score >= 20:
        risk_band = "medium"
        recommendation = "Unverified link or urgency cue detected. Confirm via official customer care before proceeding."
    else:
        risk_band = "low"
        recommendation = "No lookalike domains, APK payloads, or smishing lures detected."

    return {
        "risk_score": total_score,
        "risk_band": risk_band,
        "recommendation": recommendation,
        "url_count": len(inspected_urls),
        "inspected_urls": inspected_urls,
        "matched_lure_keywords": matched_lures,
        "flags": all_flags,
    }