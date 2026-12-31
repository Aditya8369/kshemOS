"""Calibrated browser extension manifest permission risk scorer and static script indicator check.

Does not execute any extension script code. Performs static parsing and deterministic
pattern analysis only.
"""

from __future__ import annotations

import re
from typing import Any

# Permission -> (weight, severity, reason)
PERMISSION_WEIGHTS: dict[str, tuple[int, str, str]] = {
    "<all_urls>": (28, "critical", "Grants access to read and modify data on all websites."),
    "*://*/*": (26, "critical", "Wildcard host permission matches all HTTP and HTTPS origins."),
    "http://*/*": (20, "high", "Wildcard host permission matches all HTTP origins."),
    "https://*/*": (20, "high", "Wildcard host permission matches all HTTPS origins."),
    "debugger": (30, "critical", "Attaches Chrome DevTools protocol and can inspect all tab traffic and DOM."),
    "webrequestblocking": (24, "critical", "Can intercept, redirect, or mutate network requests synchronously."),
    "webrequest": (16, "high", "Can observe network requests across permitted origins."),
    "clipboardread": (20, "high", "Can silently read clipboard contents such as passwords, OTPs, or crypto addresses."),
    "clipboardwrite": (8, "medium", "Can modify clipboard contents (potential address-swap risk)."),
    "cookies": (18, "high", "Can read or modify session cookies across permitted origins."),
    "proxy": (18, "high", "Can reroute browser traffic through an arbitrary proxy."),
    "nativemessaging": (20, "high", "Can communicate with native executables outside the browser sandbox."),
    "management": (14, "high", "Can inspect, enable, disable, or uninstall other extensions."),
    "history": (12, "medium", "Can read the user's full browsing history."),
    "tabs": (10, "medium", "Can view URLs and titles of open tabs."),
    "downloads": (10, "medium", "Can initiate and manage browser downloads."),
    "notifications": (4, "low", "Can display desktop notifications."),
    "storage": (2, "low", "Stores extension-local preferences or state."),
    "activetab": (2, "low", "Grants temporary access only to the currently active tab on user gesture."),
    "alarms": (1, "low", "Schedules periodic extension tasks."),
    "contextmenus": (1, "low", "Adds entries to the browser right-click menu."),
}

KNOWN_BENIGN_PERMISSIONS = {"storage", "activetab", "alarms", "contextmenus", "scripting", "declarativeNetRequest".lower()}

# (required_perm_group_a, required_perm_group_b, bonus_weight, label, detail)
DANGEROUS_COMBINATIONS: list[tuple[set[str], set[str], int, str, str]] = [
    (
        {"<all_urls>", "*://*/*", "https://*/*"},
        {"clipboardread"},
        18,
        "all_hosts_plus_clipboard_read",
        "Wildcard host access combined with clipboardRead enables cross-site OTP/credential harvesting.",
    ),
    (
        {"<all_urls>", "*://*/*", "https://*/*"},
        {"webrequestblocking"},
        16,
        "all_hosts_plus_blocking_webrequest",
        "Wildcard host access with webRequestBlocking enables transparent traffic tampering or hijacking.",
    ),
    (
        {"<all_urls>", "*://*/*", "https://*/*"},
        {"cookies"},
        15,
        "all_hosts_plus_cookies",
        "Wildcard host access with cookies allows full session-token exfiltration.",
    ),
]

SCRIPT_INDICATOR_PATTERNS: list[tuple[str, re.Pattern[str], int, str, str]] = [
    (
        "dynamic_eval",
        re.compile(r"\b(eval\s*\(|new\s+Function\s*\()", re.IGNORECASE),
        20,
        "high",
        "Dynamic code evaluation detected (eval / new Function).",
    ),
    (
        "obfuscated_encoding",
        re.compile(r"\b(atob\s*\(|String\.fromCharCode\s*\()", re.IGNORECASE),
        12,
        "medium",
        "Common string-obfuscation helper detected (atob / fromCharCode).",
    ),
    (
        "hex_escape_blob",
        re.compile(r"(?:\\x[0-9a-fA-F]{2}){6,}"),
        15,
        "high",
        "Long hexadecimal escape sequence suggests obfuscated script payload.",
    ),
    (
        "cookie_access",
        re.compile(r"\bdocument\.cookie\b", re.IGNORECASE),
        16,
        "high",
        "Direct document.cookie access indicator.",
    ),
    (
        "credential_field_scraping",
        re.compile(r"input\[type=['\"]?password['\"]?\]|type\s*===?\s*['\"]password['\"]", re.IGNORECASE),
        18,
        "high",
        "Password input selector indicator in content script.",
    ),
    (
        "clipboard_exfil_indicator",
        re.compile(r"navigator\.clipboard\.readText\s*\(", re.IGNORECASE),
        14,
        "high",
        "Programmatic clipboard readText call indicator.",
    ),
    (
        "keylogger_exfil_combo",
        re.compile(r"(addEventListener\s*\(\s*['\"]key(?:down|press|up)['\"]|onkeydown)[\s\S]{0,180}(fetch\s*\(|XMLHttpRequest)", re.IGNORECASE),
        22,
        "critical",
        "Keyboard listener paired with outbound network request indicator.",
    ),
]


