from datetime import datetime, timezone
import hashlib
from html import escape
import re
from uuid import uuid4

PHONE_PATTERN = re.compile(r"(?:\+?91[\s\-]?)?0?[6-9]\d{4}[\s\-]?\d{5}\b")
EMAIL_PATTERN = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")
AADHAAR_LIKE_PATTERN = re.compile(r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b")

INCIDENT_CATEGORIES = {
    "sextortion": {
        "label": "Sextortion / Coerced Imagery Extortion",
        "severity": "critical",
        "statutes": [
            "POCSO Act, 2012 (Sections 11, 12, 13, 14, 15) — Sexual harassment / use of child for pornographic purposes.",
            "IT Act, 2000 (Sections 66E, 67B) — Privacy violation and material depicting children in sexually explicit acts.",
            "BNS, 2023 (Section 308) — Extortion.",
        ],
    },
    "morphed_imagery": {
        "label": "Non-Consensual Morphed / Deepfake Imagery",
        "severity": "critical",
        "statutes": [
            "IT Act, 2000 (Sections 66E, 67, 67A, 67B) — Publishing/transmitting obscene or child-exploitative material.",
            "POCSO Act, 2012 (Sections 13–15) — Storage/transmission of exploitative material involving a minor.",
            "BNS, 2023 (Section 356) — Defamation & dignity violation.",
        ],
    },
    "cyberbullying": {
        "label": "Severe Cyberbullying / Targeted Harassment",
        "severity": "high",
        "statutes": [
            "IT Act, 2000 (Section 66D / 67) — Impersonation or abusive electronic transmission.",
            "BNS, 2023 (Sections 78, 351, 356) — Stalking, criminal intimidation, and defamation.",
            "JJ Act, 2015 — Child protection & welfare provisions.",
        ],
    },
}

SUPPORT_RESOURCES = [
    {
        "name": "CHILDLINE India (24x7 Emergency)",
        "contact": "1098",
        "portal": "https://www.childlineindia.org",
        "notes": "Immediate free emergency support for minors in India.",
    },
    {
        "name": "National Cyber Crime Reporting Portal (I4C / NCRP)",
        "contact": "1930",
        "portal": "https://cybercrime.gov.in",
        "notes": "Dedicated 'Report Women/Child Related Crime' track (allows anonymous reporting).",
    },
    {
        "name": "StopNCII.org (Hash-Based Takedown)",
        "contact": "Online (Client-Side Hashing)",
        "portal": "https://stopncii.org",
        "notes": "Generates a local cryptographic hash so participating platforms block intimate imagery without uploading the file.",
    },
    {
        "name": "NCMEC Take It Down / CyberTipline",
        "contact": "Online",
        "portal": "https://takeitdown.ncmec.org",
        "notes": "Free service specifically for removing nude, partially nude, or sexually explicit images of minors (under 18).",
    },
    {
        "name": "Aarambh India / IWF Portal",
        "contact": "Online",
        "portal": "https://www.aarambhindia.org",
        "notes": "India's CSAM reporting hotline partnered with the Internet Watch Foundation.",
    },
]

IMMEDIATE_SAFETY_STEPS = [
    "DO NOT PAY any ransom/demand and DO NOT send additional photos or videos — extortion demands usually escalate.",
    "DO NOT upload, email, or store explicit media inside this tool or third-party cloud drives. Use client-side hash services (Take It Down / StopNCII.org) instead.",
    "Block the perpetrator's handle immediately and tighten privacy settings across all social accounts.",
    "Preserve non-explicit evidence only: offending profile URLs, chat handles, timestamps, demand amounts, and UPI VPAs.",
    "File a confidential report under the 'Child Related Crime' section on https://cybercrime.gov.in or call 1098 / 1930.",
]


def _redact_minor_pii(text: str, minor_name: str = "") -> tuple[str, int]:
    redacted = text or ""
    count = 0

    if minor_name.strip():
        pattern = re.compile(re.escape(minor_name.strip()), re.I)
        redacted, n = pattern.subn("[MINOR_NAME_REDACTED]", redacted)
        count += n

    redacted, n = PHONE_PATTERN.subn("[PHONE_REDACTED]", redacted)
    count += n
    redacted, n = EMAIL_PATTERN.subn("[EMAIL_REDACTED]", redacted)
    count += n
    redacted, n = AADHAAR_LIKE_PATTERN.subn("[GOV_ID_REDACTED]", redacted)
    count += n

    return redacted, count


def _hash_indicator(value: str) -> str:
    cleaned = (value or "").strip().lower()
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def _normalize_list(raw_items: list[str] | str | None) -> list[str]:
    if not raw_items:
        return []
    if isinstance(raw_items, list):
        return sorted({str(x).strip() for x in raw_items if str(x).strip()})
    return sorted({p.strip() for p in raw_items.replace(",", "\n").splitlines() if p.strip()})


def triage_child_safety_case(
    incident_category: str = "sextortion",
    platform_name: str = "",
    minor_age_group: str = "13-17",
    minor_name: str = "",
    reporter_role: str = "parent_or_guardian",
    offending_urls: list[str] | str | None = None,
    offender_handles: list[str] | str | None = None,
    demanded_amount_inr: float = 0.0,
    incident_description: str = "",
    explicit_media_present: bool = False,
) -> dict:
    cat_key = (incident_category or "sextortion").strip().lower()
    cat_meta = INCIDENT_CATEGORIES.get(cat_key, INCIDENT_CATEGORIES["sextortion"])

    urls = _normalize_list(offending_urls)
    handles = _normalize_list(offender_handles)

    if not urls and not handles and not (incident_description or "").strip():
        raise ValueError(
            "Provide at least one offending URL, perpetrator handle, or a brief non-explicit description."
        )

    redacted_summary, redaction_count = _redact_minor_pii(
        incident_description or "",
        minor_name=minor_name,
    )

    hashed_urls = [
        {"indicator_type": "url", "sha256": _hash_indicator(u)}
        for u in urls
    ]
    hashed_handles = [
        {"indicator_type": "handle", "sha256": _hash_indicator(h)}
        for h in handles
    ]

    now = datetime.now(timezone.utc)
    case_id = f"SAFE-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    i4c_draft_lines = [
        f"CONFIDENTIAL I4C / NCRP CHILD-SAFETY TAKEDOWN DRAFT — REF: {case_id}",
        f"GENERATED (UTC): {now.isoformat()}",
        f"CATEGORY: {cat_meta['label']} ({cat_meta['severity'].upper()})",
        f"REPORTER ROLE: {reporter_role.replace('_', ' ').title()}",
        f"MINOR AGE GROUP: {minor_age_group} (Direct PII Redacted — {redaction_count} token(s) scrubbed)",
        f"PLATFORM: {platform_name or 'Unspecified Platform'}",
        f"EXPLICIT / MORPHED MEDIA ALLEGED: {'YES — DO NOT ATTACH MEDIA; USE HASH TAKEDOWN' if explicit_media_present else 'No / Text Harassment Only'}",
        f"EXTORTION DEMAND: INR {max(0.0, float(demanded_amount_inr or 0)):,.2f}",
        "",
        "1. APPLICABLE LEGAL PROVISIONS (INDIA)",
        *[f"   - {s}" for s in cat_meta["statutes"]],
        "",
        "2. PRIVACY-PRESERVING HASHED INDICATORS (SHA-256 — NO RAW MEDIA STORED)",
        *([f"   - URL Hash: {h['sha256']}" for h in hashed_urls] or ["   - No URLs provided"]),
        *([f"   - Handle Hash: {h['sha256']}" for h in hashed_handles] or ["   - No handles provided"]),
        "",
        "3. REDACTED INCIDENT SUMMARY",
        f"   {redacted_summary or 'Non-explicit summary pending.'}",
        "",
        "4. IMMEDIATE SUBMISSION CHANNELS",
        "   - NCRP (Anonymous/Child Track): https://cybercrime.gov.in | Helpline: 1930",
        "   - CHILDLINE India (24x7): 1098",
        "   - Hash-Based Media Blocking: https://takeitdown.ncmec.org | https://stopncii.org",
    ]

    stopncii_draft_lines = [
        f"PLATFORM / STOPNCHII / NCMEC TAKE-IT-DOWN REQUEST — REF: {case_id}",
        f"PLATFORM: {platform_name or 'Social Media / Messaging Platform'}",
        f"CATEGORY: {cat_meta['label']}",
        "REQUEST: Expedited hash-based suppression and removal of reported content/accounts without uploading explicit media.",
        f"HASHED URL COUNT: {len(hashed_urls)} | HASHED HANDLE COUNT: {len(hashed_handles)}",
        "",
        "NEXT STEP FOR PARENT / MINOR:",
        "1. Open https://takeitdown.ncmec.org (for minors under 18) or https://stopncii.org on the device holding the image.",
        "2. Select the file locally — only a mathematical hash leaves the device; the actual image never uploads.",
        "3. Keep the generated Case Number to track platform suppression across participating services.",
    ]

    i4c_text = "\n".join(i4c_draft_lines)
    stopncii_text = "\n".join(stopncii_draft_lines)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Confidential Child-Safety Takedown Notice — {escape(case_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 900px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #ede9fe; color: #5b21b6; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  pre {{ white-space: pre-wrap; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; font-size: 12px; }}
  h2 {{ font-size: 16px; margin-top: 18px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">PRIVACY-PRESERVING • NO MEDIA STORED • PII REDACTED</span>
    <h1>Child-Safety Triage & Takedown Notice ({escape(case_id)})</h1>
    <div><strong>Category:</strong> {escape(cat_meta['label'])} • <strong>Emergency:</strong> 1098 (CHILDLINE) / 1930 (Cyber Crime)</div>
  </div>
  <h2>1. I4C / NCRP Complaint Draft</h2>
  <pre>{escape(i4c_text)}</pre>
  <h2>2. StopNCII / NCMEC Take It Down Guidance</h2>
  <pre>{escape(stopncii_text)}</pre>
</body>
</html>"""

    return {
        "case_id": case_id,
        "generated_at": now.isoformat(),
        "incident_category": cat_key,
        "category_label": cat_meta["label"],
        "severity": cat_meta["severity"],
        "privacy_attestation": {
            "media_stored": False,
            "pii_redaction_count": redaction_count,
            "indicators_hashed_sha256": True,
        },
        "redacted_summary": redacted_summary,
        "hashed_urls": hashed_urls,
        "hashed_handles": hashed_handles,
        "immediate_steps": IMMEDIATE_SAFETY_STEPS,
        "support_resources": SUPPORT_RESOURCES,
        "drafts": {
            "i4c_ncrp_draft": i4c_text,
            "stopncii_ncmec_draft": stopncii_text,
            "html": html,
        },
    }