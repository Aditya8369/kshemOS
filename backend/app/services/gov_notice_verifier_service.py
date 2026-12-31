"""Government Notice Authenticity & Legal Obligation Verifier service."""

from __future__ import annotations

import hashlib
import os
import re
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from app.services.custody_ledger import vault_ledger
from app.services.typosquat_engine import levenshtein_distance, normalize_homoglyphs
from app.services.warrant_forensics import _extract_pdf_text_streams

MAX_NOTICE_BYTES = 10 * 1024 * 1024  # 10 MB

SUPPORTED_NOTICE_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

TRUSTED_AUTHORITIES: dict[str, dict[str, Any]] = {
    "income_tax": {
        "name": "Income Tax Department, India",
        "official_domains": ("incometax.gov.in", "incometaxindia.gov.in"),
        "source_url": "https://www.incometax.gov.in/",
    },
    "cybercrime": {
        "name": "Indian Cyber Crime Coordination Centre (I4C)",
        "official_domains": ("cybercrime.gov.in",),
        "source_url": "https://cybercrime.gov.in/",
    },
    "uidai": {
        "name": "Unique Identification Authority of India (UIDAI)",
        "official_domains": ("uidai.gov.in", "myaadhaar.uidai.gov.in"),
        "source_url": "https://uidai.gov.in/",
    },
    "rbi": {
        "name": "Reserve Bank of India (RBI)",
        "official_domains": ("rbi.org.in",),
        "source_url": "https://www.rbi.org.in/",
    },
}

FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "rediffmail.com"}

URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UPI_RE = re.compile(r"\b[a-zA-Z0-9._-]{3,}@(?:okaxis|okhdfcbank|okicici|oksbi|ybl|ibl|axl|paytm|upi)\b", re.I)
SECTION_RE = re.compile(
    r"\b(?:Section|Sec\.?)\s+\d+[A-Za-z()\-]*(?:\s+of\s+(?:the\s+)?[A-Za-z0-9\s,]+(?:Act|Code|BNS|BNSS|IPC|CrPC)(?:\s+\d{4})?)?",
    re.I,
)
DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b")
REF_RE = re.compile(r"\b(?:REF|NOTICE|CASE|DIN|F\.?No\.?)\s*[:#\-]?\s*([A-Z0-9/\-]{5,32})", re.I)

URGENCY_TERMS = ("immediately", "within 24 hours", "arrest warrant", "digital arrest", "final warning", "legal action will be taken")
PAYMENT_DEMAND_TERMS = ("transfer to", "pay immediately", "upi id", "google pay", "phonepe", "paytm", "personal account", "processing fee", "penalty fee")

_LOCK = Lock()
_RECORDS: dict[str, dict[str, Any]] = {}


def reset_notice_store() -> None:
    with _LOCK:
        _RECORDS.clear()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_notice_file(filename: str, raw_bytes: bytes) -> tuple[str, str]:
    if not filename:
        raise ValueError("Uploaded notice file must have a filename.")
    safe_name = os.path.basename(filename).strip()
    ext = os.path.splitext(safe_name.lower())[1]
    if ext not in SUPPORTED_NOTICE_TYPES:
        raise ValueError("Unsupported file format. Allowed: .pdf, .jpg, .jpeg, .png.")
    if not raw_bytes:
        raise ValueError("Uploaded notice file is empty.")
    if len(raw_bytes) > MAX_NOTICE_BYTES:
        raise ValueError("Uploaded notice exceeds the 10 MB maximum file size.")

    if ext == ".pdf" and not raw_bytes.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file signature.")
    if ext in {".jpg", ".jpeg"} and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("Invalid JPEG file signature.")
    if ext == ".png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG file signature.")

    return safe_name, SUPPORTED_NOTICE_TYPES[ext]


def _extract_text(filename: str, raw_bytes: bytes, fallback_text: str = "") -> tuple[str, str]:
    ext = os.path.splitext(filename.lower())[1]
    if fallback_text.strip():
        return fallback_text.strip()[:40000], "user_supplied_text"
    if ext == ".pdf":
        extracted = _extract_pdf_text_streams(raw_bytes).strip()
        if extracted:
            return extracted[:40000], "pdf_text_stream"
        return "", "pdf_no_readable_text"
    return "", "ocr_not_configured"


