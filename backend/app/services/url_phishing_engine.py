"""Modular phishing URL detection, configurable risk scoring, and explainability engine."""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.services.typosquat_engine import (
    PHISHING_KEYWORDS,
    PROTECTED_DOMAINS,
    SUSPICIOUS_TLDS,
    levenshtein_distance,
    normalize_homoglyphs,
)
from app.services.url_reputation import (
    ProviderReputationResult,
    gather_reputation_intelligence,
)
from app.services.url_ssrf_redirect import (
    RedirectInspectionResult,
    inspect_redirects_and_tls,
    validate_url_syntax,
)

URL_SHORTENERS: frozenset[str] = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "ow.ly",
        "is.gd",
        "buff.ly",
        "rb.gy",
        "cutt.ly",
        "shorturl.at",
        "tiny.cc",
        "rebrand.ly",
        "bl.ink",
    }
)

EXTENDED_SUSPICIOUS_TLDS: frozenset[str] = frozenset(
    set(SUSPICIOUS_TLDS)
    | {".click", ".link", ".loan", ".work", ".club", ".online", ".site", ".live", ".win"}
)

BRAND_OFFICIAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "sbi": ("sbi.co.in", "onlinesbi.sbi"),
    "hdfc": ("hdfcbank.com",),
    "icici": ("icicibank.com",),
    "axis": ("axisbank.com",),
    "npci": ("npci.org.in",),
    "uidai": ("uidai.gov.in",),
    "aadhaar": ("uidai.gov.in",),
    "incometax": ("incometax.gov.in",),
    "rbi": ("rbi.org.in",),
    "cybercrime": ("cybercrime.gov.in",),
    "paytm": ("paytm.com",),
    "phonepe": ("phonepe.com",),
    "irctc": ("irctc.co.in",),
    "google": ("google.com", "gmail.com", "accounts.google.com"),
    "amazon": ("amazon.in", "amazon.com"),
    "flipkart": ("flipkart.com",),
    "microsoft": ("microsoft.com", "login.microsoftonline.com"),
    "paypal": ("paypal.com",),
}

REDIRECT_PARAM_NAMES: frozenset[str] = frozenset(
    {"redirect", "redirect_uri", "redirect_url", "next", "url", "return", "return_to", "goto", "dest", "target", "continue"}
)

SENSITIVE_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "token",
        "access_token",
        "id_token",
        "refresh_token",
        "auth",
        "key",
        "api_key",
        "apikey",
        "secret",
        "password",
        "passwd",
        "pwd",
        "otp",
        "pin",
        "session",
        "session_id",
        "sid",
        "code",
        "email",
        "phone",
        "mobile",
        "aadhaar",
        "pan",
        "jwt",
    }
)

SAFETY_DISCLAIMER = (
    "A Low Risk result does not guarantee that a website is safe. "
    "Always verify official domains directly and never share OTPs, UPI PINs, or banking credentials."
)


@dataclass(frozen=True)
class ScoringConfig:
    """Configurable weights and risk-level thresholds for URL risk assessment."""

    low_max: int = 29
    medium_max: int = 64
    single_indicator_cap: int = 59
    weight_insecure_http: int = 22
    weight_ip_host: int = 35
    weight_punycode_idn: int = 30
    weight_homoglyph: int = 28
    weight_lookalike_brand: int = 38
    weight_brand_subdomain: int = 32
    weight_deep_subdomain: int = 16
    weight_userinfo_at: int = 35
    weight_excessive_hyphens: int = 12
    weight_suspicious_tld: int = 20
    weight_url_shortener: int = 18
    weight_phishing_keyword: int = 14
    weight_long_url: int = 12
    weight_suspicious_chars: int = 14
    weight_open_redirect_param: int = 20
    weight_non_standard_port: int = 15
    weight_tls_invalid: int = 30
    weight_cross_domain_redirect: int = 18
    weight_protocol_downgrade: int = 25
    weight_ssrf_blocked: int = 40
    weight_gsb_malicious: int = 75
    weight_vt_malicious: int = 70
    weight_vt_suspicious: int = 30


DEFAULT_SCORING_CONFIG = ScoringConfig()


@dataclass(frozen=True)
class SecurityIndicator:
    id: str
    category: str
    source: str  # "local_heuristic" | "external_reputation" | "redirect_tls"
    severity: str  # "info" | "low" | "medium" | "high"
    impact: str  # "positive" | "negative" | "neutral"
    weight: int
    title: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "source": self.source,
            "severity": self.severity,
            "impact": self.impact,
            "weight": self.weight,
            "title": self.title,
            "description": self.description,
        }