def _normalize_perm(perm: str) -> str:
    return perm.strip().lower()


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.strip()
        if not key or key.lower() in seen:
            continue
        seen.add(key.lower())
        result.append(key)
    return result


def score_extension_manifest(
    manifest: dict[str, Any],
    script_snippets: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate a browser extension manifest and optional static script snippets."""
    if not isinstance(manifest, dict):
        raise ValueError("Manifest payload must be a JSON object.")

    malformed_fields: list[str] = []
    name = str(manifest.get("name") or "").strip()
    if not name:
        malformed_fields.append("name")

    manifest_version = manifest.get("manifest_version")
    if manifest_version not in (2, 3):
        malformed_fields.append("manifest_version")

    raw_perms = manifest.get("permissions", [])
    raw_host_perms = manifest.get("host_permissions", [])
    raw_optional_perms = manifest.get("optional_permissions", [])

    if not isinstance(raw_perms, list):
        malformed_fields.append("permissions")
        raw_perms = []
    if not isinstance(raw_host_perms, list):
        malformed_fields.append("host_permissions")
        raw_host_perms = []
    if not isinstance(raw_optional_perms, list):
        malformed_fields.append("optional_permissions")
        raw_optional_perms = []

    combined_perms = _dedupe_preserve_order(
        [p for p in (*raw_perms, *raw_host_perms) if isinstance(p, str)]
    )
    norm_perms = {_normalize_perm(p) for p in combined_perms}

    deductions: list[dict[str, Any]] = []
    unknown_permissions: list[str] = []
    score = 0

    for perm in combined_perms:
        key = _normalize_perm(perm)
        if key in PERMISSION_WEIGHTS:
            weight, severity, reason = PERMISSION_WEIGHTS[key]
            score += weight
            deductions.append(
                {
                    "permission": perm,
                    "weight": weight,
                    "severity": severity,
                    "reason": reason,
                }
            )
        elif key not in KNOWN_BENIGN_PERMISSIONS:
            unknown_permissions.append(perm)

    combination_flags: list[dict[str, Any]] = []
    for group_a, group_b, bonus, combo_id, detail in DANGEROUS_COMBINATIONS:
        if (norm_perms & group_a) and (norm_perms & group_b):
            score += bonus
            combination_flags.append(
                {
                    "id": combo_id,
                    "weight": bonus,
                    "severity": "critical",
                    "detail": detail,
                }
            )

    content_scripts = manifest.get("content_scripts", [])
    if not isinstance(content_scripts, list):
        malformed_fields.append("content_scripts")
        content_scripts = []

    broad_script_injection = False
    for entry in content_scripts:
        if not isinstance(entry, dict):
            malformed_fields.append("content_scripts_entry")
            continue
        matches = entry.get("matches", [])
        if isinstance(matches, list) and any(
            isinstance(m, str) and _normalize_perm(m) in {"<all_urls>", "*://*/*", "http://*/*", "https://*/*"}
            for m in matches
        ):
            broad_script_injection = True
            if entry.get("run_at") == "document_start":
                score += 10
                combination_flags.append(
                    {
                        "id": "document_start_all_urls",
                        "weight": 10,
                        "severity": "high",
                        "detail": "Content script injects on all URLs at document_start before page scripts load.",
                    }
                )

    script_findings: list[dict[str, Any]] = []
    snippets = script_snippets or []
    for idx, snippet in enumerate(snippets):
        if not isinstance(snippet, str) or not snippet.strip():
            continue
        for rule_id, pattern, weight, severity, detail in SCRIPT_INDICATOR_PATTERNS:
            if pattern.search(snippet):
                score += weight
                script_findings.append(
                    {
                        "snippet_index": idx,
                        "rule_id": rule_id,
                        "weight": weight,
                        "severity": severity,
                        "detail": detail,
                    }
                )

    final_score = min(100, score)
    if final_score >= 75:
        risk_band = "critical"
    elif final_score >= 50:
        risk_band = "high"
    elif final_score >= 25:
        risk_band = "medium"
    else:
        risk_band = "low"

    has_critical_script = any(f["severity"] == "critical" for f in script_findings)
    block_recommended = final_score >= 70 or (has_critical_script and broad_script_injection)

    return {
        "name": name or "Unknown",
        "manifest_version": manifest_version,
        "risk_score": final_score,
        "risk_band": risk_band,
        "block_recommended": block_recommended,
        "broad_script_injection": broad_script_injection,
        "deductions": deductions,
        "combination_flags": combination_flags,
        "script_findings": script_findings,
        "unknown_permissions": unknown_permissions,
        "malformed_fields": _dedupe_preserve_order(malformed_fields),
        "assessment_note": (
            "Permission weights and static script patterns are risk indicators only; "
            "requesting a permission alone does not prove an extension is malicious."
        ),
    }
