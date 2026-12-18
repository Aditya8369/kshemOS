"""AI-assisted abuse classification, safety guidance, evidence validation, and complaint drafting."""

from __future__ import annotations

import os
import re
from typing import Any

from app.services.claude_client import ask_claude

MAX_EVIDENCE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EVIDENCE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".json"}

CYBERBULLYING_CATEGORIES: dict[str, dict[str, str]] = {
    "cyberbullying_harassment": {
        "id": "cyberbullying_harassment",
        "label": "Cyberbullying & Repeated Harassment",
        "description": "Repeated abusive messages, humiliation, or targeted online bullying.",
    },
    "cyberstalking": {
        "id": "cyberstalking",
        "label": "Cyberstalking & Unwanted Contact",
        "description": "Persistent tracking, unwanted monitoring, or repeated contact after blocking.",
    },
    "threats_intimidation": {
        "id": "threats_intimidation",
        "label": "Online Threats & Intimidation",
        "description": "Direct threats of physical harm, doxxing, or workplace/family intimidation.",
    },
    "sextortion_blackmail": {
        "id": "sextortion_blackmail",
        "label": "Sextortion & Digital Blackmail",
        "description": "Demands for money, favors, or further content under threat of exposure.",
    },
    "social_media_impersonation": {
        "id": "social_media_impersonation",
        "label": "Social Media Impersonation",
        "description": "Accounts pretending to be you to deceive contacts or damage reputation.",
    },
    "image_based_abuse": {
        "id": "image_based_abuse",
        "label": "Image-Based Abuse & Non-Consensual Threats",
        "description": "Threatening or sharing private, morphed, or non-consensual images/videos.",
    },
    "fake_profile_harassment": {
        "id": "fake_profile_harassment",
        "label": "Fake Profiles & Targeted Harassment",
        "description": "Coordinated fake accounts posting defamatory content or harassing comments.",
    },
}

_ABUSE_PATTERNS: list[tuple[str, str, str, tuple[str, ...]]] = [
    (
        "sextortion_coercion",
        "Sextortion / Coercion Indicators",
        "high",
        ("nude", "intimate", "video call", "morphed", "leak your", "share your photos", "sextortion"),
    ),
    (
        "blackmail_extortion",
        "Blackmail & Extortion Demands",
        "high",
        ("pay or", "send money", "blackmail", "extort", "ransom", "or else i will", "pay within"),
    ),
    (
        "threats_intimidation",
        "Threats & Intimidation",
        "high",
        ("kill", "harm you", "destroy your", "find your address", "doxx", "ruin your life", "threat"),
    ),
    (
        "cyberstalking",
        "Cyberstalking & Persistent Contact",
        "medium",
        ("following me", "new account", "keeps messaging", "blocked him", "blocked her", "stalking", "tracking"),
    ),
    (
        "impersonation",
        "Impersonation / Fake Profile",
        "medium",
        ("fake account", "fake profile", "impersonating", "using my photo", "pretending to be me"),
    ),
    (
        "harassment",
        "Harassment & Abusive Language",
        "medium",
        ("harass", "bully", "abusing", "insult", "defame", "humiliate", "slur"),
    ),
]


class EvidenceValidationError(ValueError):
    """Raised when an uploaded evidence file fails format, size, or magic-byte checks."""


def validate_category(category: str) -> str:
    cleaned = (category or "").strip().lower()
    if cleaned not in CYBERBULLYING_CATEGORIES:
        raise ValueError(f"Unsupported cyberbullying/extortion category '{category}'.")
    return cleaned


def validate_evidence_file(filename: str, raw_bytes: bytes) -> tuple[str, str]:
    """Validate uploaded evidence file extension, size, and magic bytes; return (safe_name, mime_type)."""
    if not filename:
        raise EvidenceValidationError("Evidence file must have a filename.")
    safe_name = os.path.basename(filename).strip()
    ext = os.path.splitext(safe_name.lower())[1]
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise EvidenceValidationError(
            "Unsupported file type. Allowed: .png, .jpg, .jpeg, .webp, .pdf, .txt, .json."
        )
    if not raw_bytes:
        raise EvidenceValidationError("Uploaded evidence file is empty.")
    if len(raw_bytes) > MAX_EVIDENCE_BYTES:
        raise EvidenceValidationError("Evidence file exceeds the 5 MB maximum size.")

    if ext == ".png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise EvidenceValidationError("Invalid PNG file header.")
    if ext in {".jpg", ".jpeg"} and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise EvidenceValidationError("Invalid JPEG file header.")
    if ext == ".webp" and not (raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP"):
        raise EvidenceValidationError("Invalid WEBP file header.")
    if ext == ".pdf" and not raw_bytes.startswith(b"%PDF-"):
        raise EvidenceValidationError("Invalid PDF file header.")

    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".json": "application/json",
    }
    return safe_name, mime_map[ext]


