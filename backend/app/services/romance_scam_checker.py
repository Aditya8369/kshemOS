import re

CUSTOMS_GIFT_KEYWORDS = [
    "customs clearance",
    "customs fee",
    "airport customs",
    "gift parcel",
    "diplomatic parcel",
    "courier parcel",
    "anti-money laundering certificate",
    "parcel seized",
    "pay clearance fee",
    "customs duty",
    "delhi airport",
    "mumbai airport",
    "gold jewelry inside",
    "cash inside parcel",
    "pounds inside",
    "dollars inside",
    "unclaimed parcel",
    "delivery agent calling",
]

NRI_MILITARY_IMPERSONATION_KEYWORDS = [
    "nri doctor",
    "uk surgeon",
    "us army",
    "un peacekeeping",
    "oil rig",
    "offshore engineer",
    "marine engineer",
    "widower",
    "lost my wife",
    "looking for soulmate",
    "coming to india next week",
    "settle in india",
    "card blocked abroad",
    "bank account frozen overseas",
    "cannot access my account",
    "flight ticket money",
    "stranded at airport",
]

OFF_PLATFORM_MIGRATION_KEYWORDS = [
    "move to whatsapp",
    "switch to whatsapp",
    "chat on telegram",
    "delete profile",
    "deactivate matrimonial",
    "private email",
    "hangouts",
    "not active on this site",
    "my roaming number",
]

FINANCIAL_URGENCY_KEYWORDS = [
    "send money",
    "urgent transfer",
    "upi",
    "neft",
    "rtgs",
    "western union",
    "bitcoin",
    "usdt",
    "gift card",
    "apple card",
    "google play card",
    "borrow for 2 days",
    "promise to repay",
    "medical emergency",
    "surgery bill",
    "don't tell your family",
    "keep this between us",
]

FOREIGN_PHONE_PATTERN = re.compile(r"\+(?!91)\d{1,3}[\s\-]?\d{6,12}")
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})")

FREEMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
    "mail.com",
}

SAFETY_CHECKLIST = [
    "Perform a reverse image search (Google Lens / TinEye) on every profile photo to check for stolen or stock/AI-generated faces.",
    "Never pay any 'customs clearance', 'anti-money laundering', or 'airport release' fee for a gift parcel sent by an online match.",
    "Real customs officials and courier companies never collect clearance fees into personal bank accounts or UPI handles.",
    "Refuse to move off the matrimonial platform quickly; scammers push to WhatsApp/Telegram to evade moderation logs.",
    "If you have already sent money, preserve chat screenshots and UTRs, dial 1930 immediately, and report at cybercrime.gov.in.",
]