def _analyze_notice_text(text: str) -> dict[str, Any]:
    lowered = text.lower()
    urls = sorted({u.rstrip(".,;)") for u in URL_RE.findall(text)})[:20]
    emails = sorted({e.lower() for e in EMAIL_RE.findall(text)})[:20]
    upis = sorted({u.lower() for u in UPI_RE.findall(text)})[:10]
    refs = sorted({m.group(1) for m in REF_RE.finditer(text)})[:10]
    dates = sorted(set(DATE_RE.findall(text)))[:15]
    sections = sorted({re.sub(r"\s+", " ", m.group(0)).strip() for m in SECTION_RE.finditer(text)})[:15]

    findings: list[dict[str, Any]] = []

    # 1. Authority & domain checks
    authority_matches: list[dict[str, Any]] = []
    for auth_id, auth in TRUSTED_AUTHORITIES.items():
        for dom in auth["official_domains"]:
            for u in urls:
                host = (urlparse(u).hostname or "").lower().lstrip("www.")
                if host == dom or host.endswith(f".{dom}"):
                    authority_matches.append({"authority": auth["name"], "domain": host, "status": "official_match", "source_url": auth["source_url"]})
                elif host:
                    dist = levenshtein_distance(normalize_homoglyphs(host.split(".")[0]), dom.split(".")[0])
                    if 0 < dist <= 2:
                        findings.append(
                            {
                                "id": f"lookalike_url_{host}",
                                "indicator": "Lookalike Government Domain",
                                "severity": "high",
                                "weight": 35,
                                "evidence": u,
                                "verification_status": "heuristic_warning",
                                "explanation": f"URL host '{host}' closely resembles official domain '{dom}'.",
                                "source": auth["source_url"],
                            }
                        )

    # 2. Free webmail in notice
    free_emails = [e for e in emails if e.split("@", 1)[1] in FREE_EMAIL_DOMAINS]
    if free_emails:
        findings.append(
            {
                "id": "free_email_authority",
                "indicator": "Unofficial Free Email Address",
                "severity": "high",
                "weight": 28,
                "evidence": ", ".join(free_emails[:3]),
                "verification_status": "heuristic_warning",
                "explanation": "Official government notices typically originate from .gov.in or .nic.in domains, not free webmail.",
            }
        )

    # 3. Personal UPI / unofficial payment demands
    if upis or any(term in lowered for term in PAYMENT_DEMAND_TERMS):
        evidence = ", ".join(upis[:3]) if upis else "Payment instruction phrase detected"
        findings.append(
            {
                "id": "unofficial_payment_demand",
                "indicator": "Suspicious Payment / UPI Demand",
                "severity": "high",
                "weight": 35,
                "evidence": evidence,
                "verification_status": "heuristic_warning",
                "explanation": "Government authorities do not demand penalties or fees via personal UPI handles or informal transfers.",
            }
        )

    # 4. Coercive / urgency language
    urg_hits = [t for t in URGENCY_TERMS if t in lowered]
    if urg_hits:
        findings.append(
            {
                "id": "coercive_urgency_language",
                "indicator": "Unusual Urgency or Coercive Language",
                "severity": "medium",
                "weight": 20,
                "evidence": ", ".join(urg_hits[:3]),
                "verification_status": "heuristic_warning",
                "explanation": "High-pressure threats or immediate arrest warnings are common in fake legal notice scams.",
            }
        )

    # Single-indicator guard: do not classify as High/Critical from a single indicator alone
    raw_score = sum(int(f["weight"]) for f in findings)
    if len(findings) == 1:
        risk_score = min(49, raw_score)
    else:
        risk_score = min(100, raw_score)

    risk_level = (
        "Critical" if risk_score >= 75 else "High" if risk_score >= 50 else "Medium" if risk_score >= 25 else "Low"
    )

    legal_references = [
        {
            "reference": sec,
            "verification_status": "unverified",
            "note": "Extracted from notice text; not independently verified against a live statutory database.",
        }
        for sec in sections
    ]

    obligations: list[dict[str, Any]] = []
    if dates:
        obligations.append(
            {
                "id": f"obl-{uuid4().hex[:8]}",
                "title": "Verify stated response deadline",
                "deadline": dates[0],
                "status": "pending",
                "source_status": "extracted_from_notice",
            }
        )
    if upis or "pay" in lowered or "penalty" in lowered:
        obligations.append(
            {
                "id": f"obl-{uuid4().hex[:8]}",
                "title": "Verify payment obligation via official government portal before paying",
                "deadline": None,
                "status": "pending",
                "source_status": "extracted_from_notice",
            }
        )
    if refs:
        obligations.append(
            {
                "id": f"obl-{uuid4().hex[:8]}",
                "title": f"Cross-check reference number '{refs[0]}' on the issuing department's official portal",
                "deadline": None,
                "status": "pending",
                "source_status": "extracted_from_notice",
            }
        )

    return {
        "extracted": {
            "reference_numbers": refs,
            "dates": dates,
            "urls": urls,
            "emails": emails,
            "upi_ids": upis,
        },
        "authority_verification": authority_matches,
        "findings": findings,
        "legal_references": legal_references,
        "obligations": obligations,
        "risk_score": risk_score,
        "risk_level": risk_level,
    }


