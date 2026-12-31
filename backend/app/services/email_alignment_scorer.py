"""Deterministic email header forensics: SPF/DKIM/DMARC alignment & spoof risk scorer."""

from __future__ import annotations

from email.parser import HeaderParser
from email.utils import parseaddr
import re
from typing import Any

_VERDICT_RE = re.compile(r"\b(spf|dkim|dmarc)=(pass|fail|softfail|neutral|none|temperror|permerror)\b", re.I)


def _extract_domain(addr_header: str) -> str:
    _, email_addr = parseaddr(addr_header or "")
    if "@" not in email_addr:
        return ""
    return email_addr.rsplit("@", 1)[1].strip().lower().rstrip(">")


def _registrable_domain(domain: str) -> str:
    parts = [p for p in domain.split(".") if p]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return domain


def score_email_alignment(raw_headers: str) -> dict[str, Any]:
    """Parse raw email headers and score SPF/DKIM/DMARC and From/Return-Path alignment."""
    text = (raw_headers or "").strip()
    if not text:
        raise ValueError("raw_headers is required")

    msg = HeaderParser().parsestr(text)
    from_header = str(msg.get("From") or "")
    return_path = str(msg.get("Return-Path") or "")
    reply_to = str(msg.get("Reply-To") or "")
    auth_results = " ".join(str(v) for v in msg.get_all("Authentication-Results", []))
    received_hops = len(msg.get_all("Received", []))

    from_domain = _extract_domain(from_header)
    return_domain = _extract_domain(return_path)
    reply_domain = _extract_domain(reply_to)

    verdicts: dict[str, str] = {"spf": "missing", "dkim": "missing", "dmarc": "missing"}
    for key, val in _VERDICT_RE.findall(auth_results):
        verdicts[key.lower()] = val.lower()

    score = 0
    flags: list[str] = []

    if verdicts["spf"] in {"fail", "softfail", "permerror"}:
        score += 25
        flags.append(f"spf_{verdicts['spf']}")
    if verdicts["dkim"] in {"fail", "permerror"}:
        score += 25
        flags.append(f"dkim_{verdicts['dkim']}")
    if verdicts["dmarc"] in {"fail", "permerror"}:
        score += 30
        flags.append(f"dmarc_{verdicts['dmarc']}")

    from_return_aligned = True
    if from_domain and return_domain:
        from_return_aligned = _registrable_domain(from_domain) == _registrable_domain(return_domain)
        if not from_return_aligned:
            score += 25
            flags.append("from_return_path_mismatch")

    from_reply_aligned = True
    if from_domain and reply_domain:
        from_reply_aligned = _registrable_domain(from_domain) == _registrable_domain(reply_domain)
        if not from_reply_aligned:
            score += 15
            flags.append("from_reply_to_mismatch")

    display_name, _ = parseaddr(from_header)
    if display_name and "@" in display_name:
        disp_domain = _extract_domain(display_name)
        if disp_domain and from_domain and _registrable_domain(disp_domain) != _registrable_domain(from_domain):
            score += 20
            flags.append("display_name_domain_mismatch")

    spoof_score = min(100, score)
    severity = "critical" if spoof_score >= 70 else "high" if spoof_score >= 45 else "medium" if spoof_score >= 25 else "low"

    return {
        "spoof_score": spoof_score,
        "severity": severity,
        "verdicts": verdicts,
        "alignment": {
            "from_domain": from_domain,
            "return_path_domain": return_domain,
            "reply_to_domain": reply_domain,
            "from_return_aligned": from_return_aligned,
            "from_reply_aligned": from_reply_aligned,
        },
        "received_hop_count": received_hops,
        "flags": sorted(set(flags)),
        "uncertainty_note": "Authentication headers are untrusted unless verified by your receiving MTA.",
    }
