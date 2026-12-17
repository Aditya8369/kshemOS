"""Tests for Scam Website & URL Reputation Checker (heuristics, SSRF, reputation, auth, history, rate limit)."""

from __future__ import annotations

import io
import json
import socket
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import url_check as url_check_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.persistence import reset_engine_cache
from app.services.url_analysis_store import clear_memory_analyses
from app.services.url_phishing_engine import ScoringConfig, analyze_url, redact_sensitive_url
from app.services.url_reputation import query_google_safe_browsing, query_virustotal
from app.services.url_ssrf_redirect import (
    SSRFBlockedError,
    UrlValidationError,
    inspect_redirects_and_tls,
    is_blocked_ip,
    resolve_and_validate_host,
    validate_url_syntax,
)

USER_A_TOKEN = "url-check-user-a-token-0123456789"
USER_B_TOKEN = "url-check-user-b-token-0123456789"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    clear_memory_analyses()
    monkeypatch.setenv("URL_CHECK_LIVE_PROBE", "0")
    monkeypatch.delenv("GOOGLE_SAFE_BROWSING_API_KEY", raising=False)
    monkeypatch.delenv("VIRUSTOTAL_API_KEY", raising=False)
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "citizen-a", "role": "citizen", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "citizen-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    url_check_router.url_check_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield
    clear_memory_analyses()
    reset_engine_cache()


@pytest.fixture
def client():
    return TestClient(app)


# ------------------------------------------------------------------
# 1. URL Validation & Protocol Handling
# ------------------------------------------------------------------

def test_valid_http_and_https_urls():
    _, host1, port1 = validate_url_syntax("https://sbi.co.in/login")
    assert host1 == "sbi.co.in"
    assert port1 == 443

    _, host2, port2 = validate_url_syntax("http://example.com:8080/path")
    assert host2 == "example.com"
    assert port2 == 8080


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "not-a-url",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
        "ftp://files.example.com/payload.exe",
        "https://example.com/with space",
        "https://",
    ],
)
def test_rejects_malformed_and_unsupported_protocols(bad_url):
    with pytest.raises(UrlValidationError):
        validate_url_syntax(bad_url)


# ------------------------------------------------------------------
# 2. Phishing Detection Engine & Risk Scoring
# ------------------------------------------------------------------

def test_http_vs_https_handling():
    https_res = analyze_url("https://sbi.co.in", enable_live_probe=False)
    assert https_res["risk_level"] == "Low Risk"
    assert https_res["risk_score"] == 0
    assert any(i["id"] == "https_protocol" for i in https_res["indicators"])
    assert "does not guarantee" in https_res["safety_disclaimer"]

    http_res = analyze_url("http://example.com/account", enable_live_probe=False)
    assert any(i["id"] == "insecure_http" for i in http_res["indicators"])
    assert http_res["risk_score"] > 0


def test_lookalike_domain_and_suspicious_subdomain():
    res = analyze_url(
        "https://sbi.co.in.verify-kyc-login.xyz/account/update",
        enable_live_probe=False,
    )
    ids = {i["id"] for i in res["indicators"]}
    assert "brand_in_subdomain" in ids
    assert "suspicious_tld" in ids
    assert "phishing_keywords" in ids
    assert res["risk_level"] == "High Risk"
    assert res["risk_score"] >= 65


def test_ip_address_based_url():
    res = analyze_url("http://198.51.100.42/kyc-update", enable_live_probe=False)
    ids = {i["id"] for i in res["indicators"]}
    assert "ip_address_host" in ids
    assert "insecure_http" in ids
    assert res["risk_score"] >= 50


def test_punycode_domain():
    res = analyze_url("http://xn--sbi-90a.xyz/login", enable_live_probe=False)
    ids = {i["id"] for i in res["indicators"]}
    assert "punycode_idn_risk" in ids
    assert "suspicious_tld" in ids
    assert res["risk_level"] == "High Risk"


def test_single_indicator_never_triggers_high_risk():
    # Only one negative indicator (e.g. IP host on HTTPS, weight 35, or even custom weight 90)
    custom_cfg = ScoringConfig(weight_ip_host=90, single_indicator_cap=59)
    res = analyze_url("https://198.51.100.42/", config=custom_cfg, enable_live_probe=False)
    assert res["risk_score"] <= 59
    assert res["risk_level"] == "Medium Risk"


