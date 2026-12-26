from email.utils import parseaddr
import re

EMAIL_ADDRESS_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})")
AUTH_RESULT_PATTERN = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|neutral|none|temperror|permerror|bestguesspass)\b", re.I)
RECEIVED_FROM_PATTERN = re.compile(r"from\s+([^\s]+).*?by\s+([^\s]+)", re.I | re.S)
IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

OFFICIAL_GOV_AND_BANK_DOMAINS = {
    "gov.in",
    "nic.in",
    "rbi.org.in",
    "sbi.co.in",
    "hdfcbank.com",
    "icicibank.com",
    "axisbank.com",
    "incometax.gov.in",
    "cybercrime.gov.in",
    "uidai.gov.in",
    "epfindia.gov.in",
    "parivahan.gov.in",
}

FREEMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
    "protonmail.com",
    "rediffmail.com",
    "zoho.com",
    "mail.com",
}

AUTHORITY_DISPLAY_KEYWORDS = {
    "cbi",
    "police",
    "customs",
    "enforcement directorate",
    "income tax",
    "rbi",
    "reserve bank",
    "supreme court",
    "high court",
    "cyber cell",
    "narcotics",
    "ministry",
    "trai",
}


def _unfold_headers(raw_text: str) -> dict[str, list[str]]:
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    header_block = text.split("\n\n", 1)[0]
    unfolded_lines: list[str] = []

    for line in header_block.split("\n"):
        if not line.strip():
            continue
        if line[0] in (" ", "\t") and unfolded_lines:
            unfolded_lines[-1] += " " + line.strip()
        else:
            unfolded_lines.append(line.strip())

    parsed: dict[str, list[str]] = {}
    for line in unfolded_lines:
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        norm_key = key.strip().lower()
        parsed.setdefault(norm_key, []).append(val.strip())
    return parsed


def _extract_domain(header_value: str) -> tuple[str, str]:
    display_name, addr = parseaddr(header_value or "")
    if "@" not in addr:
        match = EMAIL_ADDRESS_PATTERN.search(header_value or "")
        if match:
            addr = match.group(0)
            domain = match.group(1).lower()
            return display_name.strip(), domain
        return display_name.strip(), ""
    return display_name.strip(), addr.split("@", 1)[1].strip().lower()


def _parse_received_hops(received_values: list[str]) -> list[dict]:
    hops = []
    for idx, raw_hop in enumerate(received_values, start=1):
        match = RECEIVED_FROM_PATTERN.search(raw_hop)
        from_host = match.group(1) if match else "unknown-source"
        by_host = match.group(2) if match else "unknown-relay"
        ips = IPV4_PATTERN.findall(raw_hop)
        date_part = raw_hop.rsplit(";", 1)[-1].strip() if ";" in raw_hop else ""
        hops.append(
            {
                "hop_index": idx,
                "from_host": from_host,
                "by_host": by_host,
                "source_ips": ips[:3],
                "timestamp": date_part or None,
                "raw": raw_hop[:240],
            }
        )
    return hops


