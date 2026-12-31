"""Safe smishing URL analyzer: SSRF private-IP blocking, IDN homographs, and redirect-chain checks."""

from __future__ import annotations

import ipaddress
from typing import Any
from urllib.parse import urlparse

_SUSPICIOUS_TLDS = {".xyz", ".top", ".online", ".shop", ".site", ".click", ".zip", ".rest", ".tk", ".ml"}
_SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "rb.gy", "is.gd", "ow.ly", "cutt.ly", "shorturl.at"}


def _is_blocked_ip(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        return False


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def analyze_smishing_url(
    url: str,
    *,
    redirect_chain: list[str] | None = None,
    max_redirects: int = 5,
) -> dict[str, Any]:
    """Inspect a URL and optional redirect chain safely without performing outbound requests."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("url is required")

    hops = [raw] + [str(u).strip() for u in (redirect_chain or []) if str(u).strip()]
    seen: set[str] = set()
    flags: list[str] = []
    blocked_ssrf = False
    risk_score = 0

    if len(hops) - 1 > max_redirects:
        flags.append("excessive_redirect_depth")
        risk_score += 25

    normalized_hosts: list[str] = []
    for hop in hops:
        if hop in seen:
            flags.append("redirect_loop")
            risk_score += 30
            break
        seen.add(hop)

        parsed = urlparse(hop)
        if parsed.scheme.lower() not in {"http", "https"}:
            flags.append("unsupported_scheme")
            risk_score += 25
            continue

        host = (parsed.hostname or "").lower()
        if not host:
            flags.append("missing_host")
            risk_score += 25
            continue
        normalized_hosts.append(host)

        if host == "localhost" or host.endswith(".local") or _is_blocked_ip(host):
            blocked_ssrf = True
            flags.append("ssrf_blocked_destination")
            risk_score = 100
            continue

        if _is_ip_literal(host):
            flags.append("ip_literal_url")
            risk_score += 35

        if "xn--" in host or any(ord(ch) > 127 for ch in host):
            flags.append("idn_homograph_or_punycode")
            risk_score += 35

        if host in _SHORTENERS:
            flags.append("url_shortener")
            risk_score += 15

        if any(host.endswith(tld) for tld in _SUSPICIOUS_TLDS):
            flags.append("suspicious_tld")
            risk_score += 20

    final_score = min(100, risk_score)
    risk_band = "critical" if final_score >= 70 else "high" if final_score >= 45 else "medium" if final_score >= 20 else "low"

    return {
        "input_url": raw,
        "final_host": normalized_hosts[-1] if normalized_hosts else "",
        "redirect_count": max(0, len(hops) - 1),
        "ssrf_blocked": blocked_ssrf,
        "risk_score": final_score,
        "risk_band": risk_band,
        "flags": sorted(set(flags)),
    }
