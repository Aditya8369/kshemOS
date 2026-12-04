"""Unit tests for the typo-squatting and lookalike domain engine."""

from app.services.typosquat_engine import analyze_domain, levenshtein_distance


def test_official_domain_is_safe():
    res = analyze_domain("https://www.sbi.co.in/web/personal-banking")
    assert res.verdict == "safe"
    assert res.risk_score == 0
    assert res.matched_domain == "sbi.co.in"


def test_homoglyph_and_suspicious_tld_flagged_critical():
    res = analyze_domain("https://0nlinesbi-kyc.xyz/login")
    assert res.verdict in {"suspicious", "critical"}
    assert res.risk_score >= 40
    assert "homoglyph_substitution" in res.techniques
    assert "suspicious_tld" in res.techniques


def test_punycode_detected():
    res = analyze_domain("https://xn--sbi-9ta.com")
    assert "punycode_idn" in res.techniques
    assert res.risk_score >= 35


def test_levenshtein_distance_basic():
    assert levenshtein_distance("sbi", "sbi") == 0
    assert levenshtein_distance("sb1", "sbi") == 1
