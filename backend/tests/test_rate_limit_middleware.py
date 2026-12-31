"""Unit and FastAPI middleware tests for per-principal rate limiting and quota telemetry."""

from __future__ import annotations

import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.rate_limit import (
    RateLimitMiddleware,
    RateLimitTelemetry,
    SlidingWindowRateLimiter,
)

TOKEN_A = "rAtE_LiMiT_PrInCiPaL_A_2026_AbCdEf"
TOKEN_B = "rAtE_LiMiT_PrInCiPaL_B_2026_XyZ123"


@pytest.fixture(autouse=True)
def _rate_limit_auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps({
            TOKEN_A: {"subject": "OFF-A", "role": "responder", "jurisdictions": []},
            TOKEN_B: {"subject": "OFF-B", "role": "admin", "jurisdictions": []},
        }),
    )
    monkeypatch.delenv("KSHEMOS_API_TOKENS", raising=False)


def test_sliding_window_limiter_burst_retry_after_and_reset():
    now = 100.0
    limiter = SlidingWindowRateLimiter(requests_limit=3, window_seconds=10, clock=lambda: now)

    d1 = limiter.check("principal:responder:OFF-A")
    d2 = limiter.check("principal:responder:OFF-A")
    d3 = limiter.check("principal:responder:OFF-A")
    assert (d1.allowed, d1.remaining) == (True, 2)
    assert (d2.allowed, d2.remaining) == (True, 1)
    assert (d3.allowed, d3.remaining) == (True, 0)

    # 4th request within window is blocked with positive Retry-After
    d4 = limiter.check("principal:responder:OFF-A")
    assert d4.allowed is False
    assert d4.remaining == 0
    assert d4.retry_after == 10

    # Advance clock past window -> quota resets
    now = 110.1
    d5 = limiter.check("principal:responder:OFF-A")
    assert d5.allowed is True
    assert d5.remaining == 2


def test_rate_limit_middleware_per_principal_isolation_and_telemetry():
    now = 1000.0
    limiter = SlidingWindowRateLimiter(requests_limit=3, window_seconds=10, clock=lambda: now)
    telemetry = RateLimitTelemetry()

    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limiter=limiter, telemetry=telemetry, enabled=True)

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    @app.get("/api/other")
    def other():
        return {"ok": True}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    client = TestClient(app)
    headers_a = {"Authorization": f"Bearer {TOKEN_A}"}
    headers_b = {"Authorization": f"Bearer {TOKEN_B}"}

    # Principal A: 3 allowed, 4th -> 429
    for expected_rem in (2, 1, 0):
        r = client.get("/api/ping", headers=headers_a)
        assert r.status_code == 200
        assert r.headers["X-RateLimit-Limit"] == "3"
        assert r.headers["X-RateLimit-Remaining"] == str(expected_rem)

    r_blocked = client.get("/api/ping", headers=headers_a)
    assert r_blocked.status_code == 429
    assert int(r_blocked.headers["Retry-After"]) >= 1
    assert r_blocked.headers["X-RateLimit-Remaining"] == "0"
    assert r_blocked.json()["detail"] == "Rate limit exceeded"

    # The same principal has an independent quota per endpoint.
    r_other = client.get("/api/other", headers=headers_a)
    assert r_other.status_code == 200
    assert r_other.headers["X-RateLimit-Remaining"] == "2"

    # Principal B has an independent quota
    r_b = client.get("/api/ping", headers=headers_b)
    assert r_b.status_code == 200
    assert r_b.headers["X-RateLimit-Remaining"] == "2"

    # Excluded operational endpoint is not rate-limited
    assert client.get("/health").status_code == 200

    # Telemetry recorded exactly 1 exceeded event for principal
    snap = telemetry.snapshot()
    assert snap[("principal", "/api/ping", "sliding_window")] == 1

    # Advance clock past window -> Principal A is allowed again
    now = 1011.0
    assert client.get("/api/ping", headers=headers_a).status_code == 200
