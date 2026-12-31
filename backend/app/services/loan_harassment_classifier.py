"""Loan-app harassment & illegal contact-scraping evidence classifier with PII redaction."""

from __future__ import annotations

import re
from typing import Any

_PHONE_RE = re.compile(r"(?:\+91[\s\-]?|0)?\b[6-9]\d{9}\b")

_EXTORTION_PATTERNS: tuple[str, ...] = (
    "morphed photo",
    "nude photo",
    "leak your photo",
    "share with your contacts",
    "send to your family",
    "destroy your reputation",
    "defame",
    "police will come",
    "kill you",
    "blackmail",
    "obscene",
)

_CONTACT_SCRAPE_PATTERNS: tuple[str, ...] = (
    "contact list",
    "contacts permission",
    "gallery access",
    "call your boss",
    "message your relatives",
    "whatsapp group of your contacts",
    "phonebook",
    "read sms",
)

_THIRD_PARTY_PATTERNS: tuple[str, ...] = (
    "called my mother",
    "called my father",
    "called my boss",
    "messaged my friend",
    "harassing family",
    "relative received",
)

_BENIGN_REMINDER_PATTERNS: tuple[str, ...] = (
    "emi due",
    "repayment reminder",
    "official portal",
    "customer care",
    "grace period",
)


def classify_loan_harassment_evidence(
    *,
    messages: list[str] | None = None,
    call_count_24h: int = 0,
    requested_permissions: list[str] | None = None,
    third_party_contacted: bool = False,
) -> dict[str, Any]:
    """Classify loan-app harassment evidence, redacting phone numbers and preserving uncertainty."""
    clean_msgs = [str(m).strip() for m in (messages or []) if str(m).strip()]
    corpus = " ".join(clean_msgs).lower()
    perms = {str(p).strip().lower() for p in (requested_permissions or []) if str(p).strip()}

    extortion_hits = sorted({p for p in _EXTORTION_PATTERNS if p in corpus})
    scrape_hits = sorted({p for p in _CONTACT_SCRAPE_PATTERNS if p in corpus})
    third_party_hits = sorted({p for p in _THIRD_PARTY_PATTERNS if p in corpus})
    benign_hits = sorted({p for p in _BENIGN_REMINDER_PATTERNS if p in corpus})

    invasive_perms = sorted(
        p for p in perms if any(k in p for k in ("read_contacts", "contacts", "read_call_log", "read_sms", "gallery", "media"))
    )

    score = 0
    categories: list[str] = []
    if extortion_hits:
        score += 45
        categories.append("extortion_or_defamation")
    if scrape_hits or invasive_perms:
        score += 30
        categories.append("illegal_contact_scraping")
    if third_party_hits or third_party_contacted:
        score += 25
        categories.append("third_party_harassment")
    if call_count_24h >= 10:
        score += 20
        categories.append("excessive_contact_frequency")
    elif call_count_24h >= 5:
        score += 10
        categories.append("elevated_contact_frequency")

    if not categories and benign_hits:
        score = 5
        categories.append("standard_repayment_reminder")

    risk_score = min(100, score)
    severity = "critical" if risk_score >= 70 else "high" if risk_score >= 45 else "medium" if risk_score >= 25 else "low"
    redacted_previews = [_PHONE_RE.sub("[PHONE_REDACTED]", m)[:160] for m in clean_msgs[:5]]

    reporting_guidance: list[dict[str, str]] = []
    if "extortion_or_defamation" in categories:
        reporting_guidance.append(
            {"authority": "Cyber Crime / Police (1930)", "reference": "IT Act § 66E / § 67 & BNS extortion provisions"}
        )
    if "illegal_contact_scraping" in categories or "third_party_harassment" in categories:
        reporting_guidance.append(
            {"authority": "RBI Sachet / Ombudsman", "reference": "RBI Digital Lending Guidelines (prohibited contact/gallery scraping)"}
        )

    return {
        "risk_score": risk_score,
        "severity": severity,
        "categories": categories,
        "indicators": {
            "extortion_phrases": extortion_hits,
            "contact_scrape_signals": scrape_hits,
            "invasive_permissions": invasive_perms,
            "third_party_signals": third_party_hits,
            "call_count_24h": max(0, int(call_count_24h)),
        },
        "reporting_guidance": reporting_guidance,
        "redacted_evidence_previews": redacted_previews,
        "uncertainty_note": "Evidence classification indicator only; isolated messages do not prove intent or legality.",
    }
