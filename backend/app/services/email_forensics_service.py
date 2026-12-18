"""Advanced Email Forensics, Header Chain, SPF/DKIM/DMARC, Impersonation, and IOC Extraction."""

from __future__ import annotations

import email
import email.policy
import hashlib
import html
import ipaddress
import os
import re
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

from app.services.typosquat_engine import (
    PROTECTED_DOMAINS,
    levenshtein_distance,
    normalize_homoglyphs,
)

MAX_EML_BYTES = 5 * 1024 * 1024  # 5 MB

RISKY_ATTACHMENT_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".vbs", ".ps1", ".scr", ".jar",
    ".zip", ".rar", ".7z", ".docm", ".xlsm", ".pptm",
    ".js", ".wsf", ".msi", ".hta", ".vbe", ".jse", ".html", ".htm",
}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.in", "hotmail.com", "outlook.com",
    "aol.com", "protonmail.com", "proton.me", "rediffmail.com", "yandex.com",
}

URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class EmlValidationError(ValueError):
    """Raised when an uploaded .eml file fails format, size, or safety checks."""


def validate_eml_file(filename: str, raw_bytes: bytes) -> str:
    if not filename:
        raise EmlValidationError("Uploaded file must have a filename.")
    safe_name = os.path.basename(filename).strip()
    if not safe_name.lower().endswith(".eml"):
        raise EmlValidationError("Unsupported file format. Please upload a .eml email file.")
    if not raw_bytes:
        raise EmlValidationError("Uploaded .eml file is empty.")
    if len(raw_bytes) > MAX_EML_BYTES:
        raise EmlValidationError("Uploaded .eml file exceeds the 5 MB maximum size.")
    if b"\x00" in raw_bytes[:1024]:
        raise EmlValidationError("Uploaded .eml file appears to be binary rather than RFC 5322 email text.")
    return safe_name


def _domain_of_email(addr: str) -> str | None:
    if not addr or "@" not in addr:
        return None
    return addr.split("@", 1)[1].strip().lower().rstrip(">")


def _parse_received_headers(received_list: list[str]) -> list[dict[str, Any]]:
    hops: list[dict[str, Any]] = []
    for idx, raw in enumerate(received_list, start=1):
        cleaned = re.sub(r"\s+", " ", str(raw)).strip()
        from_match = re.search(r"\bfrom\s+([^\s(]+)", cleaned, re.I)
        by_match = re.search(r"\bby\s+([^\s(;]+)", cleaned, re.I)
        ips = []
        for candidate in IPV4_RE.findall(cleaned):
            try:
                ip_obj = ipaddress.ip_address(candidate)
                ips.append({"ip": str(ip_obj), "is_private": ip_obj.is_private or ip_obj.is_loopback})
            except ValueError:
                continue
        hops.append(
            {
                "hop": idx,
                "from_host": from_match.group(1) if from_match else None,
                "by_host": by_match.group(1) if by_match else None,
                "ips": ips,
                "raw": cleaned[:400],
            }
        )
    return hops


def _parse_authentication_results(auth_headers: list[str], received_spf: list[str]) -> dict[str, Any]:
    combined = " ; ".join(auth_headers + received_spf)
    lowered = combined.lower()

    def extract_mech(mech: str) -> dict[str, Any]:
        m = re.search(rf"\b{mech}\s*=\s*(pass|fail|softfail|neutral|none|temperror|permerror)\b", lowered)
        if not m:
            return {
                "status": "missing",
                "meaning": f"No {mech.upper()} result was found in Authentication-Results headers.",
            }
        status_val = m.group(1)
        meanings = {
            "pass": f"{mech.upper()} passed according to the receiving mail server header.",
            "fail": f"{mech.upper()} failed — the sending server or signature did not match the domain's policy.",
            "softfail": f"{mech.upper()} softfail — sender is not explicitly authorized.",
            "neutral": f"{mech.upper()} neutral — domain policy makes no assertion.",
            "none": f"{mech.upper()} none — no policy or signature was published.",
            "temperror": f"{mech.upper()} temporary DNS/verification error.",
            "permerror": f"{mech.upper()} permanent configuration error.",
        }
        return {"status": status_val, "meaning": meanings.get(status_val, status_val)}

    return {
        "spf": extract_mech("spf"),
        "dkim": extract_mech("dkim"),
        "dmarc": extract_mech("dmarc"),
        "raw_headers_present": bool(auth_headers or received_spf),
        "trust_note": (
            "Parsed from email headers recorded by the receiving server; "
            "header values are not independently re-verified via live DNS or cryptographic DKIM checks."
        ),
    }


