"""Short-lived signed JWT authentication, kid key rotation, JTI revocation, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Any


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


class AuthTokenError(Exception):
    """Raised when a JWT fails signature, expiry, kid, or revocation checks."""


class KeyRing:
    """Thread-safe key ring supporting zero-downtime kid rotation and retirement."""

    def __init__(self, initial_kid: str = "kid-v1", initial_secret: str = "kshemos-dev-jwt-secret") -> None:
        self._lock = threading.RLock()
        self._active_kid = initial_kid
        self._keys: dict[str, bytes] = {initial_kid: initial_secret.encode("utf-8")}

    def rotate_key(self, new_kid: str, new_secret: str) -> None:
        with self._lock:
            self._keys[new_kid] = new_secret.encode("utf-8")
            self._active_kid = new_kid

    def retire_key(self, kid: str) -> None:
        with self._lock:
            if kid == self._active_kid:
                raise ValueError("Cannot retire the active signing key")
            self._keys.pop(kid, None)

    def get_active(self) -> tuple[str, bytes]:
        with self._lock:
            return self._active_kid, self._keys[self._active_kid]

    def get_key(self, kid: str) -> bytes | None:
        with self._lock:
            return self._keys.get(kid)


class JTIRevocationStore:
    """Thread-safe TTL store for revoked JWT IDs (jti)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._revoked: dict[str, float] = {}

    def revoke(self, jti: str, expires_at: float, now: float | None = None) -> None:
        t = time.time() if now is None else now
        with self._lock:
            self._prune(t)
            self._revoked[jti] = expires_at

    def is_revoked(self, jti: str, now: float | None = None) -> bool:
        t = time.time() if now is None else now
        with self._lock:
            self._prune(t)
            return jti in self._revoked

    def _prune(self, now: float) -> None:
        expired = [k for k, exp in self._revoked.items() if exp <= now]
        for k in expired:
            del self._revoked[k]


class SlidingWindowRateLimiter:
    """Per-key sliding-window rate limiter returning remaining quota and Retry-After."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(0.1, window_seconds)
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, now: float | None = None) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        t = time.monotonic() if now is None else now
        cutoff = t - self.window_seconds
        with self._lock:
            q = self._buckets.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                retry_after = max(1, int((q[0] + self.window_seconds) - t) + 1)
                return False, 0, retry_after
            q.append(t)
            remaining = max(0, self.max_requests - len(q))
            return True, remaining, 0


@dataclass
class JWTAuthService:
    """Issues and verifies short-lived HS256 JWTs with kid rotation and JTI revocation."""

    key_ring: KeyRing
    revocation_store: JTIRevocationStore
    default_ttl_seconds: int = 900
    leeway_seconds: int = 30

    def issue_token(
        self,
        *,
        subject: str,
        role: str,
        jurisdictions: list[str] | None = None,
        case_ids: list[str] | None = None,
        ttl_seconds: int | None = None,
        now: float | None = None,
    ) -> str:
        t = int(time.time() if now is None else now)
        ttl = self.default_ttl_seconds if ttl_seconds is None else ttl_seconds
        kid, secret = self.key_ring.get_active()
        header = {"alg": "HS256", "typ": "JWT", "kid": kid}
        payload: dict[str, Any] = {
            "sub": subject,
            "role": role,
            "jurisdictions": jurisdictions or [],
            "case_ids": case_ids or [],
            "iat": t,
            "exp": t + ttl,
            "jti": str(uuid.uuid4()),
        }
        signing_input = f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode())}.{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode())}"
        sig = hmac.new(secret, signing_input.encode("ascii"), hashlib.sha256).digest()
        return f"{signing_input}.{_b64url_encode(sig)}"

    def verify_token(self, token: str, now: float | None = None) -> dict[str, Any]:
        t = time.time() if now is None else now
        parts = token.split(".")
        if len(parts) != 3:
            raise AuthTokenError("Malformed JWT")
        h_b64, p_b64, s_b64 = parts
        try:
            header = json.loads(_b64url_decode(h_b64))
            payload = json.loads(_b64url_decode(p_b64))
            supplied_sig = _b64url_decode(s_b64)
        except Exception as exc:
            raise AuthTokenError("Invalid JWT encoding") from exc

        kid = header.get("kid")
        if not isinstance(kid, str):
            raise AuthTokenError("Missing kid header")
        secret = self.key_ring.get_key(kid)
        if secret is None:
            raise AuthTokenError(f"Unknown or retired kid: {kid}")

        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(supplied_sig, expected_sig):
            raise AuthTokenError("Invalid token signature")

        exp = payload.get("exp")
        if not isinstance(exp, (int, float)) or t > float(exp) + self.leeway_seconds:
            raise AuthTokenError("Token expired")

        jti = payload.get("jti")
        if not isinstance(jti, str) or self.revocation_store.is_revoked(jti, now=t):
            raise AuthTokenError("Token revoked")

        return payload


jwt_auth_service = JWTAuthService(
    key_ring=KeyRing(),
    revocation_store=JTIRevocationStore(),
)
rate_limiter = SlidingWindowRateLimiter()