def evaluate_romance_scam(
    platform_name: str = "Matrimonial Portal",
    claimed_profession: str = "",
    claimed_location: str = "",
    contact_handle: str = "",
    chat_transcript: str = "",
    profile_photo_reverse_hits: int = 0,
    refuses_video_call: bool = False,
    demanded_amount_inr: float = 0.0,
) -> dict:
    clean_text = (chat_transcript or "").strip()
    clean_prof = (claimed_profession or "").strip()
    clean_loc = (claimed_location or "").strip()
    clean_contact = (contact_handle or "").strip()

    if not clean_text and not clean_prof and not clean_contact and profile_photo_reverse_hits == 0:
        raise ValueError(
            "Provide a conversation transcript, claimed profession, contact handle, or photo check result to evaluate."
        )

    lower_corpus = f"{clean_prof} {clean_loc} {clean_text}".lower()
    risk_score = 0
    flags = []

    customs_hits = sorted({kw for kw in CUSTOMS_GIFT_KEYWORDS if kw in lower_corpus})
    if customs_hits:
        risk_score += min(45, 24 + len(customs_hits) * 6)
        flags.append(
            {
                "code": "CUSTOMS_GIFT_PARCEL_SCAM",
                "severity": "critical",
                "title": "Fake Gift-Parcel / Airport Customs Fee Lure",
                "detail": f"Matched customs-scam cues: {', '.join(customs_hits)}.",
            }
        )

    persona_hits = sorted({kw for kw in NRI_MILITARY_IMPERSONATION_KEYWORDS if kw in lower_corpus})
    if persona_hits:
        risk_score += min(32, 16 + len(persona_hits) * 5)
        flags.append(
            {
                "code": "NRI_MILITARY_IMPERSONATION",
                "severity": "high",
                "title": "NRI / Military / Offshore Impersonation Script",
                "detail": f"Matched classic persona cues: {', '.join(persona_hits)}.",
            }
        )

    migration_hits = sorted({kw for kw in OFF_PLATFORM_MIGRATION_KEYWORDS if kw in lower_corpus})
    if migration_hits:
        risk_score += min(22, 12 + len(migration_hits) * 4)
        flags.append(
            {
                "code": "OFF_PLATFORM_MIGRATION",
                "severity": "medium",
                "title": "Rapid Off-Platform Migration (WhatsApp / Telegram)",
                "detail": f"Detected migration phrases: {', '.join(migration_hits)}.",
            }
        )

    finance_hits = sorted({kw for kw in FINANCIAL_URGENCY_KEYWORDS if kw in lower_corpus})
    if finance_hits or demanded_amount_inr > 0:
        risk_score += min(38, 18 + len(finance_hits) * 6)
        flags.append(
            {
                "code": "EMOTIONAL_FINANCIAL_REQUEST",
                "severity": "critical",
                "title": "Emotional-Grooming Financial / Gift-Card Request",
                "detail": (
                    f"Detected financial cues: {', '.join(finance_hits)}."
                    if finance_hits
                    else f"Demanded amount of INR {demanded_amount_inr:,.0f} flagged."
                ),
            }
        )

    if profile_photo_reverse_hits > 0:
        risk_score += 35 if profile_photo_reverse_hits >= 2 else 22
        flags.append(
            {
                "code": "STOLEN_OR_SYNTHETIC_PHOTO",
                "severity": "critical",
                "title": f"Stolen / Duplicate Profile Photo ({profile_photo_reverse_hits} Reverse Match(es))",
                "detail": "Profile photo appears elsewhere online under different names or stock/AI repositories.",
            }
        )

    if refuses_video_call:
        risk_score += 18
        flags.append(
            {
                "code": "VIDEO_CALL_EVASION",
                "severity": "medium",
                "title": "Persistent Video-Call Refusal / Camera Excuses",
                "detail": "Scammers avoid live video verification to conceal stolen or synthetic profile identities.",
            }
        )

    if FOREIGN_PHONE_PATTERN.search(f"{clean_contact} {clean_text}"):
        risk_score += 15
        flags.append(
            {
                "code": "FOREIGN_VOIP_NUMBER",
                "severity": "medium",
                "title": "International / Virtual Phone Number Detected",
                "detail": "Foreign or VoIP numbers are frequently used to disguise scam-center origins.",
            }
        )

    email_match = EMAIL_PATTERN.search(f"{clean_contact} {clean_text}")
    if email_match and email_match.group(1).lower() in FREEMAIL_DOMAINS:
        risk_score += 10
        flags.append(
            {
                "code": "PERSONAL_FREEMAIL_CONTACT",
                "severity": "low",
                "title": f"Personal Freemail Used ({email_match.group(1).lower()})",
                "detail": "Always verify claimed hospital/corporate/embassy affiliations independently.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        verdict = "likely_matrimonial_romance_scam"
        recommendation = (
            "Do not send money, gift cards, or customs fees. Block the contact, report the profile to the matrimonial portal, "
            "and if funds were transferred, dial 1930 / file at cybercrime.gov.in immediately."
        )
    elif clamped_score >= 35:
        risk_band = "high"
        verdict = "suspicious_grooming_pattern"
        recommendation = (
            "High caution advised. Insist on a live video call and independent family verification before sharing personal details or money."
        )
    else:
        risk_band = "low"
        verdict = "no_overt_scam_markers"
        recommendation = (
            "No overt parcel-customs or impersonation scripts detected. Continue verifying identity safely on-platform."
        )

    return {
        "platform_name": platform_name or "Matrimonial Portal",
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "demanded_amount_inr": round(max(0.0, float(demanded_amount_inr)), 2),
        "recommendation": recommendation,
        "flags": flags,
        "safety_checklist": SAFETY_CHECKLIST,
    }