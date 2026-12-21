"""Official Identity & Contact Authenticity Verifier and Trusted Registry Service."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from app.services.typosquat_engine import levenshtein_distance, normalize_homoglyphs

VALID_IDENTIFIER_TYPES = {"domain", "email", "phone", "upi", "organization"}
VALID_REGISTRY_STATUSES = {"verified", "expired", "disputed"}

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})$")
UPI_RE = re.compile(r"^[a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,32}$")
PHONE_DIGITS_RE = re.compile(r"[^\d+]")

_LOCK = Lock()
_REGISTRY: dict[str, dict[str, Any]] = {}
_HISTORY: list[dict[str, Any]] = []


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_authoritative_defaults() -> None:
    """Seed only authoritative India emergency/cybercrime records from official_contacts.py."""
    if _REGISTRY:
        return
    now = _now_iso()
    seeds = [
        {
            "org_id": "org-ncrp-india",
            "name": "National Cyber Crime Reporting Portal",
            "category": "government",
            "official_domains": ["cybercrime.gov.in"],
            "official_email_domains": ["cybercrime.gov.in"],
            "verified_emails": [],
            "official_phones": ["1930"],
            "verified_upi_ids": [],
            "description": "Indian Cyber Crime Coordination Centre (I4C), Ministry of Home Affairs, Government of India.",
            "sources": ["https://cybercrime.gov.in/"],
            "verification_method": "authoritative_gov_portal",
            "last_verified_at": "2026-11-07",
            "status": "verified",
            "version": 1,
            "version_history": [],
            "created_at": now,
            "updated_at": now,
        },
        {
            "org_id": "org-erss-112",
            "name": "Emergency Response Support System (112)",
            "category": "emergency",
            "official_domains": ["112.gov.in"],
            "official_email_domains": ["112.gov.in"],
            "verified_emails": [],
            "official_phones": ["112"],
            "verified_upi_ids": [],
            "description": "Pan-India emergency response helpline, Ministry of Home Affairs.",
            "sources": ["https://112.gov.in/"],
            "verification_method": "authoritative_gov_portal",
            "last_verified_at": "2026-11-07",
            "status": "verified",
            "version": 1,
            "version_history": [],
            "created_at": now,
            "updated_at": now,
        },
    ]
    for s in seeds:
        _REGISTRY[s["org_id"]] = s


_seed_authoritative_defaults()


def reset_registry_and_history() -> None:
    """Reset in-memory registry to authoritative seeds (for tests)."""
    with _LOCK:
        _REGISTRY.clear()
        _HISTORY.clear()
        _seed_authoritative_defaults()


def normalize_domain(raw: str) -> str:
    text = (raw or "").strip().lower()
    if not text:
        return ""
    if "://" in text:
        parsed = urlparse(text)
        host = parsed.hostname or ""
    else:
        host = text.split("/", 1)[0].split("?", 1)[0].split(":", 1)[0]
    host = host.strip(".").lstrip("www.")
    try:
        host = host.encode("ascii").decode("ascii")
    except UnicodeEncodeError:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            pass
    return host


def _registrable_domain(host: str) -> str:
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    if len(parts[-1]) == 2 and parts[-2] in {"co", "org", "gov", "nic", "in", "ac", "edu"} and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def normalize_phone(raw: str) -> str:
    cleaned = PHONE_DIGITS_RE.sub("", (raw or "").strip())
    if not cleaned:
        return ""
    if cleaned.startswith("+91") and len(cleaned) == 13:
        return cleaned
    if cleaned.startswith("91") and len(cleaned) == 12:
        return f"+{cleaned}"
    return cleaned


def _domain_similarity(submitted: str, reference: str) -> float:
    sa = normalize_homoglyphs(_registrable_domain(submitted).split(".")[0])
    ra = normalize_homoglyphs(_registrable_domain(reference).split(".")[0])
    if not sa or not ra:
        return 0.0
    if sa == ra:
        return 1.0
    dist = levenshtein_distance(sa, ra)
    return round(max(0.0, 1.0 - (dist / max(len(sa), len(ra), 1))), 3)


def list_registry_records(query: str = "", category: str = "", status: str = "") -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    st = (status or "").strip().lower()
    with _LOCK:
        items = []
        for rec in _REGISTRY.values():
            if cat and rec["category"].lower() != cat:
                continue
            if st and rec["status"].lower() != st:
                continue
            if q:
                hay = " ".join(
                    [
                        rec["name"],
                        " ".join(rec["official_domains"]),
                        " ".join(rec["official_email_domains"]),
                        " ".join(rec["official_phones"]),
                        " ".join(rec["verified_upi_ids"]),
                    ]
                ).lower()
                if q not in hay:
                    continue
            items.append(deepcopy(rec))
    return items


def get_registry_record(org_id: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _REGISTRY.get(org_id)
        return deepcopy(rec) if rec else None


def add_registry_record(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    name = (payload.get("name") or "").strip()
    if not name:
        raise ValueError("Organization name is required.")
    now = _now_iso()
    with _LOCK:
        for existing in _REGISTRY.values():
            if existing["name"].strip().lower() == name.lower():
                raise ValueError(f"Organization '{name}' already exists in the trusted registry.")

        org_id = f"org-{uuid4().hex[:10]}"
        record = {
            "org_id": org_id,
            "name": name,
            "category": (payload.get("category") or "general").strip().lower(),
            "official_domains": [normalize_domain(d) for d in (payload.get("official_domains") or []) if d],
            "official_email_domains": [normalize_domain(d) for d in (payload.get("official_email_domains") or []) if d],
            "verified_emails": [e.strip().lower() for e in (payload.get("verified_emails") or []) if e],
            "official_phones": [normalize_phone(p) for p in (payload.get("official_phones") or []) if p],
            "verified_upi_ids": [u.strip().lower() for u in (payload.get("verified_upi_ids") or []) if u],
            "description": (payload.get("description") or "").strip(),
            "sources": [s.strip() for s in (payload.get("sources") or []) if s],
            "verification_method": (payload.get("verification_method") or "admin_verified").strip(),
            "last_verified_at": payload.get("last_verified_at") or datetime.now(timezone.utc).date().isoformat(),
            "status": payload.get("status") if payload.get("status") in VALID_REGISTRY_STATUSES else "verified",
            "version": 1,
            "version_history": [],
            "created_at": now,
            "updated_at": now,
            "updated_by": actor,
        }
        _REGISTRY[org_id] = record
        return deepcopy(record)


def update_registry_record(org_id: str, updates: dict[str, Any], actor: str) -> dict[str, Any] | None:
    now = _now_iso()
    with _LOCK:
        rec = _REGISTRY.get(org_id)
        if not rec:
            return None
        snapshot = deepcopy(rec)
        snapshot.pop("version_history", None)
        rec["version_history"].append(snapshot)
        rec["version"] = int(rec.get("version", 1)) + 1

        for key in ("name", "category", "description", "verification_method", "last_verified_at"):
            if key in updates and updates[key] is not None:
                rec[key] = str(updates[key]).strip()
        if "status" in updates and updates["status"] in VALID_REGISTRY_STATUSES:
            rec["status"] = updates["status"]
        if "official_domains" in updates and updates["official_domains"] is not None:
            rec["official_domains"] = [normalize_domain(d) for d in updates["official_domains"] if d]
        if "official_email_domains" in updates and updates["official_email_domains"] is not None:
            rec["official_email_domains"] = [normalize_domain(d) for d in updates["official_email_domains"] if d]
        if "verified_emails" in updates and updates["verified_emails"] is not None:
            rec["verified_emails"] = [e.strip().lower() for e in updates["verified_emails"] if e]
        if "official_phones" in updates and updates["official_phones"] is not None:
            rec["official_phones"] = [normalize_phone(p) for p in updates["official_phones"] if p]
        if "verified_upi_ids" in updates and updates["verified_upi_ids"] is not None:
            rec["verified_upi_ids"] = [u.strip().lower() for u in updates["verified_upi_ids"] if u]
        if "sources" in updates and updates["sources"] is not None:
            rec["sources"] = [s.strip() for s in updates["sources"] if s]
        rec["updated_at"] = now
        rec["updated_by"] = actor
        return deepcopy(rec)


def verify_identifier(
    identifier_type: str,
    raw_value: str,
    *,
    user_subject: str | None = None,
) -> dict[str, Any]:
    """Verify a submitted domain, email, phone, UPI ID, or organization name against the trusted registry."""
    itype = (identifier_type or "").strip().lower()
    if itype not in VALID_IDENTIFIER_TYPES:
        raise ValueError(f"Unsupported identifier_type '{identifier_type}'.")

    submitted = (raw_value or "").strip()
    now = _now_iso()
    verification_id = f"idv-{uuid4().hex[:12]}"

    status = "Unverified"
    normalized = submitted
    matched_org: dict[str, Any] | None = None
    reason = "No matching authoritative record was found in the trusted registry."
    discrepancies: list[str] = []
    similarity: dict[str, Any] | None = None
    limitations = (
        "Registry matching compares submitted identifiers against authoritative records stored in KshemOS. "
        "An unverified result does not prove fraud, and a verified match does not guarantee a message or site is safe."
    )

    with _LOCK:
        records = [deepcopy(r) for r in _REGISTRY.values() if r["status"] == "verified"]

    if not submitted:
        status = "Insufficient Information"
        reason = "Submitted identifier is empty."
    elif itype == "domain":
        normalized = normalize_domain(submitted)
        if not normalized or "." not in normalized:
            status = "Insufficient Information"
            reason = "Could not extract a valid domain name from input."
        else:
            best_sim = 0.0
            best_org = None
            best_ref = None
            for rec in records:
                for off_dom in rec["official_domains"]:
                    if normalized == off_dom or normalized.endswith(f".{off_dom}"):
                        status = "Verified Match"
                        matched_org = rec
                        reason = f"Exact match with registered official domain '{off_dom}'."
                        break
                    sim = _domain_similarity(normalized, off_dom)
                    if sim > best_sim:
                        best_sim = sim
                        best_org = rec
                        best_ref = off_dom
                if status == "Verified Match":
                    break
            if status != "Verified Match" and best_sim >= 0.72 and best_org is not None:
                status = "Suspicious Similarity"
                matched_org = best_org
                reason = f"Domain '{normalized}' closely resembles official domain '{best_ref}' ({best_sim:.0%} similarity)."
                discrepancies.append(f"Submitted '{normalized}' differs from official '{best_ref}'.")
                similarity = {"score": best_sim, "reference_domain": best_ref}

    elif itype == "email":
        normalized = submitted.lower()
        match = EMAIL_RE.match(normalized)
        if not match:
            status = "Insufficient Information"
            reason = "Invalid email address syntax."
        else:
            email_dom = normalize_domain(match.group(1))
            for rec in records:
                if normalized in rec["verified_emails"] or email_dom in rec["official_email_domains"]:
                    status = "Verified Match"
                    matched_org = rec
                    reason = (
                        f"Exact match with verified email/domain for '{rec['name']}'. "
                        "Note: domain-level match does not verify mailbox ownership."
                    )
                    break
            if status != "Verified Match":
                for rec in records:
                    for off_dom in rec["official_email_domains"]:
                        sim = _domain_similarity(email_dom, off_dom)
                        if sim >= 0.72:
                            status = "Suspicious Similarity"
                            matched_org = rec
                            reason = f"Email domain '{email_dom}' resembles official domain '{off_dom}' ({sim:.0%})."
                            discrepancies.append(f"Email domain '{email_dom}' differs from '{off_dom}'.")
                            similarity = {"score": sim, "reference_domain": off_dom}
                            break
                    if matched_org:
                        break

    elif itype == "phone":
        normalized = normalize_phone(submitted)
        if len(re.sub(r"\D", "", normalized)) < 3:
            status = "Insufficient Information"
            reason = "Invalid phone number format."
        else:
            for rec in records:
                if normalized in rec["official_phones"]:
                    status = "Verified Match"
                    matched_org = rec
                    reason = f"Matches registered official phone number for '{rec['name']}'."
                    break

    elif itype == "upi":
        normalized = submitted.lower()
        if not UPI_RE.match(normalized):
            status = "Insufficient Information"
            reason = "Invalid UPI identifier format (expected handle@bank)."
        else:
            for rec in records:
                if normalized in rec["verified_upi_ids"]:
                    status = "Verified Match"
                    matched_org = rec
                    reason = f"Matches authoritative UPI identifier registered for '{rec['name']}'."
                    break

    elif itype == "organization":
        normalized = re.sub(r"\s+", " ", submitted.lower())
        best_sim = 0.0
        best_org = None
        for rec in records:
            rname = rec["name"].lower()
            if normalized == rname:
                status = "Verified Match"
                matched_org = rec
                reason = f"Exact match with registered organization '{rec['name']}'."
                break
            sim = round(
                max(0.0, 1.0 - (levenshtein_distance(normalized, rname) / max(len(normalized), len(rname), 1))),
                3,
            )
            if normalized in rname or sim > best_sim:
                if normalized in rname:
                    sim = max(sim, 0.85)
                best_sim = sim
                best_org = rec
        if status != "Verified Match" and best_sim >= 0.72 and best_org is not None:
            status = "Suspicious Similarity"
            matched_org = best_org
            reason = f"Organization name resembles '{best_org['name']}' ({best_sim:.0%} similarity)."
            similarity = {"score": best_sim, "reference_name": best_org["name"]}

    result = {
        "verification_id": verification_id,
        "submitted_identifier": submitted,
        "normalized_identifier": normalized,
        "identifier_type": itype,
        "status": status,
        "matched_organization": (
            {
                "org_id": matched_org["org_id"],
                "name": matched_org["name"],
                "category": matched_org["category"],
                "official_domains": matched_org["official_domains"],
                "official_phones": matched_org["official_phones"],
                "last_verified_at": matched_org["last_verified_at"],
                "status": matched_org["status"],
            }
            if matched_org
            else None
        ),
        "reason": reason,
        "discrepancies": discrepancies,
        "similarity": similarity,
        "sources": matched_org["sources"] if matched_org else [],
        "registry_last_updated": matched_org["updated_at"] if matched_org else None,
        "verified_at": now,
        "limitations": limitations,
    }

    with _LOCK:
        _HISTORY.insert(0, {**deepcopy(result), "user_subject": user_subject or "anonymous"})
        del _HISTORY[500:]
    return result


def get_verification_history(user_subject: str) -> dict[str, Any]:
    with _LOCK:
        items = [
            {k: v for k, v in h.items() if k != "user_subject"}
            for h in _HISTORY
            if h.get("user_subject") == user_subject
        ]
    return {
        "items": items,
        "total": len(items),
        "stats": {
            "total_requests": len(items),
            "verified_matches": sum(1 for i in items if i["status"] == "Verified Match"),
            "potential_mismatches": sum(1 for i in items if i["status"] == "Potential Mismatch"),
            "suspicious_similarities": sum(1 for i in items if i["status"] == "Suspicious Similarity"),
            "unverified": sum(1 for i in items if i["status"] == "Unverified"),
        },
    }