def test_sensitive_query_params_are_redacted():
    redacted = redact_sensitive_url(
        "https://example.com/callback?token=secret123&otp=999999&page=home"
    )
    assert "secret123" not in redacted
    assert "999999" not in redacted
    assert "page=home" in redacted
    assert "token=%5BREDACTED%5D" in redacted or "token=[REDACTED]" in redacted


# ------------------------------------------------------------------
# 3. External Reputation Integration (Missing Keys, Timeouts, Quota)
# ------------------------------------------------------------------

def test_missing_reputation_api_keys_not_fabricated():
    gsb = query_google_safe_browsing("https://example.com")
    vt = query_virustotal("https://example.com")
    assert gsb.configured is False
    assert gsb.queried is False
    assert gsb.status == "not_configured"
    assert vt.configured is False
    assert vt.queried is False
    assert vt.status == "not_configured"


def test_external_api_timeout_and_quota_handled_gracefully(monkeypatch):
    monkeypatch.setenv("GOOGLE_SAFE_BROWSING_API_KEY", "dummy-gsb-key")
    monkeypatch.setenv("VIRUSTOTAL_API_KEY", "dummy-vt-key")

    def raise_timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", raise_timeout)
    gsb = query_google_safe_browsing("https://example.com")
    assert gsb.configured is True
    assert gsb.queried is False
    assert gsb.status == "timeout"

    def raise_429(*args, **kwargs):
        raise urllib.error.HTTPError(
            url="https://www.virustotal.com",
            code=429,
            msg="Too Many Requests",
            hdrs=None,
            fp=io.BytesIO(b""),
        )

    monkeypatch.setattr("urllib.request.urlopen", raise_429)
    vt = query_virustotal("https://example.com")
    assert vt.configured is True
    assert vt.queried is False
    assert vt.status == "quota_exceeded"


def test_external_api_malicious_verdict_elevates_score(monkeypatch):
    monkeypatch.setenv("GOOGLE_SAFE_BROWSING_API_KEY", "dummy-gsb-key")

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {"matches": [{"threatType": "SOCIAL_ENGINEERING"}]}
            ).encode("utf-8")

    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: FakeResp())
    res = analyze_url("https://example.com", enable_live_probe=False)
    assert res["reputation_summary"]["google_safe_browsing"]["status"] == "malicious"
    assert res["risk_level"] == "High Risk"
    assert any(
        i["id"] == "gsb_threat_match" and i["source"] == "external_reputation"
        for i in res["indicators"]
    )


# ------------------------------------------------------------------
# 4. SSRF Prevention & Redirect Validation
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "ip_addr",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.10.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "::ffff:127.0.0.1",
    ],
)
def test_blocks_private_loopback_and_metadata_ips(ip_addr):
    blocked, _ = is_blocked_ip(ip_addr)
    assert blocked is True


def test_blocks_internal_hostnames_and_dns_to_private_ip(monkeypatch):
    with pytest.raises(SSRFBlockedError):
        resolve_and_validate_host("localhost", 80)
    with pytest.raises(SSRFBlockedError):
        resolve_and_validate_host("metadata.google.internal", 80)
    with pytest.raises(SSRFBlockedError):
        resolve_and_validate_host("service.internal", 443)

    # Simulate DNS rebinding / internal DNS resolution to 169.254.169.254
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))
        ],
    )
    with pytest.raises(SSRFBlockedError):
        resolve_and_validate_host("evil-rebind.example", 80)


def test_redirect_chain_blocks_ssrf_destination(monkeypatch):
    monkeypatch.setenv("URL_CHECK_LIVE_PROBE", "1")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
        ],
    )

    class FakeHttpResponse:
        status = 302

        def read(self, _n):
            return b""

        def getheader(self, name):
            if name.lower() == "location":
                return "http://169.254.169.254/latest/meta-data/"
            return None

    class FakeConn:
        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return FakeHttpResponse()

        def close(self):
            pass

    from app.services import url_ssrf_redirect

    monkeypatch.setattr(
        url_ssrf_redirect,
        "_connect_pinned",
        lambda *args, **kwargs: (FakeConn(), url_ssrf_redirect.TlsInfo(checked=False)),
    )
    inspection = inspect_redirects_and_tls("http://public-example.org/start")
    assert inspection.ssrf_blocked is True
    assert inspection.probe_status == "ssrf_blocked"