def analyze_email_headers(raw_headers: str) -> dict:
    cleaned = (raw_headers or "").strip()
    if not cleaned:
        raise ValueError("Paste raw email headers or .eml content to analyze.")

    headers = _unfold_headers(cleaned)
    if not headers:
        raise ValueError("No valid RFC-5322 email headers (Key: Value) detected.")

    from_raw = (headers.get("from") or [""])[0]
    reply_to_raw = (headers.get("reply-to") or [""])[0]
    return_path_raw = (headers.get("return-path") or [""])[0]
    subject = (headers.get("subject") or [""])[0]
    received_raw = headers.get("received") or []

    auth_combined = " | ".join(
        (headers.get("authentication-results") or [])
        + (headers.get("received-spf") or [])
        + (headers.get("dkim-signature") or [])
    )

    from_name, from_domain = _extract_domain(from_raw)
    _, reply_to_domain = _extract_domain(reply_to_raw)
    _, return_path_domain = _extract_domain(return_path_raw)

    auth_status = {"spf": "none", "dkim": "none", "dmarc": "none"}
    for proto, status in AUTH_RESULT_PATTERN.findall(auth_combined):
        p_key = proto.lower()
        if auth_status[p_key] == "none" or status.lower() in {"fail", "softfail", "permerror"}:
            auth_status[p_key] = status.lower()

    hops = _parse_received_hops(received_raw)
    risk_score = 0
    flags = []

    if auth_status["spf"] in {"fail", "softfail", "permerror"}:
        risk_score += 28
        flags.append(
            {
                "code": "SPF_FAILURE",
                "severity": "critical" if auth_status["spf"] == "fail" else "high",
                "title": f"SPF Authentication {auth_status['spf'].upper()}",
                "detail": "Sending mail server IP is not authorized to send email on behalf of the claimed sender domain.",
            }
        )

    if auth_status["dkim"] in {"fail", "permerror"}:
        risk_score += 25
        flags.append(
            {
                "code": "DKIM_FAILURE",
                "severity": "high",
                "title": f"DKIM Signature {auth_status['dkim'].upper()}",
                "detail": "Cryptographic message signature failed verification, indicating tampering or spoofing.",
            }
        )

    if auth_status["dmarc"] in {"fail", "permerror"}:
        risk_score += 32
        flags.append(
            {
                "code": "DMARC_FAILURE",
                "severity": "critical",
                "title": f"DMARC Alignment {auth_status['dmarc'].upper()}",
                "detail": "Sender domain fails policy alignment between visible From header and authenticated domain.",
            }
        )

    if reply_to_domain and from_domain and reply_to_domain != from_domain:
        risk_score += 26
        flags.append(
            {
                "code": "REPLY_TO_MISMATCH",
                "severity": "high",
                "title": f"Reply-To Hijack Mismatch ({from_domain} → {reply_to_domain})",
                "detail": "Replies are silently redirected to a completely different domain than the visible From address.",
            }
        )

    if return_path_domain and from_domain and return_path_domain != from_domain:
        risk_score += 20
        flags.append(
            {
                "code": "RETURN_PATH_MISMATCH",
                "severity": "medium",
                "title": f"Return-Path Bounce Mismatch ({from_domain} → {return_path_domain})",
                "detail": "Envelope sender domain differs from the visible From domain.",
            }
        )

    lower_from_name = from_name.lower()
    claims_authority = any(kw in lower_from_name for kw in AUTHORITY_DISPLAY_KEYWORDS)
    is_freemail = from_domain in FREEMAIL_DOMAINS
    is_official = any(
        from_domain == dom or from_domain.endswith(f".{dom}")
        for dom in OFFICIAL_GOV_AND_BANK_DOMAINS
    )

    if claims_authority and is_freemail:
        risk_score += 35
        flags.append(
            {
                "code": "AUTHORITY_ON_FREEMAIL",
                "severity": "critical",
                "title": "Government / Police Display Name Using Free Email Provider",
                "detail": f"Display name '{from_name}' claims official authority but originates from freemail domain '{from_domain}'.",
            }
        )
    elif claims_authority and not is_official and from_domain:
        risk_score += 25
        flags.append(
            {
                "code": "UNVERIFIED_AUTHORITY_DOMAIN",
                "severity": "high",
                "title": "Unverified Domain Claiming Official Agency",
                "detail": f"Domain '{from_domain}' is not an official .gov.in/.nic.in or known bank domain.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        verdict = "spoofed_impersonation"
        recommendation = "HIGH-CONFIDENCE SPOOFED EMAIL. Do not reply, download attachments, or click links. Preserve raw .eml for cyber-cell evidence."
    elif clamped_score >= 30:
        verdict = "suspicious_unaligned"
        recommendation = "Authentication or routing mismatches detected. Verify independently via the organization's official portal."
    else:
        verdict = "aligned_or_low_risk"
        recommendation = "No major header spoofing indicators detected. Always verify urgent financial or legal demands independently."

    return {
        "impersonation_score": clamped_score,
        "verdict": verdict,
        "recommendation": recommendation,
        "summary": {
            "subject": subject or "(No Subject)",
            "from_raw": from_raw or "Missing",
            "from_display_name": from_name or None,
            "from_domain": from_domain or None,
            "reply_to_domain": reply_to_domain or None,
            "return_path_domain": return_path_domain or None,
            "hop_count": len(hops),
        },
        "auth_results": auth_status,
        "received_hops": hops,
        "flags": flags,
    }