def analyze_eml_bytes(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    """Parse and forensically analyze a raw .eml file without executing any embedded content."""
    safe_name = validate_eml_file(filename, raw_bytes)
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw_bytes)

    from_raw = str(msg.get("From") or "")
    from_name, from_email = parseaddr(from_raw)
    from_domain = _domain_of_email(from_email)

    return_path_raw = str(msg.get("Return-Path") or "")
    _, return_path_email = parseaddr(return_path_raw)
    return_path_domain = _domain_of_email(return_path_email)

    reply_to_raw = str(msg.get("Reply-To") or "")
    _, reply_to_email = parseaddr(reply_to_raw)
    reply_to_domain = _domain_of_email(reply_to_email)

    subject = str(msg.get("Subject") or "")
    date_raw = str(msg.get("Date") or "")
    message_id = str(msg.get("Message-ID") or "")
    to_raw = str(msg.get("To") or "")

    date_iso = None
    if date_raw:
        try:
            date_iso = parsedate_to_datetime(date_raw).isoformat()
        except (TypeError, ValueError):
            date_iso = None

    received_headers = [str(v) for v in msg.get_all("Received", [])]
    auth_headers = [str(v) for v in msg.get_all("Authentication-Results", [])]
    received_spf = [str(v) for v in msg.get_all("Received-SPF", [])]

    received_chain = _parse_received_headers(received_headers)
    auth_analysis = _parse_authentication_results(auth_headers, received_spf)

    # Extract body text & attachment metadata safely
    body_parts: list[str] = []
    attachments: list[dict[str, Any]] = []
    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get_content_disposition() or "").lower()
            ctype = str(part.get_content_type() or "").lower()
            att_name = part.get_filename()
            if att_name or disp == "attachment":
                fname = os.path.basename(str(att_name or "unnamed_attachment"))
                ext = os.path.splitext(fname.lower())[1]
                payload = part.get_payload(decode=True) or b""
                attachments.append(
                    {
                        "filename": fname,
                        "content_type": ctype,
                        "size_bytes": len(payload),
                        "suspicious": ext in RISKY_ATTACHMENT_EXTENSIONS,
                    }
                )
            elif ctype in {"text/plain", "text/html"}:
                try:
                    text = part.get_content()
                except Exception:
                    text = ""
                if isinstance(text, str):
                    if ctype == "text/html":
                        text = re.sub(r"<[^>]+>", " ", text)
                        text = html.unescape(text)
                    body_parts.append(text)
    else:
        try:
            content = msg.get_content()
            if isinstance(content, str):
                if str(msg.get_content_type() or "").lower() == "text/html":
                    content = html.unescape(re.sub(r"<[^>]+>", " ", content))
                body_parts.append(content)
        except Exception:
            pass

    body_text = "\n".join(body_parts)[:30000]

    # Header & Impersonation Findings
    findings: list[dict[str, Any]] = []
    if return_path_domain and from_domain and return_path_domain != from_domain:
        findings.append(
            {
                "id": "return_path_mismatch",
                "category": "header_forensics",
                "severity": "high",
                "weight": 25,
                "title": "From & Return-Path Domain Mismatch",
                "description": f"From domain '{from_domain}' differs from envelope Return-Path '{return_path_domain}'.",
            }
        )
    if reply_to_domain and from_domain and reply_to_domain != from_domain:
        findings.append(
            {
                "id": "reply_to_mismatch",
                "category": "header_forensics",
                "severity": "high",
                "weight": 25,
                "title": "From & Reply-To Domain Mismatch",
                "description": f"Replies are directed to '{reply_to_domain}' instead of sender domain '{from_domain}'.",
            }
        )
    if not message_id:
        findings.append(
            {
                "id": "missing_message_id",
                "category": "header_forensics",
                "severity": "low",
                "weight": 8,
                "title": "Missing Message-ID Header",
                "description": "Legitimate mail servers almost always include a Message-ID header.",
            }
        )

    for mech in ("spf", "dkim", "dmarc"):
        st = auth_analysis[mech]["status"]
        if st in {"fail", "softfail"}:
            findings.append(
                {
                    "id": f"auth_{mech}_{st}",
                    "category": "authentication",
                    "severity": "high" if st == "fail" else "medium",
                    "weight": 25 if st == "fail" else 15,
                    "title": f"{mech.upper()} Authentication {st.title()}",
                    "description": auth_analysis[mech]["meaning"],
                }
            )

    if from_domain:
        if "xn--" in from_domain or any(ord(c) > 127 for c in from_domain):
            findings.append(
                {
                    "id": "punycode_sender_domain",
                    "category": "impersonation",
                    "severity": "high",
                    "weight": 30,
                    "title": "Punycode / Unicode Sender Domain",
                    "description": f"Sender domain '{from_domain}' uses Punycode or non-ASCII characters.",
                }
            )
        dehomoglyphed = normalize_homoglyphs(from_domain.split(".")[0])
        for target in PROTECTED_DOMAINS:
            t_base = target.split(".")[0]
            dist = levenshtein_distance(dehomoglyphed, t_base)
            if (0 < dist <= 2 or t_base in dehomoglyphed) and from_domain != target:
                findings.append(
                    {
                        "id": "lookalike_sender_domain",
                        "category": "impersonation",
                        "severity": "high",
                        "weight": 35,
                        "title": "Lookalike / Brand Impersonation Domain",
                        "description": f"Sender domain '{from_domain}' closely resembles protected domain '{target}'.",
                    }
                )
                break
        if from_name and from_domain in FREE_EMAIL_DOMAINS:
            if any(b in from_name.lower() for b in ("bank", "support", "security", "sbi", "hdfc", "admin", "helpdesk")):
                findings.append(
                    {
                        "id": "display_name_freemail_spoof",
                        "category": "impersonation",
                        "severity": "high",
                        "weight": 28,
                        "title": "Display-Name Impersonation on Free Webmail",
                        "description": f"Display name '{from_name}' claims institutional authority while using '{from_domain}'.",
                    }
                )

    for att in attachments:
        if att["suspicious"]:
            findings.append(
                {
                    "id": f"risky_attachment_{att['filename']}",
                    "category": "attachments",
                    "severity": "high",
                    "weight": 30,
                    "title": "Suspicious Attachment Type",
                    "description": f"Attachment '{att['filename']}' uses a high-risk executable/script/archive extension.",
                }
            )

    # IOC Extraction (deduplicated & normalized)
    raw_urls = URL_RE.findall(body_text)
    urls = sorted({u.rstrip(".,;)") for u in raw_urls})[:25]
    domains = sorted({(urlparse(u).hostname or "").lower() for u in urls if urlparse(u).hostname})
    emails = sorted({e.lower() for e in EMAIL_RE.findall(body_text + " " + from_raw + " " + reply_to_raw)})[:20]
    ips = sorted({ip["ip"] for hop in received_chain for ip in hop["ips"]} | set(IPV4_RE.findall(body_text)))[:20]

    risk_score = min(100, sum(int(f["weight"]) for f in findings))
    if risk_score >= 65:
        risk_level = "High Risk"
    elif risk_score >= 30:
        risk_level = "Medium Risk"
    else:
        risk_level = "Low Risk"

    return {
        "filename": safe_name,
        "sha256": sha256_hash,
        "size_bytes": len(raw_bytes),
        "metadata": {
            "from_raw": from_raw,
            "from_name": from_name or None,
            "from_email": from_email or None,
            "from_domain": from_domain,
            "to": to_raw or None,
            "subject": subject,
            "date_raw": date_raw or None,
            "date_iso": date_iso,
            "message_id": message_id or None,
            "return_path": return_path_email or None,
            "reply_to": reply_to_email or None,
        },
        "header_forensics": {
            "received_hop_count": len(received_chain),
            "received_chain": received_chain,
            "note": "Routing headers reflect what mail servers recorded; originating IP/location cannot be guaranteed.",
        },
        "authentication_analysis": auth_analysis,
        "impersonation_findings": [f for f in findings if f["category"] == "impersonation"],
        "iocs": {
            "urls": urls,
            "domains": domains,
            "ips": ips,
            "emails": emails,
            "attachments": attachments,
        },
        "findings": findings,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "disclaimer": (
            "Forensic findings distinguish observed headers from heuristic indicators. "
            "Do not open extracted URLs or execute attachments."
        ),
        "recommendations": [
            "Do not click links or download attachments from unverified emails.",
            "Verify urgent banking or account alerts directly through the official website or app.",
            "Preserve the raw .eml file in the Digital Evidence Vault if reporting to 1930 / cybercrime.gov.in.",
        ],
    }
