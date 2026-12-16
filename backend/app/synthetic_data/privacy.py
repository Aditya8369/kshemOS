from __future__ import annotations

import json
import os
import re
from pathlib import Path


DISALLOWED_PATTERNS = [
    ("non-reserved email", re.compile(r"[A-Z0-9._%+-]+@(?!example\\.invalid\\b)[A-Z0-9.-]+\\.[A-Z]{2,}", re.I)),
    ("Aadhaar-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){11}\\d(?!\\d)")),
    ("payment-card-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){12,18}\\d(?!\\d)")),
    ("secret/token assignment", re.compile(r"(?i)(api[_-]?key|secret|password|access[_-]?token)\\s*[:=]\\s*[^\\s,;]+")),
    ("Indian PAN-like identifier", re.compile(r"(?i)\\b[A-Z]{5}[0-9]{4}[A-Z]\\b")),
    ("Indian mobile number", re.compile(r"(?<!\\d)(?:\\+91[- ]?)?[6-9]\\d{9}(?!\\d)")),
]


def _walk(value, location="$", found=None):
    found = found if found is not None else []
    if isinstance(value, dict):
        for key, item in value.items():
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
    for path in root.rglob("*.json"):
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"Invalid JSON fixture: {path}") from exc
        validate_dataset(payload, blocked)