def analyze_government_notice(
    user_subject: str,
    *,
    filename: str,
    raw_bytes: bytes,
    notice_text: str = "",
) -> dict[str, Any]:
    safe_name, mime_type = validate_notice_file(filename, raw_bytes)
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    vault_res = vault_ledger.intake_artifact(filename=safe_name, content=raw_bytes, actor=user_subject)

    text, extraction_method = _extract_text(safe_name, raw_bytes, notice_text)
    analysis = _analyze_notice_text(text)

    notice_id = f"gnot-{uuid4().hex[:12]}"
    now = _now_iso()
    record = {
        "notice_id": notice_id,
        "user_subject": user_subject,
        "filename": safe_name,
        "mime_type": mime_type,
        "size_bytes": len(raw_bytes),
        "sha256": sha256_hash,
        "vault_artifact_id": vault_res["artifact_id"],
        "extraction_method": extraction_method,
        **analysis,
        "disclaimer": (
            "Automated analysis does not conclusively prove authenticity or fraud, and does not constitute legal advice. "
            "Always verify notices directly on official .gov.in portals."
        ),
        "analyzed_at": now,
    }
    with _LOCK:
        _RECORDS[notice_id] = record
    return _strip_owner(record)


def _strip_owner(rec: dict[str, Any]) -> dict[str, Any]:
    copy = deepcopy(rec)
    copy.pop("user_subject", None)
    return copy


def list_notice_history(user_subject: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [_strip_owner(r) for r in _RECORDS.values() if r["user_subject"] == user_subject]
    items.sort(key=lambda x: x["analyzed_at"], reverse=True)
    return items


def get_notice_record(notice_id: str, user_subject: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(notice_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        return _strip_owner(rec)


def update_obligation_status(
    notice_id: str,
    obligation_id: str,
    user_subject: str,
    status: str,
) -> dict[str, Any] | None:
    if status not in {"pending", "in_progress", "completed", "disputed"}:
        raise ValueError(f"Unsupported obligation status '{status}'.")
    with _LOCK:
        rec = _RECORDS.get(notice_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        target = next((o for o in rec["obligations"] if o["id"] == obligation_id), None)
        if not target:
            raise KeyError(obligation_id)
        target["status"] = status
        return _strip_owner(rec)


def delete_notice_record(notice_id: str, user_subject: str) -> bool:
    with _LOCK:
        rec = _RECORDS.get(notice_id)
        if not rec or rec["user_subject"] != user_subject:
            return False
        _RECORDS.pop(notice_id, None)
        return True
