"""Typo-squatting, homoglyph, and lookalike domain detection engine."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlparse

PROTECTED_DOMAINS: tuple[str, ...] = (
    "sbi.co.in",
    "onlinesbi.sbi",
    "hdfcbank.com",
    "icicibank.com",
    "axisbank.com",
    "npci.org.in",
    "cybercrime.gov.in",
    "uidai.gov.in",
    "incometax.gov.in",
    "rbi.org.in",
    "paytm.com",
    "phonepe.com",
)

HOMOGLYPH_MAP: dict[str, str] = {
    "0": "o",
    "1": "l",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
    "а": "a",  # Cyrillic
    "е": "e",
    "о": "o",
    "р": "p",
    "с": "c",
    "х": "x",
    "і": "i",
}

SUSPICIOUS_TLDS: tuple[str, ...] = (
    ".tk",
    ".ml",
    ".ga",
    ".cf",
    ".gq",
    ".xyz",
    ".top",
    ".icu",
    ".buzz",
)

PHISHING_KEYWORDS: tuple[str, ...] = (
    "kyc",
    "verify",
    "update",
    "login",
    "secure",
    "refund",
    "claim",
    "reward",
    "unblock",
    "pan-link",
)


@dataclass(frozen=True)
class DomainScanResult:
    """Structured result of a lookalike / typo-squatting domain scan."""

    input_value: str
    normalized_host: str
    risk_score: int
    verdict: str
    matched_domain: str | None
    similarity: float
    techniques: list[str]
    recommendations: list[str]


def extract_host(raw_input: str) -> str:
    """Extract lowercase hostname from a URL or bare domain."""
    text = raw_input.strip().lower()
    if "://" not in text:
        text = f"http://{text}"
    parsed = urlparse(text)
    host = (parsed.hostname or "").strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_homoglyphs(text: str) -> str:
    """Replace common confusable characters with ASCII equivalents."""
    return "".join(HOMOGLYPH_MAP.get(ch, ch) for ch in text)


def levenshtein_distance(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _base_label(domain: str) -> str:
    return domain.split(".")[0]


def analyze_domain(
    raw_input: str,
    protected_domains: Iterable[str] = PROTECTED_DOMAINS,
) -> DomainScanResult:
    """Analyze a URL or domain for typo-squatting, homoglyphs, and phishing cues."""
    host = extract_host(raw_input)
    if not host:
        return DomainScanResult(
            input_value=raw_input,
            normalized_host="",
            risk_score=0,
            verdict="invalid",
            matched_domain=None,
            similarity=0.0,
            techniques=[],
            recommendations=["Provide a valid domain or URL."],
        )

    if host in protected_domains:
        return DomainScanResult(
            input_value=raw_input,
            normalized_host=host,
            risk_score=0,
            verdict="safe",
            matched_domain=host,
            similarity=1.0,
            techniques=[],
            recommendations=["Verified official domain."],
        )

    techniques: list[str] = []
    score = 0

    if "xn--" in host:
        techniques.append("punycode_idn")
        score += 35

    dehomoglyphed = normalize_homoglyphs(host)
    if dehomoglyphed != host:
        techniques.append("homoglyph_substitution")
        score += 30

    if any(host.endswith(tld) for tld in SUSPICIOUS_TLDS):
        techniques.append("suspicious_tld")
        score += 20

    if any(kw in host for kw in PHISHING_KEYWORDS):
        techniques.append("phishing_keyword")
        score += 15

    best_match: str | None = None
    best_similarity = 0.0
    host_label = _base_label(dehomoglyphed)

    for target in protected_domains:
        target_label = _base_label(target)
        dist = levenshtein_distance(host_label, target_label)
        max_len = max(len(host_label), len(target_label), 1)
        sim = 1.0 - (dist / max_len)

        if target_label in host_label and host != target:
            sim = max(sim, 0.85)

        if sim > best_similarity:
            best_similarity = sim
            best_match = target

    if best_similarity >= 0.72 and best_match is not None:
        techniques.append("lookalike_brand_impersonation")
        score += int(round(best_similarity * 45))

    score = min(score, 100)
    if score >= 70:
        verdict = "critical"
    elif score >= 40:
        verdict = "suspicious"
    else:
        verdict = "low_risk"

    recommendations = (
        [
            "Do not enter credentials, OTPs, or UPI PINs on this domain.",
            f"Verify directly against official domain: {best_match or 'official portal'}.",
            "Report domain to cybercrime.gov.in / 1930.",
        ]
        if score >= 40
        else ["No strong lookalike signals detected; still verify HTTPS certificate."]
    )

    return DomainScanResult(
        input_value=raw_input,
        normalized_host=host,
        risk_score=score,
        verdict=verdict,
        matched_domain=best_match if best_similarity >= 0.6 else None,
        similarity=round(best_similarity, 3),
        techniques=techniques,
        recommendations=recommendations,
    )
