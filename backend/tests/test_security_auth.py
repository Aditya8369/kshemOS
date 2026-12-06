"""Tests for short-lived JWT auth, kid rotation, JTI revocation, and rate limiting."""

import pytest

from app.services.jwt_auth_ratelimit import (
    AuthTokenError,
    JTIRevocationStore,
    JWTAuthService,
    KeyRing,
    SlidingWindowRateLimiter,
)


def test_jwt_issue_verify_and_expiry():
    svc = JWTAuthService(key_ring=KeyRing(), revocation_store=JTIRevocationStore(), leeway_seconds=5)
    tok = svc.issue_token(subject="off-1", role="officer", jurisdictions=["MH-PUNE"], ttl_seconds=60, now=1000)
    claims = svc.verify_token(tok, now=1030)
    assert claims["sub"] == "off-1"
    assert claims["role"] == "officer"

    with pytest.raises(AuthTokenError, match="expired"):
        svc.verify_token(tok, now=1070)


def test_kid_rotation_and_retirement():
    ring = KeyRing(initial_kid="kid-v1", initial_secret="secret-1")
    svc = JWTAuthService(key_ring=ring, revocation_store=JTIRevocationStore())
    t1 = svc.issue_token(subject="off-1", role="officer", now=1000)

    ring.rotate_key("kid-v2", "secret-2")
    t2 = svc.issue_token(subject="off-1", role="officer", now=1005)
    assert svc.verify_token(t1, now=1010)["sub"] == "off-1"
    assert svc.verify_token(t2, now=1010)["sub"] == "off-1"

    ring.retire_key("kid-v1")
    with pytest.raises(AuthTokenError, match="Unknown or retired kid"):
        svc.verify_token(t1, now=1015)
    assert svc.verify_token(t2, now=1015)["sub"] == "off-1"


def test_jti_revocation_blocks_replay():
    store = JTIRevocationStore()
    svc = JWTAuthService(key_ring=KeyRing(), revocation_store=store)
    tok = svc.issue_token(subject="off-2", role="supervisor", ttl_seconds=120, now=2000)
    claims = svc.verify_token(tok, now=2010)
    store.revoke(claims["jti"], expires_at=claims["exp"], now=2015)

    with pytest.raises(AuthTokenError, match="revoked"):
        svc.verify_token(tok, now=2020)


def test_sliding_window_rate_limiter():
    rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=10.0)
    assert rl.check("off-1", now=1.0) == (True, 1, 0)
    assert rl.check("off-1", now=2.0) == (True, 0, 0)
    allowed, remaining, retry_after = rl.check("off-1", now=3.0)
    assert allowed is False
    assert remaining == 0
    assert retry_after >= 1
    assert rl.check("off-1", now=12.0)[0] is True
