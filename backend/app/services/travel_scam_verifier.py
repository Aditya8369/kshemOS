import re
from urllib.parse import urlparse

OFFICIAL_TRAVEL_DOMAINS = {
    "irctc.co.in",
    "irctctourism.com",
    "heliyatra.irctc.co.in",
    "registrationandtouristcare.uk.gov.in",
    "gmvnonline.com",
    "ttdevasthanams.ap.gov.in",
    "tirumala.org",
    "maavaishnodevi.org",
    "shriamarnathjishrine.com",
    "uttarakhandtourism.gov.in",
    "badrikedar.org",
    "maharashtratourism.gov.in",
    "incredibleindia.org",
}

LOOKALIKE_TRAVEL_KEYWORDS = (
    "chardham",
    "char-dham",
    "kedarnath",
    "badrinath",
    "heliyatra",
    "heli-yatra",
    "helicopter",
    "tirupati",
    "ttd",
    "darshan",
    "irctc",
    "vaishnodevi",
    "amarnath",
    "gmvn",
    "yatra-booking",
    "dharamshala",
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
    ".store",
)

VPA_PATTERN = re.compile(r"\b([a-zA-Z0-9._\-]{2,256}@[a-zA-Z][a-zA-Z0-9.\-]{1,64})\b")
FREEMAIL_HANDLES = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
    "mail.com",
}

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
}

URGENCY_AND_ADVANCE_KEYWORDS = [
    "last 2 seats",
    "only 1 slot left",
    "slots closing",
    "pay advance",
    "100% advance",
    "50% advance",
    "send screenshot on whatsapp",
    "whatsapp booking",
    "vip darshan guaranteed",
    "direct helicopter pass",
    "no refund if cancelled",
    "instant confirmation on upi",
    "limited quota",
    "special darshan pass",
]

OFFICIAL_PILGRIMAGE_DIRECTORY = [
    {
        "service": "IRCTC Rail & Tourism",
        "portal": "https://www.irctc.co.in",
        "notes": "Official rail tickets and IRCTC tourism packages.",
    },
    {
        "service": "Chardham Helicopter (IRCTC HeliYatra)",
        "portal": "https://heliyatra.irctc.co.in",
        "notes": "Official Uttarakhand Kedarnath helicopter booking portal.",
    },
    {
        "service": "Uttarakhand Chardham Registration",
        "portal": "https://registrationandtouristcare.uk.gov.in",
        "notes": "Mandatory free registration for Chardham Yatra.",
    },
    {
        "service": "Tirupati Darshan & Accommodation (TTD)",
        "portal": "https://ttdevasthanams.ap.gov.in",
        "notes": "Official Tirumala Tirupati Devasthanams portal.",
    },
    {
        "service": "Shri Mata Vaishno Devi Shrine Board",
        "portal": "https://www.maavaishnodevi.org",
        "notes": "Official helicopter, battery car, and yatra parchi portal.",
    },
    {
        "service": "GMVN Tourist Rest Houses",
        "portal": "https://gmvnonline.com",
        "notes": "Official Garhwal Mandal Vikas Nigam stay bookings.",
    },
]

SAFETY_CHECKLIST = [
    "Book Chardham helicopter tickets only through heliyatra.irctc.co.in (IRCTC HeliYatra) after completing registration on registrationandtouristcare.uk.gov.in.",
    "Book Tirupati special entry darshan and TTD rooms strictly via ttdevasthanams.ap.gov.in.",
    "Official shrine boards and state tourism portals collect payments through integrated bank payment gateways—never via personal UPI handles or WhatsApp QR codes.",
    "Be cautious of paid search ads appearing above official .gov.in or .org results; verify the exact domain before paying.",
    "If you transferred an advance to a fake booking site, preserve screenshots and UTRs, dial 1930, and file a report on cybercrime.gov.in.",
]


