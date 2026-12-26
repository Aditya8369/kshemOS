import re

# Ordered from most specific to most general to prevent partial overlaps
PII_PATTERNS = [
    (
        "AADHAAR",
        re.compile(r"\b[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}\b"),
    ),
    (
        "PAN",
        re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    ),
    (
        "IFSC",
        re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    ),
    (
        "EMAIL",
        re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b"),
    ),
    (
        "UPI_VPA",
        re.compile(r"\b[a-zA-Z0-9._\-]{2,256}@[a-zA-Z][a-zA-Z0-9.\-]{1,64}\b"),
    ),
    (
        "PHONE",
        re.compile(r"(?:\+91[\s\-]?|0)?\b[6-9]\d{4}[\s\-]?\d{5}\b"),
    ),
    (
        "ACCOUNT",
        re.compile(r"\b\d{9,18}\b"),
    ),
]

DEFAULT_CATEGORIES = [
    "AADHAAR",
    "PAN",
    "IFSC",
    "EMAIL",
    "UPI_VPA",
    "PHONE",
    "ACCOUNT",
]


def redact_pii_text(
    raw_text: str,
    enabled_categories: list[str] | None = None,
) -> dict:
    text = raw_text or ""
    if not text.strip():
        raise ValueError("Provide text to redact.")

    active = {
        cat.strip().upper()
        for cat in (enabled_categories if enabled_categories is not None else DEFAULT_CATEGORIES)
    }

    counters: dict[str, int] = {}
    value_to_token: dict[tuple[str, str], str] = {}
    token_map: dict[str, str] = {}
    redacted_text = text

    for category, pattern in PII_PATTERNS:
        if category not in active:
            continue

        def _replace(match: re.Match, cat: str = category) -> str:
            raw_val = match.group(0)
            # Avoid double-matching already inserted placeholder tokens
            if raw_val.startswith("[") and raw_val.endswith("]"):
                return raw_val
            # Avoid misclassifying plain email domains as UPI VPAs
            if cat == "UPI_VPA" and "." in raw_val.split("@", 1)[1]:
                return raw_val

            norm_key = (cat, re.sub(r"\s+", " ", raw_val).strip().lower())
            if norm_key in value_to_token:
                return value_to_token[norm_key]

            counters[cat] = counters.get(cat, 0) + 1
            token = f"[{cat}_{counters[cat]}]"
            value_to_token[norm_key] = token
            token_map[token] = raw_val
            return token

        redacted_text = pattern.sub(_replace, redacted_text)

    summary = {cat: count for cat, count in counters.items()}
    return {
        "redacted_text": redacted_text,
        "token_map": token_map,
        "counts_by_category": summary,
        "total_redactions": sum(summary.values()),
        "enabled_categories": sorted(active),
    }


def restore_pii_text(redacted_text: str, token_map: dict[str, str]) -> dict:
    if not (redacted_text or "").strip():
        raise ValueError("Provide redacted text to restore.")

    restored = redacted_text
    restored_count = 0
    for token, original_val in (token_map or {}).items():
        if token in restored:
            restored = restored.replace(token, original_val)
            restored_count += 1

    return {
        "restored_text": restored,
        "tokens_restored": restored_count,
    }