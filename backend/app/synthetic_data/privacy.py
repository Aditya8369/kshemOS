from __future__ import annotations

import json
import os
import re
from pathlib import Path


DISALLOWED_PATTERNS = [
    ("email", re.compile(r"[A-Z0-9._%+-]+@(?!example\\.invalid\\b)[A-Z0-9.-]+\\.[A-Z]{2,}", re.I)),
    ("aadhaar-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){11}\\d(?!\\d)")),
    ("payment-card-like identifier", re.compile(r"(?<!\\d)(?:\\d[ -]?){12,18}\\d(?!\\d)")),
    ("secret/token", re.compile(r"(?i)(api[_-]?key|secret|password|access[_-]?token)\\s*[:=]\\s*[^\\s,;]+")),
    ("Indian PAN-like identifier", re.compile(r"(?i)\\b[A-Z]{5}[0-9]{4}[A-Z]\\b")),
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
        if not ("@example.invalid" in value or value.startswith("+1-202-555-01")):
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
        if not re.fullmatch(r"\\+1-202-555-01\\d{2}", citizen.get("phone", "")):
            errors.append("Citizen phone must use the reserved 202-555-0100..0199 range")
    if errors:
        raise ValueError("Synthetic-data privacy validation failed: " + "; ".join(errors))


def validate_fixture_tree(root: Path) -> None:
    root = root.resolve()
    blocked = set(filter(None, os.getenv("KSHEMOS_SYNTHETIC_BLOCKLIST", "").splitlines()))
    for path in root.rglob("*.json"):
        if path.is_file():
            try:
                validate_dataset(json.loads(path.read_text(encoding="utf-8")), blocked)
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Manifests and unrelated JSON are not datasets; the scanner below still checks their text.
                text = path.read_text(encoding="utf-8", errors="replace")
                if _walk(text):
                    raise ValueError(f"Unsafe fixture content in {path}")
