"""Cross-platform profile identification, similarity analysis, reporting guidance, and report builder."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from app.services.typosquat_engine import levenshtein_distance, normalize_homoglyphs
from app.services.url_ssrf_redirect import UrlValidationError, validate_url_syntax

VALID_CASE_STATUSES = {
    "new",
    "under_investigation",
    "evidence_collected",
    "reported_to_platform",
    "resolved",
    "closed",
}

VALID_ACCESS_STATUSES = {"public", "private", "deleted", "unavailable"}

PLATFORM_PATTERNS: dict[str, tuple[str, ...]] = {
    "instagram": ("instagram.com", "instagr.am"),
    "facebook": ("facebook.com", "fb.com", "m.facebook.com"),
    "linkedin": ("linkedin.com",),
    "x": ("x.com", "twitter.com", "mobile.twitter.com"),
    "youtube": ("youtube.com", "youtu.be"),
    "telegram": ("t.me", "telegram.me"),
    "whatsapp": ("wa.me", "chat.whatsapp.com"),
}

PLATFORM_REPORTING_GUIDANCE: dict[str, dict[str, Any]] = {
    "instagram": {
        "platform": "instagram",
        "label": "Instagram",
        "report_url": "https://help.instagram.com/370054663112398",
        "steps": [
            "Open the impersonating profile and tap the three-dot menu.",
            "Select Report -> Pretending to be someone -> Me / Someone I know.",
            "Preserve screenshots of the profile URL, bio, and posts before reporting.",
        ],
    },
    "facebook": {
        "platform": "facebook",
        "label": "Facebook",
        "report_url": "https://www.facebook.com/help/174210519303259",
        "steps": [
            "Go to the fake profile and click the three-dot menu.",
            "Choose Find support or report profile -> Pretending to be someone.",
            "Keep a copy of the profile URL and any messages sent to your contacts.",
        ],
    },
    "linkedin": {
        "platform": "linkedin",
        "label": "LinkedIn",
        "report_url": "https://www.linkedin.com/help/linkedin/answer/a1341016",
        "steps": [
            "Open the profile, click More -> Report / Block.",
            "Select 'This person is impersonating someone' and upload required verification if requested.",
        ],
    },
    "x": {
        "platform": "x",
        "label": "X (Twitter)",
        "report_url": "https://help.x.com/en/forms/authenticity/impersonation",
        "steps": [
            "Visit the X Impersonation report form.",
            "Provide the fake @handle, your official @handle, and proof of identity if requested.",
        ],
    },
    "youtube": {
        "platform": "youtube",
        "label": "YouTube",
        "report_url": "https://support.google.com/youtube/answer/2801947",
        "steps": [
            "Open the channel's About page, click the flag icon -> Report user -> Impersonation.",
            "Include your official channel URL for comparison.",
        ],
    },
    "other": {
        "platform": "other",
        "label": "Other Platform",
        "report_url": "https://cybercrime.gov.in/",
        "steps": [
            "Save full-page screenshots showing the URL, handle, and display name.",
            "Use the platform's in-app impersonation report form and file at cybercrime.gov.in if misuse continues.",
        ],
    },
}


def identify_platform_from_url(raw_url: str) -> dict[str, Any]:
    """Validate a profile URL and identify the social media platform without scraping."""
    cleaned, host, _ = validate_url_syntax(raw_url)
    host_l = host.lower().lstrip("www.")
    detected = "other"
    for plat, domains in PLATFORM_PATTERNS.items():
        if any(host_l == d or host_l.endswith(f".{d}") for d in domains):
            detected = plat
            break

    parsed = urlparse(cleaned)
    path_parts = [p for p in parsed.path.split("/") if p]
    extracted_handle = path_parts[0].lstrip("@") if path_parts else None

    return {
        "normalized_url": cleaned,
        "host": host_l,
        "platform": detected,
        "platform_label": PLATFORM_REPORTING_GUIDANCE.get(detected, PLATFORM_REPORTING_GUIDANCE["other"])["label"],
        "extracted_handle": extracted_handle,
    }


def _string_similarity(a: str, b: str) -> float:
    na = re.sub(r"[^a-z0-9]", "", normalize_homoglyphs((a or "").lower()))
    nb = re.sub(r"[^a-z0-9]", "", normalize_homoglyphs((b or "").lower()))
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    dist = levenshtein_distance(na, nb)
    return round(max(0.0, 1.0 - (dist / max(len(na), len(nb), 1))), 3)


def _token_jaccard(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]{3,}", (a or "").lower()))
    tb = set(re.findall(r"[a-z0-9]{3,}", (b or "").lower()))
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta | tb), 3)


def analyze_profile_similarity(
    *,
    reference_username: str = "",
    reference_display_name: str = "",
    reference_bio: str = "",
    suspect_username: str = "",
    suspect_display_name: str = "",
    suspect_bio: str = "",
    profile_url: str = "",
) -> dict[str, Any]:
    """Compare a suspicious profile against user-provided reference identity information."""
    user_sim = _string_similarity(reference_username, suspect_username)
    name_sim = _string_similarity(reference_display_name, suspect_display_name)
    bio_sim = _token_jaccard(reference_bio, suspect_bio)

    indicators: list[dict[str, Any]] = []
    score = 0

    if reference_username and suspect_username:
        if suspect_username.lower().strip("@") == reference_username.lower().strip("@"):
            indicators.append(
                {
                    "id": "exact_username_match",
                    "type": "exact_match",
                    "severity": "high",
                    "detail": f"Exact username match ('{suspect_username}') against reference identity.",
                }
            )
            score += 40
        elif user_sim >= 0.72:
            indicators.append(
                {
                    "id": "lookalike_username",
                    "type": "approximate_match",
                    "severity": "high",
                    "detail": f"Username '{suspect_username}' closely resembles '{reference_username}' ({user_sim:.0%} similarity).",
                }
            )
            score += int(round(user_sim * 35))

    if reference_display_name and suspect_display_name:
        if name_sim == 1.0:
            indicators.append(
                {
                    "id": "exact_display_name_match",
                    "type": "exact_match",
                    "severity": "medium",
                    "detail": f"Display name matches reference '{reference_display_name}'.",
                }
            )
            score += 25
        elif name_sim >= 0.75:
            indicators.append(
                {
                    "id": "approximate_display_name_match",
                    "type": "approximate_match",
                    "severity": "medium",
                    "detail": f"Display name closely matches reference ({name_sim:.0%} similarity).",
                }
            )
            score += 18

    if reference_bio and suspect_bio and bio_sim >= 0.35:
        indicators.append(
            {
                "id": "bio_overlap",
                "type": "approximate_match",
                "severity": "medium",
                "detail": f"Biography shares {bio_sim:.0%} keyword overlap with reference bio.",
            }
        )
        score += int(round(bio_sim * 25))

    if suspect_bio and re.search(r"free|cash|crypto|prize|giveaway|invest|guaranteed|dm for", suspect_bio, re.I):
        indicators.append(
            {
                "id": "misleading_bio_bait",
                "type": "behavior",
                "severity": "high",
                "detail": "Suspicious profile bio contains financial/reward bait language.",
            }
        )
        score += 20

    risk_score = min(100, score)
    if risk_score >= 75:
        risk_level = "Critical"
    elif risk_score >= 50:
        risk_level = "High"
    elif risk_score >= 25:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    overall_similarity = round(
        max(user_sim, name_sim, bio_sim) if (user_sim or name_sim or bio_sim) else 0.0,
        3,
    )

    return {
        "overall_similarity": overall_similarity,
        "username_similarity": user_sim,
        "display_name_similarity": name_sim,
        "bio_similarity": bio_sim,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "indicators": indicators,
        "profile_url": profile_url or None,
        "disclaimer": (
            "Similarity scores are investigative indicators only and do not constitute proof of impersonation."
        ),
    }


def generate_investigation_report(case_data: dict[str, Any]) -> dict[str, Any]:
    """Generate a structured investigation report distinguishing automated findings and user inputs."""
    profiles = case_data.get("profiles") or []
    evidence = case_data.get("evidence_items") or []
    platforms = sorted({p.get("platform", "other") for p in profiles})
    max_risk = max((int(p.get("risk_score", 0)) for p in profiles), default=0)
    overall_level = (
        "Critical" if max_risk >= 75 else "High" if max_risk >= 50 else "Medium" if max_risk >= 25 else "Low"
    )
    return {
        "case_id": case_data.get("id"),
        "title": case_data.get("title"),
        "status": case_data.get("status"),
        "platform_report_reference": case_data.get("platform_report_reference"),
        "platforms_involved": platforms,
        "overall_risk_score": max_risk,
        "overall_risk_level": overall_level,
        "reference_identity": {
            "display_name": case_data.get("reference_display_name"),
            "username": case_data.get("reference_username"),
            "bio": case_data.get("reference_bio"),
        },
        "profiles": profiles,
        "evidence_references": [
            {
                "filename": e.get("filename"),
                "evidence_type": e.get("evidence_type"),
                "vault_artifact_id": e.get("vault_artifact_id"),
                "sha256_hash": e.get("sha256_hash"),
                "created_at": e.get("created_at"),
            }
            for e in evidence
        ],
        "recommendations": [
            "Preserve screenshots showing profile URLs, handles, and posts before reporting.",
            "Report each profile using the official platform impersonation form.",
            "If impersonation involves financial fraud or extortion, report to 1930 or https://cybercrime.gov.in/.",
        ],
        "disclaimer": (
            "This report clearly separates user-submitted profile data, automated similarity indicators, "
            "and Vault-preserved evidence hashes."
        ),
    }
