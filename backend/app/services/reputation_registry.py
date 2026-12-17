from datetime import datetime, timezone
import hashlib
import re

VALID_CATEGORIES = {
    "courier",
    "customs",
    "kyc",
    "digital_arrest",
    "investment",
    "other",
}


def normalize_identifier(raw_identifier: str) -> tuple[str, str]:
    cleaned = (raw_identifier or "").strip().lower()
    if not cleaned:
        raise ValueError("Identifier cannot be empty")

    if "@" in cleaned:
        vpa = re.sub(r"\s+", "", cleaned)
        if not re.match(r"^[a-z0-9._-]{2,}@[a-z0-9.-]{2,}$", vpa):
            raise ValueError("Invalid UPI VPA format")
        return vpa, "vpa"

    digits = re.sub(r"[^\d+]", "", cleaned)
    if digits.startswith("+91") and len(digits) == 13:
        normalized_phone = digits
    elif len(digits) == 10 and digits[0] in "6789":
        normalized_phone = f"+91{digits}"
    elif digits.startswith("91") and len(digits) == 12:
        normalized_phone = f"+{digits}"
    elif len(digits) >= 7:
        normalized_phone = digits if digits.startswith("+") else f"+{digits}"
    else:
        raise ValueError("Provide a valid 10-digit mobile number or UPI VPA")

    return normalized_phone, "phone"


def hash_identifier(normalized_value: str) -> str:
    return hashlib.sha256(normalized_value.encode("utf-8")).hexdigest()


def _mask_preview(normalized_value: str, id_type: str) -> str:
    if id_type == "vpa":
        user, domain = normalized_value.split("@", 1)
        head = user[:2] if len(user) >= 2 else user[:1]
        return f"{head}***@{domain}"
    if len(normalized_value) >= 6:
        return f"{normalized_value[:4]}****{normalized_value[-2:]}"
    return "***"


def _compute_reputation(record: dict) -> dict:
    count = int(record.get("report_count", 0))
    categories = record.get("categories", {})

    if count == 0:
        score = 100
        badge = "unreported"
        risk_level = "unknown"
        summary = "No community fraud reports logged for this identifier yet."
    elif count >= 15:
        score = max(5, 25 - min(20, count - 15))
        badge = "confirmed_scam_ring"
        risk_level = "critical"
        summary = f"Flagged {count} times across active scam campaigns. Do not engage or transfer funds."
    elif count >= 5:
        score = max(26, 55 - (count - 5) * 3)
        badge = "high_risk_reported"
        risk_level = "high"
        summary = f"Multiple independent citizens ({count} reports) flagged this identifier."
    else:
        score = max(56, 80 - count * 5)
        badge = "watch_list"
        risk_level = "medium"
        summary = f"Early warning: {count} community report(s) recorded. Verify independently."

    dominant_category = None
    if categories:
        dominant_category = max(categories.items(), key=lambda kv: kv[1])[0]

    return {
        "identifier_hash": record["identifier_hash"],
        "identifier_type": record["identifier_type"],
        "masked_preview": record["masked_preview"],
        "report_count": count,
        "reputation_score": score,
        "badge": badge,
        "risk_level": risk_level,
        "dominant_category": dominant_category,
        "categories": categories,
        "last_reported_at": record.get("last_reported_at"),
        "summary": summary,
    }


def _seed_record(raw_id: str, count: int, categories: dict[str, int], last_seen: str) -> tuple[str, dict]:
    normalized, id_type = normalize_identifier(raw_id)
    digest = hash_identifier(normalized)
    return digest, {
        "identifier_hash": digest,
        "identifier_type": id_type,
        "masked_preview": _mask_preview(normalized, id_type),
        "report_count": count,
        "categories": dict(categories),
        "last_reported_at": last_seen,
    }


_SEED_ENTRIES = [
    _seed_record(
        "+919820441190",
        24,
        {"digital_arrest": 16, "customs": 8},
        "2026-12-03T18:40:00+00:00",
    ),
    _seed_record(
        "customs.refund.desk@okicici",
        19,
        {"customs": 12, "courier": 7},
        "2026-12-04T04:15:00+00:00",
    ),
    _seed_record(
        "+911408829104",
        9,
        {"kyc": 6, "digital_arrest": 3},
        "2026-12-02T11:20:00+00:00",
    ),
    _seed_record(
        "kyc.update.helpdesk@ybl",
        3,
        {"kyc": 3},
        "2026-12-01T09:05:00+00:00",
    ),
]

_REGISTRY: dict[str, dict] = {digest: rec for digest, rec in _SEED_ENTRIES}


def lookup_reputation(raw_identifier: str | None = None, identifier_hash: str | None = None) -> dict:
    if identifier_hash and identifier_hash.strip():
        digest = identifier_hash.strip().lower()
        if not re.match(r"^[0-9a-f]{64}$", digest):
            raise ValueError("Invalid SHA-256 identifier hash")
        existing = _REGISTRY.get(digest)
        if existing:
            return _compute_reputation(existing)
        return _compute_reputation(
            {
                "identifier_hash": digest,
                "identifier_type": "hashed",
                "masked_preview": f"{digest[:8]}...{digest[-6:]}",
                "report_count": 0,
                "categories": {},
                "last_reported_at": None,
            }
        )

    normalized, id_type = normalize_identifier(raw_identifier or "")
    digest = hash_identifier(normalized)
    existing = _REGISTRY.get(digest)
    if existing:
        return _compute_reputation(existing)

    return _compute_reputation(
        {
            "identifier_hash": digest,
            "identifier_type": id_type,
            "masked_preview": _mask_preview(normalized, id_type),
            "report_count": 0,
            "categories": {},
            "last_reported_at": None,
        }
    )


def submit_reputation_report(
    category: str,
    raw_identifier: str | None = None,
    identifier_hash: str | None = None,
    identifier_type: str | None = None,
) -> dict:
    cat = (category or "other").strip().lower().replace(" ", "_")
    if cat not in VALID_CATEGORIES:
        cat = "other"

    if identifier_hash and identifier_hash.strip():
        digest = identifier_hash.strip().lower()
        if not re.match(r"^[0-9a-f]{64}$", digest):
            raise ValueError("Invalid SHA-256 identifier hash")
        resolved_type = (identifier_type or "hashed").strip().lower()
        masked = f"{digest[:8]}...{digest[-6:]}"
    else:
        normalized, resolved_type = normalize_identifier(raw_identifier or "")
        digest = hash_identifier(normalized)
        masked = _mask_preview(normalized, resolved_type)

    now_iso = datetime.now(timezone.utc).isoformat()
    record = _REGISTRY.get(digest)
    if not record:
        record = {
            "identifier_hash": digest,
            "identifier_type": resolved_type,
            "masked_preview": masked,
            "report_count": 0,
            "categories": {},
            "last_reported_at": now_iso,
        }
        _REGISTRY[digest] = record

    record["report_count"] += 1
    record["categories"][cat] = record["categories"].get(cat, 0) + 1
    record["last_reported_at"] = now_iso

    return _compute_reputation(record)


def list_top_flagged(limit: int = 10) -> list[dict]:
    ranked = sorted(
        _REGISTRY.values(),
        key=lambda r: r.get("report_count", 0),
        reverse=True,
    )
    return [_compute_reputation(item) for item in ranked[: max(1, limit)]]