def redact_sensitive_url(raw_url: str) -> str:
    """Redact sensitive query parameter values and userinfo credentials before storage or display."""
    parsed = urlparse(raw_url)
    netloc = parsed.netloc
    if "@" in netloc:
        _, host_part = netloc.rsplit("@", 1)
        netloc = f"[REDACTED]@{host_part}"

    if not parsed.query:
        return urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, "", ""))

    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    redacted_pairs: list[tuple[str, str]] = []
    for k, v in pairs:
        if k.strip().lower() in SENSITIVE_QUERY_KEYS:
            redacted_pairs.append((k, "[REDACTED]"))
        else:
            redacted_pairs.append((k, v))
    redacted_query = urlencode(redacted_pairs)
    return urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, redacted_query, ""))


def _is_official_domain(host: str, official_list: tuple[str, ...]) -> bool:
    return any(host == dom or host.endswith(f".{dom}") for dom in official_list)


def _registered_domain_guess(host: str) -> str:
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    if len(parts[-1]) == 2 and parts[-2] in {"co", "org", "gov", "nic", "ac", "edu", "net", "in"} and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def analyze_url(
    raw_url: str,
    *,
    config: ScoringConfig = DEFAULT_SCORING_CONFIG,
    enable_live_probe: bool = True,
) -> dict[str, Any]:
    """Run full phishing heuristic, SSRF/redirect/TLS, and external reputation analysis."""
    cleaned_url, host, port = validate_url_syntax(raw_url)
    parsed = urlparse(cleaned_url)
    scheme = (parsed.scheme or "").lower()
    redacted_url = redact_sensitive_url(cleaned_url)

    indicators: list[SecurityIndicator] = []
    positive_findings: list[str] = []
    negative_findings: list[str] = []

    def add_negative(
        ind_id: str,
        category: str,
        source: str,
        severity: str,
        weight: int,
        title: str,
        description: str,
    ) -> None:
        indicators.append(
            SecurityIndicator(
                id=ind_id,
                category=category,
                source=source,
                severity=severity,
                impact="negative",
                weight=weight,
                title=title,
                description=description,
            )
        )
        negative_findings.append(f"{title}: {description}")

    def add_positive(
        ind_id: str,
        category: str,
        source: str,
        title: str,
        description: str,
    ) -> None:
        indicators.append(
            SecurityIndicator(
                id=ind_id,
                category=category,
                source=source,
                severity="info",
                impact="positive",
                weight=0,
                title=title,
                description=description,
            )
        )
        positive_findings.append(f"{title}: {description}")

    # 1. Protocol check (HTTP vs HTTPS)
    if scheme == "http":
        add_negative(
            "insecure_http",
            "transport",
            "local_heuristic",
            "medium",
            config.weight_insecure_http,
            "Insecure HTTP Protocol",
            "The URL uses unencrypted HTTP instead of HTTPS, exposing data in transit.",
        )
    else:
        add_positive(
            "https_protocol",
            "transport",
            "local_heuristic",
            "HTTPS Protocol",
            "The URL uses encrypted HTTPS transport.",
        )

    # 2. Userinfo (@) trick
    if "@" in parsed.netloc:
        add_negative(
            "userinfo_at_symbol",
            "hostname",
            "local_heuristic",
            "high",
            config.weight_userinfo_at,
            "Misleading '@' Authority Trick",
            "The URL contains '@' before the real host, which is commonly used to disguise the true destination.",
        )

    # 3. IP-address-based URL
    is_ip_host = False
    try:
        ipaddress.ip_address(host)
        is_ip_host = True
    except ValueError:
        is_ip_host = False

    if is_ip_host:
        add_negative(
            "ip_address_host",
            "hostname",
            "local_heuristic",
            "high",
            config.weight_ip_host,
            "IP-Address Hostname",
            f"The URL points directly to an IP address ({host}) rather than a registered domain name.",
        )

    # 4. Punycode / IDN & Homoglyph checks
    has_non_ascii = any(ord(ch) > 127 for ch in host)
    if "xn--" in host or has_non_ascii:
        add_negative(
            "punycode_idn_risk",
            "domain",
            "local_heuristic",
            "high",
            config.weight_punycode_idn,
            "Punycode / Internationalized Domain",
            "The domain uses Punycode (xn--) or non-ASCII characters that can visually imitate trusted brands.",
        )

    if not is_ip_host:
        dehomoglyphed = normalize_homoglyphs(host)
        if dehomoglyphed != host:
            add_negative(
                "homoglyph_substitution",
                "domain",
                "local_heuristic",
                "high",
                config.weight_homoglyph,
                "Homoglyph Character Substitution",
                "The hostname substitutes lookalike digits or Unicode characters (e.g., 0 for o, 1 for l).",
            )
    else:
        dehomoglyphed = host

    # 5. Official domain check vs Lookalike / Brand impersonation
    reg_domain = _registered_domain_guess(host)
    is_known_official = any(_is_official_domain(host, (dom,)) for dom in PROTECTED_DOMAINS)
    if is_known_official:
        add_positive(
            "verified_official_domain",
            "reputation",
            "local_heuristic",
            "Known Official Domain",
            f"'{host}' matches a protected official banking, payment, or government domain.",
        )
    else:
        # Check brand in subdomain or lookalike
        best_brand: str | None = None
        best_sim = 0.0
        host_base = dehomoglyphed.split(".")[0]
        for target in PROTECTED_DOMAINS:
            target_base = target.split(".")[0]
            dist = levenshtein_distance(host_base, target_base)
            sim = 1.0 - (dist / max(len(host_base), len(target_base), 1))
            if target_base in host_base and host != target:
                sim = max(sim, 0.85)
            if sim > best_sim:
                best_sim = sim
                best_brand = target

        if best_sim >= 0.72 and best_brand is not None:
            add_negative(
                "lookalike_domain",
                "domain",
                "local_heuristic",
                "high",
                config.weight_lookalike_brand,
                "Lookalike / Typosquatted Domain",
                f"Hostname closely resembles protected domain '{best_brand}' (similarity {best_sim:.0%}).",
            )

        # Check brand keyword embedded in subdomain while registered domain is unrelated
        labels = [p for p in host.split(".") if p]
        subdomain_part = ".".join(labels[:-2]) if len(labels) > 2 else ""
        for brand, official_domains in BRAND_OFFICIAL_DOMAINS.items():
            if brand in host and not _is_official_domain(host, official_domains):
                if subdomain_part and brand in subdomain_part:
                    add_negative(
                        "brand_in_subdomain",
                        "hostname",
                        "local_heuristic",
                        "high",
                        config.weight_brand_subdomain,
                        "Brand Impersonation in Subdomain",
                        f"'{brand}' appears in the subdomain while the registered domain is '{reg_domain}'.",
                    )
                    break

    # 6. Subdomain depth & excessive hyphens
    if not is_ip_host:
        labels = [p for p in host.split(".") if p]
        if len(labels) >= 5:
            add_negative(
                "deep_subdomain_nesting",
                "hostname",
                "local_heuristic",
                "medium",
                config.weight_deep_subdomain,
                "Excessive Subdomain Nesting",
                f"Hostname has {len(labels)} dot-separated levels, a pattern often used to hide the true domain.",
            )
        if host.count("-") >= 3:
            add_negative(
                "excessive_hyphens",
                "hostname",
                "local_heuristic",
                "low",
                config.weight_excessive_hyphens,
                "Multiple Hyphens in Hostname",
                "Hostname contains 3 or more hyphens, which is common in disposable phishing domains.",
            )

    # 7. Suspicious TLD & URL shorteners
    if any(host.endswith(tld) for tld in EXTENDED_SUSPICIOUS_TLDS):
        add_negative(
            "suspicious_tld",
            "domain",
            "local_heuristic",
            "medium",
            config.weight_suspicious_tld,
            "High-Risk Top-Level Domain",
            f"The domain uses a TLD frequently abused in phishing campaigns ({reg_domain}).",
        )

    if host in URL_SHORTENERS or reg_domain in URL_SHORTENERS:
        add_negative(
            "url_shortener",
            "obfuscation",
            "local_heuristic",
            "medium",
            config.weight_url_shortener,
            "URL Shortener Service",
            f"'{host}' is a URL shortener that obscures the final destination.",
        )

    # 8. Phishing keywords, URL length, suspicious characters, non-standard ports
    lower_full = cleaned_url.lower()
    matched_keywords = [kw for kw in PHISHING_KEYWORDS if kw in lower_full]
    if matched_keywords and not is_known_official:
        add_negative(
            "phishing_keywords",
            "content",
            "local_heuristic",
            "medium",
            config.weight_phishing_keyword,
            "Credential / Urgency Keywords in URL",
            f"URL contains high-risk phishing terms: {', '.join(matched_keywords[:4])}.",
        )

    if len(cleaned_url) > 120:
        add_negative(
            "unusual_url_length",
            "structure",
            "local_heuristic",
            "low",
            config.weight_long_url,
            "Unusually Long URL",
            f"URL length ({len(cleaned_url)} characters) may be used to hide the real domain on mobile screens.",
        )

    if cleaned_url.count("%") >= 5 or "//" in (parsed.path or ""):
        add_negative(
            "suspicious_characters",
            "structure",
            "local_heuristic",
            "medium",
            config.weight_suspicious_chars,
            "Obfuscated or Suspicious Characters",
            "URL contains heavy percent-encoding or double slashes in the path.",
        )

    if parsed.port is not None and parsed.port not in (80, 443):
        add_negative(
            "non_standard_port",
            "transport",
            "local_heuristic",
            "medium",
            config.weight_non_standard_port,
            "Non-Standard Network Port",
            f"URL specifies non-standard port {parsed.port}.",
        )

    # 9. Open-redirect query parameters
    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    redirect_params_found = [
        k for k, v in query_pairs
        if k.lower() in REDIRECT_PARAM_NAMES and ("http://" in v.lower() or "https://" in v.lower() or "//" in v)
    ]
    if redirect_params_found:
        add_negative(
            "open_redirect_parameter",
            "redirect",
            "local_heuristic",
            "medium",
            config.weight_open_redirect_param,
            "Embedded Redirect Parameter",
            f"Query parameter(s) ({', '.join(redirect_params_found[:3])}) contain an embedded redirect URL.",
        )

    # 10. Safe SSRF / Redirect & TLS Inspection
    redirect_result: RedirectInspectionResult
    if enable_live_probe:
        redirect_result = inspect_redirects_and_tls(cleaned_url)
    else:
        redirect_result = RedirectInspectionResult(probe_status="disabled")

    if redirect_result.ssrf_blocked:
        add_negative(
            "ssrf_blocked_destination",
            "security",
            "redirect_tls",
            "high",
            config.weight_ssrf_blocked,
            "Internal / Private Network Destination Blocked",
            redirect_result.ssrf_reason or "URL resolves to a private, loopback, or metadata address.",
        )
    else:
        if redirect_result.tls.checked:
            if redirect_result.tls.valid is True:
                add_positive(
                    "valid_tls_certificate",
                    "transport",
                    "redirect_tls",
                    "Valid TLS Certificate",
                    f"HTTPS certificate verified (Issuer: {redirect_result.tls.issuer or 'Trusted CA'}).",
                )
            elif redirect_result.tls.valid is False:
                add_negative(
                    "invalid_tls_certificate",
                    "transport",
                    "redirect_tls",
                    "high",
                    config.weight_tls_invalid,
                    "Invalid or Untrusted TLS Certificate",
                    redirect_result.tls.error or "TLS certificate validation failed.",
                )

        if redirect_result.has_cross_domain_redirect:
            add_negative(
                "cross_domain_redirect",
                "redirect",
                "redirect_tls",
                "medium",
                config.weight_cross_domain_redirect,
                "Cross-Domain Redirect Chain",
                f"URL redirects across domains to '{redirect_result.final_domain}'.",
            )
        if redirect_result.has_protocol_downgrade:
            add_negative(
                "protocol_downgrade_redirect",
                "redirect",
                "redirect_tls",
                "high",
                config.weight_protocol_downgrade,
                "HTTPS-to-HTTP Downgrade Redirect",
                "Redirect chain downgrades connection from HTTPS to insecure HTTP.",
            )

    # 11. External Reputation Intelligence (Google Safe Browsing & VirusTotal)
    reputation = gather_reputation_intelligence(cleaned_url)
    gsb = reputation["google_safe_browsing"]
    vt = reputation["virustotal"]

    external_malicious = False
    if gsb.status == "malicious":
        external_malicious = True
        add_negative(
            "gsb_threat_match",
            "reputation",
            "external_reputation",
            "high",
            config.weight_gsb_malicious,
            "Google Safe Browsing Threat Match",
            gsb.summary,
        )
    elif gsb.status == "clean":
        add_positive(
            "gsb_clean",
            "reputation",
            "external_reputation",
            "Google Safe Browsing Clean",
            gsb.summary,
        )

    if vt.status == "malicious":
        external_malicious = True
        add_negative(
            "vt_malicious",
            "reputation",
            "external_reputation",
            "high",
            config.weight_vt_malicious,
            "VirusTotal Malicious Detection",
            vt.summary,
        )
    elif vt.status == "suspicious":
        add_negative(
            "vt_suspicious",
            "reputation",
            "external_reputation",
            "medium",
            config.weight_vt_suspicious,
            "VirusTotal Suspicious Detection",
            vt.summary,
        )
    elif vt.status == "clean":
        add_positive(
            "vt_clean",
            "reputation",
            "external_reputation",
            "VirusTotal Clean",
            vt.summary,
        )

    # 12. Score aggregation with single-indicator guard
    negative_indicators = [ind for ind in indicators if ind.impact == "negative"]
    raw_score = sum(ind.weight for ind in negative_indicators)
    risk_score = min(100, max(0, raw_score))

    # Guard: Do not classify as High Risk based on only a single local heuristic indicator.
    if len(negative_indicators) == 1 and not external_malicious and not redirect_result.ssrf_blocked:
        risk_score = min(risk_score, config.single_indicator_cap)

    if risk_score <= config.low_max:
        risk_level = "Low Risk"
    elif risk_score <= config.medium_max:
        risk_level = "Medium Risk"
    else:
        risk_level = "High Risk"

    # Explanation & Recommended Actions
    if not negative_indicators:
        explanation = (
            f"No local phishing indicators were triggered for '{host}'. "
            "However, automated checks cannot guarantee safety against newly registered or compromised sites."
        )
    elif len(negative_indicators) == 1 and not external_malicious:
        explanation = (
            f"One risk indicator was detected ({negative_indicators[0].title}). "
            "Because a single indicator alone does not prove malicious intent, exercise caution and verify the domain."
        )
    else:
        top_titles = ", ".join(ind.title for ind in negative_indicators[:3])
        explanation = (
            f"Classified as {risk_level} ({risk_score}/100) due to {len(negative_indicators)} "
            f"risk indicators including: {top_titles}."
        )

    if risk_level == "High Risk":
        recommended_actions = [
            "Do NOT open this link or enter passwords, OTPs, Aadhaar/PAN, or UPI PINs.",
            "Verify the service only by typing the official website address manually.",
            "Report suspected phishing or financial fraud to cybercrime.gov.in or call 1930.",
        ]
    elif risk_level == "Medium Risk":
        recommended_actions = [
            "Treat this link with caution and verify the sender through an independent channel.",
            "Do not submit login credentials, OTPs, or payment details until authenticity is confirmed.",
            "Prefer navigating to the official app or bookmarked portal directly.",
        ]
    else:
        recommended_actions = [
            "No major phishing signals were detected, but always verify the domain spelling in your browser.",
            "Never share OTPs, banking PINs, or remote-access permissions on unfamiliar pages.",
        ]

    reputation_summary = {
        key: {
            "provider": res.provider,
            "display_name": res.display_name,
            "configured": res.configured,
            "queried": res.queried,
            "status": res.status,
            "threat_types": res.threat_types,
            "malicious_count": res.malicious_count,
            "suspicious_count": res.suspicious_count,
            "summary": res.summary,
        }
        for key, res in reputation.items()
    }

    redirect_summary = {
        "probe_status": redirect_result.probe_status,
        "ssrf_blocked": redirect_result.ssrf_blocked,
        "ssrf_reason": redirect_result.ssrf_reason,
        "hop_count": len(redirect_result.hops),
        "hops": [
            {
                "url": redact_sensitive_url(h.url),
                "domain": h.domain,
                "status_code": h.status_code,
                "cross_domain": h.cross_domain,
                "protocol_downgrade": h.protocol_downgrade,
            }
            for h in redirect_result.hops
        ],
        "final_url": redact_sensitive_url(redirect_result.final_url) if redirect_result.final_url else None,
        "final_domain": redirect_result.final_domain,
        "has_cross_domain_redirect": redirect_result.has_cross_domain_redirect,
        "has_protocol_downgrade": redirect_result.has_protocol_downgrade,
        "exceeded_max_hops": redirect_result.exceeded_max_hops,
        "tls": {
            "checked": redirect_result.tls.checked,
            "valid": redirect_result.tls.valid,
            "issuer": redirect_result.tls.issuer,
            "expires_at": redirect_result.tls.expires_at,
            "error": redirect_result.tls.error,
        },
        "error": redirect_result.error,
    }

    return {
        "normalized_url": redacted_url,
        "domain": host,
        "protocol": scheme,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "indicators": [ind.to_dict() for ind in indicators],
        "positive_findings": positive_findings,
        "negative_findings": negative_findings,
        "explanation": explanation,
        "safety_disclaimer": SAFETY_DISCLAIMER,
        "recommended_actions": recommended_actions,
        "reputation_summary": reputation_summary,
        "redirect_analysis": redirect_summary,
    }
