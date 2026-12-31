"""Per-principal sliding-window rate-limiting middleware with Retry-After and quota telemetry."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Callable

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware

from app.security import get_current_principal

logger = logging.getLogger("kshemos.rate_limit")

EXCLUDED_PATHS = frozenset({"/", "/health", "/docs", "/openapi.json", "/redoc", "/api/admin/rate-limit/metrics"})


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int
    reset_seconds: int


class RateLimitTelemetry:
    """Bounded telemetry for rate-limit decisions."""

    def __init__(self, max_events: int = 10000) -> None:
        self._lock = threading.Lock()
        self._exceeded_total: dict[tuple[str, str, str], int] = defaultdict(int)
        self._events = deque(maxlen=max_events)

    def record_request(
        self,
        principal_type: str,
        route: str,
        client_key: str,
        allowed: bool,
        algorithm: str = "sliding_window",
    ) -> None:
        client_hash = hashlib.sha256(client_key.encode()).hexdigest()[:12]
        with self._lock:
            self._events.append({
                "timestamp": time.time(),
                "route": route,
                "client": client_hash,
                "allowed": allowed,
            })
            if not allowed:
                self._exceeded_total[(principal_type, route, algorithm)] += 1

    def record_exceeded(self, principal_type: str, route: str, algorithm: str = "sliding_window") -> None:
        with self._lock:
            self._exceeded_total[(principal_type, route, algorithm)] += 1

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._exceeded_total)

    def dashboard_snapshot(self, hours: int = 24) -> dict:
        cutoff = time.time() - hours * 3600
        with self._lock:
            events = [event.copy() for event in self._events if event["timestamp"] >= cutoff]

        endpoints = defaultdict(lambda: {"allowed": 0, "rejected": 0})
        clients = defaultdict(int)
        trends = defaultdict(lambda: {"allowed": 0, "rejected": 0})
        allowed = rejected = 0

        for event in events:
            outcome = "allowed" if event["allowed"] else "rejected"
            endpoints[event["route"]][outcome] += 1
            if event["allowed"]:
                allowed += 1
            else:
                rejected += 1
                clients[event["client"]] += 1

            bucket = time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime(event["timestamp"]))
            trends[bucket][outcome] += 1

        return {
            "period_hours": hours,
            "total_requests": allowed + rejected,
            "allowed": allowed,
            "rejected": rejected,
            "endpoints": dict(endpoints),
            "frequently_throttled_clients": [
                {"client_id": client, "rejected": count}
                for client, count in sorted(clients.items(), key=lambda item: item[1], reverse=True)[:10]
            ],
            "trends": dict(sorted(trends.items())),
        }


class SlidingWindowRateLimiter:
    """Thread-safe, bounded in-memory sliding-window rate limiter."""

    def __init__(
        self,
        requests_limit: int = 100,
        window_seconds: int = 60,
        max_keys: int = 10000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if requests_limit < 1:
            raise ValueError("requests_limit must be >= 1")
        if window_seconds < 1:
            raise ValueError("window_seconds must be >= 1")
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds
        self.max_keys = max(1, max_keys)
        self._clock = clock
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = {}

    def check(self, key: str) -> RateLimitDecision:
        now = self._clock()
        cutoff = now - self.window_seconds

        with self._lock:
            if key not in self._windows and len(self._windows) >= self.max_keys:
                # Evict an arbitrary oldest-inserted key to keep memory bounded
                oldest_key = next(iter(self._windows))
                del self._windows[oldest_key]

            dq = self._windows.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= self.requests_limit:
                oldest = dq[0]
                wait = max(1, math.ceil(oldest + self.window_seconds - now))
                return RateLimitDecision(
                    allowed=False,
                    limit=self.requests_limit,
                    remaining=0,
                    retry_after=wait,
                    reset_seconds=wait,
                )

            dq.append(now)
            remaining = max(0, self.requests_limit - len(dq))
            reset_sec = max(1, math.ceil(dq[0] + self.window_seconds - now)) if dq else self.window_seconds
            return RateLimitDecision(
                allowed=True,
                limit=self.requests_limit,
                remaining=remaining,
                retry_after=0,
                reset_seconds=reset_sec,
            )


def resolve_rate_limit_key(request: Request) -> tuple[str, str]:
    """Resolve a namespaced rate-limit key and principal_type ('principal' or 'ip')."""
    auth_header = request.headers.get("authorization", "")
    if auth_header:
        scheme, _, token = auth_header.partition(" ")
        if scheme.lower() == "bearer" and token.strip():
            try:
                principal = get_current_principal(
                    HTTPAuthorizationCredentials(scheme="Bearer", credentials=token.strip())
                )
                tenant_id = principal.tenant_id or "__no_tenant__"
                service_id = principal.service_id or "__no_service__"
                principal_id = principal.officer_id or principal.subject
                return (
                    f"tenant:{tenant_id}:service:{service_id}:"
                    f"principal:{principal.role}:{principal_id}",
                    "principal",
                )
            except HTTPException:
                pass

    client_host = request.client.host if request.client and request.client.host else "unknown"
    return f"ip:{client_host}", "ip"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware enforcing per-principal / per-IP rate limits."""

    def __init__(
        self,
        app,
        limiter: SlidingWindowRateLimiter | None = None,
        telemetry: RateLimitTelemetry | None = None,
        enabled: bool | None = None,
    ) -> None:
        super().__init__(app)
        if enabled is None:
            enabled = os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {"0", "false", "no"}
        self.enabled = enabled
        if limiter is None:
            req_limit = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
            win_sec = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
            limiter = SlidingWindowRateLimiter(requests_limit=req_limit, window_seconds=win_sec)
        self.limiter = limiter
        self.telemetry = telemetry if telemetry is not None else rate_limit_telemetry

    async def dispatch(self, request: Request, call_next):
        if not self.enabled or request.url.path in EXCLUDED_PATHS:
            return await call_next(request)

        key, principal_type = resolve_rate_limit_key(request)
        key = f"{key}:endpoint:{request.url.path}"
        decision = self.limiter.check(key)

        if not decision.allowed:
            self.telemetry.record_request(
                principal_type, request.url.path, key, allowed=False
            )
            logger.warning(
                "rate_limit_exceeded principal_type=%s path=%s limit=%d retry_after=%d",
                principal_type,
                request.url.path,
                decision.limit,
                decision.retry_after,
            )
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded", "retry_after": decision.retry_after},
                headers={
                    "Retry-After": str(decision.retry_after),
                    "X-RateLimit-Limit": str(decision.limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(decision.reset_seconds),
                },
            )

        response = await call_next(request)
        self.telemetry.record_request(
            principal_type, request.url.path, key, allowed=True
        )
        response.headers["X-RateLimit-Limit"] = str(decision.limit)
        response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
        response.headers["X-RateLimit-Reset"] = str(decision.reset_seconds)
        return response
\n\nrate_limit_telemetry = RateLimitTelemetry()\n