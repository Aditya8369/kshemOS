from __future__ import annotations

import json
import os
import re
from pathlib import Path


DISALLOWED_PATTERNS = [
    ("non-reserved email", re.compile(r"[A-Z0-9._%+-]+@(?!example\\.invalid\\b)[A-Z0-9.-]+\\.[A-Z]{2,}", re.I)),
    ("Aadhaar-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){11}\\d(?!\\d)")),
    ("bank-account-like identifier", re.compile(r"(?<!\\d)\\d{9,18}(?!\\d)")),
    ("payment-card-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){12,18}\\d(?!\\d)")),
    ("secret/token assignment", re.compile(r"(?i)(api[_-]?key|secret|password|access[_-]?token|refresh[_-]?token|authorization)\\s*[:=]\\s*[^\\s,;]+")),
    ("Indian PAN-like identifier", re.compile(r"(?i)\\b[A-Z]{5}[0-9]{4}[A-Z]\\b")),
    ("Indian mobile number", re.compile(r"(?<!\\d)(?:\\+91[- ]?)?[6-9]\\d{9}(?!\\d)")),
    ("international phone number", re.compile(r"(?<![A-Z0-9])\\+\\d{8,15}(?!\\d)", re.I)),
    ("UPI handle", re.compile(r"(?i)\\b[A-Z0-9._-]{2,}@(okaxis|oksbi|ybl|ibl|paytm|upi|axl|sbi|hdfcbank|icici|apl|kotak)\\b")),
    ("IFSC-like identifier", re.compile(r"(?i)\\b[A-Z]{4}0[A-Z0-9]{6}\\b")),
]

SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)(password|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|authorization|private[_-]?key)"
)
HASH_FIELD_NAMES = {
    "checksum", "sha256_hash", "sha256_fingerprint", "digest_value",
    "integrity_hash", "entry_hash", "event_hash", "master_sha256",
}
SCANNABLE_TEXT_SUFFIXES = {
    ".json", ".jsonl", ".csv", ".txt", ".md", ".yaml", ".yml", ".toml", ".ini",
    ".py", ".js", ".jsx", ".ts", ".tsx", ".env",
}


def _walk(value, location="$", found=None):
    found = found if found is not None else []
    if isinstance(value, dict):
        for key, item in value.items():
            if SENSITIVE_KEY_PATTERN.search(str(key)):
                found.append(f"{location}.{key}: disallowed sensitive field name")
            if (
                str(key).lower() in HASH_FIELD_NAMES
                and isinstance(item, str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", item)
            ):
                continue
            _walk(item, f"{location}.{key}", found)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _walk(item, f"{location}[{index}]", found)
    elif isinstance(value, str):
        for label, pattern in DISALLOWED_PATTERNS:
            if pattern.search(value):
                found.append(f"{location}: disallowed {label} pattern")
    return found


def validate_dataset(dataset: dict, production_identifiers: set[str] | None = None) -> None:
    if not isinstance(dataset, dict):
        raise ValueError("Dataset must be an object")
    errors = _walk(dataset)
    serialized = json.dumps(dataset, sort_keys=True)
    for identifier in production_identifiers or set():
        if identifier and identifier in serialized:
            errors.append("Dataset contains a blocked production identifier")
    for citizen in dataset.get("citizens", []):
        if not citizen.get("email", "").endswith("@example.invalid"):
            errors.append("Citizen email must use the reserved example.invalid domain")
        if not re.fullmatch(r"TEST-PHONE-\\d{5}", citizen.get("phone", "")):
            errors.append("Citizen phone must be a non-dialable TEST-PHONE identifier")
    if errors:
        raise ValueError("Synthetic-data privacy validation failed: " + "; ".join(errors))


def validate_fixture_tree(root: Path) -> None:
    root = root.resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Fixture directory does not exist: {root}")
    blocked = set(filter(None, os.getenv("KSHEMOS_SYNTHETIC_BLOCKLIST", "").splitlines()))
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SCANNABLE_TEXT_SUFFIXES:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Fixture file is not UTF-8 text: {path}") from exc
        if path.suffix.lower() == ".json":
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON fixture: {path}") from exc
            validate_dataset(payload, blocked)
        else:
            errors = _walk(raw)
            for identifier in blocked:
                if identifier and identifier in raw:
                    errors.append("Fixture contains a blocked production identifier")
            if errors:
                raise ValueError(f"Unsafe fixture content in {path}: " + "; ".join(errors))