def classify_abuse_text(description: str) -> dict[str, Any]:
    """Classify incident text using deterministic rules + optional AI enrichment."""
    text = (description or "").strip()
    if len(text) < 5:
        raise ValueError("Incident description must be at least 5 characters.")

    lowered = text.lower()
    indicators: list[dict[str, str]] = []
    for ind_id, title, severity, keywords in _ABUSE_PATTERNS:
        hits = [kw for kw in keywords if kw in lowered]
        if hits:
            indicators.append(
                {
                    "id": ind_id,
                    "title": title,
                    "severity": severity,
                    "matched_cues": ", ".join(hits[:3]),
                }
            )

    high_count = sum(1 for i in indicators if i["severity"] == "high")
    if high_count >= 1 or len(indicators) >= 3:
        risk_level = "High Risk"
    elif len(indicators) >= 1:
        risk_level = "Medium Risk"
    else:
        risk_level = "Low Risk"

    detected_category = "cyberbullying_harassment"
    ids = {i["id"] for i in indicators}
    if "sextortion_coercion" in ids or "blackmail_extortion" in ids:
        detected_category = "sextortion_blackmail"
    elif "threats_intimidation" in ids:
        detected_category = "threats_intimidation"
    elif "impersonation" in ids:
        detected_category = "social_media_impersonation"
    elif "cyberstalking" in ids:
        detected_category = "cyberstalking"

    explanation = (
        f"Detected {len(indicators)} pattern indicator(s): {', '.join(i['title'] for i in indicators)}."
        if indicators
        else "No specific high-risk extortion or threat keywords were matched; review context carefully."
    )

    ai_status = "not_configured"
    ai_summary: str | None = None
    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        try:
            ai_summary = ask_claude(
                system_prompt=(
                    "You are a trauma-informed cyberbullying support assistant. "
                    "Summarize the potential abuse patterns neutrally in 2 sentences. "
                    "Never make legal conclusions or label individuals as criminals."
                ),
                user_prompt=text[:1500],
                max_tokens=180,
            )
            ai_status = "completed"
        except Exception:
            ai_status = "fallback"
            ai_summary = None

    return {
        "detected_category": detected_category,
        "detected_category_label": CYBERBULLYING_CATEGORIES[detected_category]["label"],
        "risk_level": risk_level,
        "indicators": indicators,
        "explanation": explanation,
        "ai_status": ai_status,
        "ai_summary": ai_summary,
        "disclaimer": (
            "Automated and AI-assisted classifications are supportive indicators only, not confirmed legal findings."
        ),
        "recommended_next_steps": [
            "Preserve screenshots, URLs, and chat exports before blocking or deleting accounts.",
            "Do not confront the perpetrator or pay/negotiate with extortionists.",
            "Report to https://cybercrime.gov.in/ or call 1930 (112 for immediate physical danger).",
        ],
    }


def get_safety_guidance(category: str) -> dict[str, Any]:
    """Return structured, trauma-informed safety and response guidance."""
    cat = validate_category(category)
    is_extortion = cat in {"sextortion_blackmail", "image_based_abuse"}
    return {
        "category": cat,
        "immediate_safety": [
            "Do NOT pay, negotiate, or send additional images/information to extortionists."
            if is_extortion
            else "Do NOT engage in arguments or retaliate against abusive accounts.",
            "Preserve full-screen evidence (timestamps, profile URLs, usernames) BEFORE blocking.",
            "Block and report the offending account on the platform using official in-app reporting.",
        ],
        "account_and_privacy": [
            "Set social media profiles to private and restrict who can message or tag you.",
            "Enable 2-Step Verification (MFA) on email, WhatsApp, and social accounts.",
            "Review active sessions and revoke unrecognized devices.",
        ],
        "emergency_escalation": {
            "urgent_danger": "If you face immediate physical danger, call 112 (Emergency) or local police immediately.",
            "cybercrime_helpline": "1930 (National Cybercrime Helpline)",
            "ncrp_portal": "https://cybercrime.gov.in/",
            "women_helpline": "1091 / 181 (Women Helpline, India)",
        },
    }


def generate_complaint_draft(
    case_data: dict[str, Any],
    *,
    complainant_name: str = "",
    complainant_phone: str = "",
    actions_taken: str = "",
) -> dict[str, Any]:
    """Generate an editable complaint draft without inventing missing facts or legal provisions."""
    missing_fields: list[str] = []
    name_val = complainant_name.strip() or "[Not provided by user]"
    phone_val = complainant_phone.strip() or "[Not provided by user]"
    if not complainant_name.strip():
        missing_fields.append("Complainant Name")
    if not complainant_phone.strip():
        missing_fields.append("Complainant Phone")

    incidents = case_data.get("incidents") or []
    evidence = case_data.get("evidence_items") or []

    timeline_lines = []
    for idx, inc in enumerate(incidents, start=1):
        timeline_lines.append(
            f"{idx}. Date: {inc.get('incident_date') or '[Date not provided]'} | "
            f"Platform: {inc.get('platform')} | "
            f"Account/Handle: {inc.get('account_handle') or '[Not provided]'}\n"
            f"   Summary: {inc.get('description')}"
        )

    evidence_lines = []
    for idx, ev in enumerate(evidence, start=1):
        evidence_lines.append(
            f"{idx}. {ev.get('filename')} ({ev.get('evidence_type')}) — "
            f"SHA-256: {ev.get('sha256_hash')} | Vault ID: {ev.get('vault_artifact_id')}"
        )

    draft_text = (
        "CYBERCRIME COMPLAINT DRAFT (EDITABLE)\n"
        "=====================================\n"
        f"Complainant Name: {name_val}\n"
        f"Contact Number: {phone_val}\n"
        f"Case Title: {case_data.get('title')}\n"
        f"Category: {CYBERBULLYING_CATEGORIES.get(case_data.get('category', ''), {}).get('label', case_data.get('category'))}\n\n"
        "1. INCIDENT TIMELINE & DETAILS\n"
        + ("\n".join(timeline_lines) if timeline_lines else "[No incidents recorded]")
        + "\n\n2. PRESERVED DIGITAL EVIDENCE REFERENCES\n"
        + ("\n".join(evidence_lines) if evidence_lines else "[No digital evidence attached yet]")
        + "\n\n3. ACTIONS ALREADY TAKEN\n"
        + (actions_taken.strip() or "[Not provided by user]")
        + "\n\nNote: Submit this information via https://cybercrime.gov.in/ or helpline 1930."
    )

    return {
        "draft_text": draft_text,
        "missing_fields": missing_fields,
        "evidence_count": len(evidence),
        "incident_count": len(incidents),
    }