def _extract_host(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
    return parsed.scheme.lower(), (parsed.hostname or "").lower().rstrip(".")


def _is_official_domain(host: str) -> bool:
    if not host:
        return False
    return host in OFFICIAL_TRAVEL_DOMAINS or any(
        host.endswith(f".{dom}") for dom in OFFICIAL_TRAVEL_DOMAINS
    )


def _extract_vpas(text: str) -> list[str]:
    vpas = set()
    for match in VPA_PATTERN.findall(text or ""):
        user, handle = match.split("@", 1)
        lower_handle = handle.lower()
        if lower_handle in FREEMAIL_HANDLES or "." in lower_handle:
            continue
        if user and lower_handle:
            vpas.add(f"{user}@{lower_handle}")
    return sorted(vpas)


def verify_travel_booking_portal(
    portal_url: str = "",
    service_type: str = "chardham_helicopter",
    upi_vpa: str = "",
    contact_number: str = "",
    page_or_chat_text: str = "",
    demanded_advance_inr: float = 0.0,
) -> dict:
    clean_url = (portal_url or "").strip()
    clean_vpa = (upi_vpa or "").strip()
    clean_text = (page_or_chat_text or "").strip()
    clean_contact = (contact_number or "").strip()

    if not clean_url and not clean_vpa and not clean_text:
        raise ValueError(
            "Provide a booking website URL, UPI VPA, or page/WhatsApp text to verify."
        )

    risk_score = 0
    flags = []

    scheme = ""
    host = ""
    is_official = False
    is_lookalike = False

    if clean_url:
        scheme, host = _extract_host(clean_url)
        is_official = _is_official_domain(host)
        is_lookalike = any(kw in host for kw in LOOKALIKE_TRAVEL_KEYWORDS) and not is_official
        has_disposable_tld = any(host.endswith(tld) for tld in DISPOSABLE_TLDS)

        if is_lookalike:
            risk_score += 45
            flags.append(
                {
                    "code": "LOOKALIKE_PILGRIMAGE_DOMAIN",
                    "severity": "critical",
                    "title": f"Lookalike Pilgrimage / IRCTC Domain ({host})",
                    "detail": f"Domain '{host}' uses yatra/temple/IRCTC keywords but is not on the official state tourism or shrine-board whitelist.",
                }
            )
        elif not is_official and host:
            risk_score += 22
            flags.append(
                {
                    "code": "UNLISTED_BOOKING_DOMAIN",
                    "severity": "medium",
                    "title": f"Unlisted Booking Domain ({host})",
                    "detail": "Domain is not an official temple trust, state tourism, or IRCTC portal. Verify authorization independently.",
                }
            )

        if has_disposable_tld:
            risk_score += 28
            flags.append(
                {
                    "code": "DISPOSABLE_BOOKING_TLD",
                    "severity": "high",
                    "title": f"High-Risk Disposable TLD ({host})",
                    "detail": "Low-cost TLDs are frequently used for short-lived fake helicopter and hotel booking clones.",
                }
            )

        if scheme == "http":
            risk_score += 14
            flags.append(
                {
                    "code": "INSECURE_HTTP_BOOKING_SITE",
                    "severity": "medium",
                    "title": f"Unencrypted HTTP Booking Portal ({host})",
                    "detail": "Official booking portals enforce HTTPS.",
                }
            )

    combined_text = f"{clean_vpa} {clean_text}"
    extracted_vpas = _extract_vpas(combined_text)
    if clean_vpa and "@" in clean_vpa and clean_vpa.lower() not in [v.lower() for v in extracted_vpas]:
        if "." not in clean_vpa.split("@", 1)[1]:
            extracted_vpas.append(clean_vpa.lower())

    personal_vpas = [
        v for v in extracted_vpas if v.split("@", 1)[1].lower() in PERSONAL_UPI_HANDLES
    ]
    if personal_vpas:
        risk_score += 36
        flags.append(
            {
                "code": "PERSONAL_UPI_VPA_ON_BOOKING",
                "severity": "critical",
                "title": f"Personal UPI Handle Used for Advance ({', '.join(sorted(set(personal_vpas)))})",
                "detail": "Official shrine boards, IRCTC, and state tourism sites generally use integrated payment gateways rather than personal UPI VPAs.",
            }
        )
    elif extracted_vpas:
        risk_score += 20
        flags.append(
            {
                "code": "DIRECT_UPI_VPA_REQUEST",
                "severity": "high",
                "title": f"Direct UPI Transfer Requested ({', '.join(extracted_vpas)})",
                "detail": "Verify the merchant name on your UPI app before authorizing any transfer.",
            }
        )

    lower_text = clean_text.lower()
    urgency_hits = sorted({kw for kw in URGENCY_AND_ADVANCE_KEYWORDS if kw in lower_text})
    if urgency_hits:
        risk_score += min(30, 14 + len(urgency_hits) * 5)
        flags.append(
            {
                "code": "BOOKING_URGENCY_AND_ADVANCE_CUES",
                "severity": "high",
                "title": "Urgency / WhatsApp Advance Payment Pressure",
                "detail": f"Detected cues: {', '.join(urgency_hits)}.",
            }
        )

    if clean_contact and re.match(r"^(?:\+?91[\s\-]?|0)?[6-9]\d{9}$", re.sub(r"[\s\-]", "", clean_contact)):
        risk_score += 18
        flags.append(
            {
                "code": "PERSONAL_MOBILE_BOOKING_DESK",
                "severity": "medium",
                "title": f"Personal Mobile Number Listed as Booking Desk ({clean_contact})",
                "detail": "Official portals typically list toll-free or verified landline helpline numbers.",
            }
        )

    if demanded_advance_inr >= 5000 and not is_official:
        risk_score += 16
        flags.append(
            {
                "code": "HIGH_ADVANCE_UNVERIFIED_PORTAL",
                "severity": "high",
                "title": f"High Advance Demand on Unverified Portal (INR {demanded_advance_inr:,.0f})",
                "detail": "Avoid paying large UPI advances before verifying the operator on an official tourism/temple portal.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        risk_band = "critical"
        verdict = "likely_fake_booking_portal"
        recommendation = (
            "Do not send a UPI advance or share booking screenshots on WhatsApp. Use only the official portal listed below. "
            "If you already paid, dial 1930 and file a complaint on cybercrime.gov.in."
        )
    elif clamped_score >= 30:
        risk_band = "high"
        verdict = "unverified_booking_caution"
        recommendation = (
            "Proceed with caution. Cross-check this operator on the official state tourism or temple trust portal before paying."
        )
    elif is_official and not personal_vpas:
        risk_band = "low"
        verdict = "official_whitelisted_domain"
        recommendation = (
            "Domain matches the official pilgrimage/travel whitelist. Confirm the exact URL bar in your browser before completing payment."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_booking_scam_markers"
        recommendation = (
            "No lookalike domains or personal UPI advance cues detected. Always prefer official tourism and temple trust portals."
        )

    return {
        "service_type": service_type,
        "hostname": host or None,
        "is_official_domain": is_official,
        "is_lookalike_domain": is_lookalike,
        "extracted_vpas": sorted(set(extracted_vpas)),
        "demanded_advance_inr": round(max(0.0, float(demanded_advance_inr)), 2),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "official_directory": OFFICIAL_PILGRIMAGE_DIRECTORY,
        "safety_checklist": SAFETY_CHECKLIST,
    }