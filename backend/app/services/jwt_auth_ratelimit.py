"""Short-lived signed JWT authentication, kid key rotation, JTI revocation, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.auth_store import PersistentAuthStore

_DEFAULT_DEV_SECRET = "kshemos-dev-jwt-secret"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


class AuthTokenError(Exception):
    """Raised when a JWT fails signature, expiry, kid, or revocation checks."""


class AuthConfigError(AuthTokenError):
    """Raised when JWT signing configuration is missing or unsafe in strict mode."""


class KeyRing:
    """Thread-safe key ring supporting zero-downtime kid rotation and retirement."""

    def __init__(
        self,
        initial_kid: str = "kid-v1",
        initial_secret: str = _DEFAULT_DEV_SECRET,
        *,
        allow_dev_fallback: bool | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._active_kid = initial_kid
        self._keys: dict[str, bytes] = {initial_kid: initial_secret.encode("utf-8")}
        self._using_dev_fallback = initial_secret == _DEFAULT_DEV_SECRET
        if allow_dev_fallback is False and self._using_dev_fallback:
            raise AuthConfigError("Hardcoded dev JWT secret is disallowed in strict mode")

    @classmethod
    def from_env(cls) -> "KeyRing":
        """Build a KeyRing from environment configuration, failing closed in strict mode."""
        raw_keyring = os.getenv("KSHEMOS_JWT_KEYS", "").strip()
        single_secret = os.getenv("KSHEMOS_JWT_SECRET", "").strip()
        strict = (
            os.getenv("KSHEMOS_STRICT_AUTH_CONFIG", "").strip() == "1"
            or os.getenv("KSHEMOS_ENV", "").strip().lower() == "production"
        )
        allow_dev = os.getenv("KSHEMOS_ALLOW_DEV_SECRET", "").strip() == "1"

        if raw_keyring:
            try:
                parsed = json.loads(raw_keyring)
            except (json.JSONDecodeError, TypeError) as exc:
                raise AuthConfigError("KSHEMOS_JWT_KEYS must be valid JSON") from exc
            if not isinstance(parsed, dict) or not parsed:
                raise AuthConfigError("KSHEMOS_JWT_KEYS must be a non-empty JSON object")
            items = [
                (str(k).strip(), str(v))
                for k, v in parsed.items()
                if str(k).strip() and isinstance(v, str) and len(v) >= 16
            ]
            if not items:
                raise AuthConfigError("KSHEMOS_JWT_KEYS must contain keys >= 16 characters")
            first_kid, first_secret = items[0]
            ring = cls(initial_kid=first_kid, initial_secret=first_secret, allow_dev_fallback=True)
            for kid, secret in items[1:]:
                ring.rotate_key(kid, secret)
            ring._using_dev_fallback = False
            return ring

        if single_secret:
            if len(single_secret) < 16 and strict:
                raise AuthConfigError("KSHEMOS_JWT_SECRET must be at least 16 characters")
            active_kid = os.getenv("KSHEMOS_JWT_ACTIVE_KID", "kid-env-1").strip() or "kid-env-1"
            ring = cls(initial_kid=active_kid, initial_secret=single_secret, allow_dev_fallback=True)
            ring._using_dev_fallback = single_secret == _DEFAULT_DEV_SECRET
            return ring

        if strict and not allow_dev:
            raise AuthConfigError(
                "JWT signing key is not configured (set KSHEMOS_JWT_SECRET or KSHEMOS_JWT_KEYS)"
            )
        return cls(initial_kid="kid-v1", initial_secret=_DEFAULT_DEV_SECRET, allow_dev_fallback=True)

    def is_dev_fallback(self) -> bool:
        with self._lock:
            return self._using_dev_fallback and self._keys.get(self._active_kid) == _DEFAULT_DEV_SECRET.encode("utf-8")

    def enforce_configured(self) -> None:
        strict = (
            os.getenv("KSHEMOS_STRICT_AUTH_CONFIG", "").strip() == "1"
            or os.getenv("KSHEMOS_ENV", "").strip().lower() == "production"
        )
        allow_dev = os.getenv("KSHEMOS_ALLOW_DEV_SECRET", "").strip() == "1"
        if strict and not allow_dev and self.is_dev_fallback():
            raise AuthConfigError("Default development JWT secret cannot be used in strict/production mode")

    def rotate_key(self, new_kid: str, new_secret: str) -> None:
        with self._lock:
            self._keys[new_kid] = new_secret.encode("utf-8")
            self._active_kid = new_kid
            if new_secret != _DEFAULT_DEV_SECRET:
                self._using_dev_fallback = False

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
    """Thread-safe TTL store for revoked JWT IDs (jti), optionally SQLite-backed."""

    def __init__(self, db_path: str | Path | None = None, store: PersistentAuthStore | None = None) -> None:
        self._lock = threading.Lock()
        self._revoked: dict[str, float] = {}
        self._persistent = store or (PersistentAuthStore(db_path) if db_path is not None else None)

    def revoke(
        self,
        jti: str,
        expires_at: float,
        now: float | None = None,
        revoked_by: str = "",
    ) -> None:
        t = time.time() if now is None else now
        if self._persistent is not None:
            self._persistent.revoke_jti(jti, expires_at, now=t, revoked_by=revoked_by)
        with self._lock:
            self._prune(t)
            self._revoked[jti] = expires_at

    def is_revoked(self, jti: str, now: float | None = None) -> bool:
        t = time.time() if now is None else now
        if self._persistent is not None:
            return self._persistent.is_jti_revoked(jti, now=t)
        with self._lock:
            self._prune(t)
            return jti in self._revoked

    def _prune(self, now: float) -> None:
        expired = [k for k, exp in self._revoked.items() if exp <= now]
        for k in expired:
            del self._revoked[k]

    def reset(self) -> None:
        with self._lock:
            self._revoked.clear()
        if self._persistent is not None:
            self._persistent.reset()


class SlidingWindowRateLimiter:
    """Per-key sliding-window rate limiter returning remaining quota and Retry-After."""

    def __init__(
        self,
        max_requests: int = 60,
        window_seconds: float = 60.0,
        db_path: str | Path | None = None,
        store: PersistentAuthStore | None = None,
    ) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(0.1, window_seconds)
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._persistent = store or (PersistentAuthStore(db_path) if db_path is not None else None)

    def check(self, key: str, now: float | None = None) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        if self._persistent is not None:
            return self._persistent.check_rate_limit(
                key,
                max_requests=self.max_requests,
                window_seconds=self.window_seconds,
                now=now,
            )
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

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
        if self._persistent is not None:
            self._persistent.reset()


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
        self.key_ring.enforce_configured()
        t = int(time.time() if now is None else now)
        ttl = self.default_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            raise AuthTokenError("Token TTL must be positive")
        kid, secret = self.key_ring.get_active()
        header = {"alg": "HS256", "typ": "JWT", "kid": kid}
        payload: dict[str, Any] = {
            "sub": subject,
            "role": role,
            "jurisdictions": jurisdictions or [],
            "case_ids": case_ids or [],
            "iat": t,
            "nbf": t,
            "exp": t + ttl,
            "jti": str(uuid.uuid4()),
        }
        signing_input = (
            f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode())}."
            f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode())}"
        )
        sig = hmac.new(secret, signing_input.encode("ascii"), hashlib.sha256).digest()
        return f"{signing_input}.{_b64url_encode(sig)}"

    def verify_token(self, token: str, now: float | None = None) -> dict[str, Any]:
        self.key_ring.enforce_configured()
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

        if not isinstance(header, dict) or not isinstance(payload, dict):
            raise AuthTokenError("Invalid JWT structure")
        if header.get("alg") != "HS256" or header.get("typ", "JWT") != "JWT":
            raise AuthTokenError("Unsupported JWT algorithm or type")

        kid = header.get("kid")
        if not isinstance(kid, str) or not kid.strip():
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

        nbf = payload.get("nbf")
        if nbf is not None and (not isinstance(nbf, (int, float)) or t + self.leeway_seconds < float(nbf)):
            raise AuthTokenError("Token not yet valid")

        sub = payload.get("sub")
        role = payload.get("role")
        if not isinstance(sub, str) or not sub.strip() or not isinstance(role, str) or not role.strip():
            raise AuthTokenError("Invalid subject or role claims")

        jti = payload.get("jti")
        if not isinstance(jti, str) or not jti.strip() or self.revocation_store.is_revoked(jti, now=t):
            raise AuthTokenError("Token revoked")

        return payload


_default_auth_store = PersistentAuthStore(os.getenv("KSHEMOS_AUTH_DB", ":memory:"))

jwt_auth_service = JWTAuthService(
    key_ring=KeyRing.from_env(),
    revocation_store=JTIRevocationStore(store=_default_auth_store),
)
rate_limiter = SlidingWindowRateLimiter(store=_default_auth_store)