# ------------------------------------------------------------------
# 5. API Endpoints, Authentication, Ownership, Pagination, Rate Limit
# ------------------------------------------------------------------

def test_api_analyze_public_and_invalid_input(client):
    ok = client.post("/api/url-check/analyze", json={"url": "https://sbi.co.in"})
    assert ok.status_code == 200
    data = ok.json()
    assert data["risk_level"] == "Low Risk"
    assert data["saved_to_history"] is False
    assert data["analysis_id"] is None

    bad = client.post("/api/url-check/analyze", json={"url": "javascript:alert(1)"})
    assert bad.status_code == 400

    bad_token = client.post(
        "/api/url-check/analyze",
        json={"url": "https://sbi.co.in"},
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert bad_token.status_code == 401


def test_history_requires_auth_and_enforces_user_isolation(client):
    # Unauthenticated history endpoints are rejected
    assert client.get("/api/url-check/history").status_code == 401
    assert client.get("/api/url-check/history/urlchk-123").status_code == 401
    assert client.delete("/api/url-check/history/urlchk-123").status_code == 401

    # User A analyzes two URLs
    r1 = client.post(
        "/api/url-check/analyze",
        json={"url": "https://sbi.co.in?token=supersecret"},
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert r1.status_code == 200
    id_a1 = r1.json()["analysis_id"]
    assert id_a1 is not None
    assert r1.json()["saved_to_history"] is True
    assert "supersecret" not in r1.json()["normalized_url"]

    r2 = client.post(
        "/api/url-check/analyze",
        json={"url": "http://example.org/login"},
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert r2.status_code == 200

    # User A sees 2 records with pagination
    hist_a = client.get(
        "/api/url-check/history?limit=1&offset=0",
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert hist_a.status_code == 200
    assert hist_a.json()["total"] == 2
    assert len(hist_a.json()["items"]) == 1

    # User B sees 0 records and cannot read or delete User A's record
    hist_b = client.get(
        "/api/url-check/history",
        headers={"Authorization": f"Bearer {USER_B_TOKEN}"},
    )
    assert hist_b.status_code == 200
    assert hist_b.json()["total"] == 0

    assert (
        client.get(
            f"/api/url-check/history/{id_a1}",
            headers={"Authorization": f"Bearer {USER_B_TOKEN}"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/url-check/history/{id_a1}",
            headers={"Authorization": f"Bearer {USER_B_TOKEN}"},
        ).status_code
        == 404
    )

    # User A can read and delete their own record
    detail_a = client.get(
        f"/api/url-check/history/{id_a1}",
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert detail_a.status_code == 200
    assert detail_a.json()["id"] == id_a1

    del_a = client.delete(
        f"/api/url-check/history/{id_a1}",
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert del_a.status_code == 200
    assert del_a.json()["deleted"] is True


def test_sqlite_persistence_isolation(client, tmp_path, monkeypatch):
    db_file = tmp_path / "url_check_test.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("EVIDENCE_DB_PATH", str(db_file))
    reset_engine_cache()

    res = client.post(
        "/api/url-check/analyze",
        json={"url": "https://uidai.gov.in"},
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert res.status_code == 200
    analysis_id = res.json()["analysis_id"]

    hist_a = client.get(
        "/api/url-check/history",
        headers={"Authorization": f"Bearer {USER_A_TOKEN}"},
    )
    assert hist_a.status_code == 200
    assert hist_a.json()["total"] == 1
    assert hist_a.json()["items"][0]["id"] == analysis_id

    hist_b = client.get(
        "/api/url-check/history",
        headers={"Authorization": f"Bearer {USER_B_TOKEN}"},
    )
    assert hist_b.status_code == 200
    assert hist_b.json()["total"] == 0


def test_rate_limiting_returns_429(client):
    url_check_router.url_check_rate_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    headers = {"Authorization": f"Bearer {USER_A_TOKEN}"}

    assert client.post("/api/url-check/analyze", json={"url": "https://sbi.co.in"}, headers=headers).status_code == 200
    assert client.post("/api/url-check/analyze", json={"url": "https://sbi.co.in"}, headers=headers).status_code == 200
    third = client.post("/api/url-check/analyze", json={"url": "https://sbi.co.in"}, headers=headers)
    assert third.status_code == 429
    assert "Retry-After" in third.headers
