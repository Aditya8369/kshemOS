"""HTTP idempotency middleware for critical API operations."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware

from app.security import get_current_principal


@dataclass
class IdempotencyRecord:
    fingerprint: str
    status_code: int
    headers: dict[str, str]
    body: bytes
    expires_at: float


class IdempotencyStore:
    """Thread-safe bounded in-memory idempotency record store."""

    def __init__(self, max_records: int = 10000) -> None:
        self._records: OrderedDict[tuple[str, str], IdempotencyRecord] = OrderedDict()
        self._locks: dict[tuple[str, str], threading.Lock] = {}
        self._guard = threading.Lock()
        self.max_records = max_records

    def acquire(self, key: tuple[str, str]) -> threading.Lock:
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        lock.acquire()
        return lock

    def release(self, key: tuple[str, str], lock: threading.Lock) -> None:
        lock.release()
        with self._guard:
            if not lock.locked() and self._locks.get(key) is lock:
                self._locks.pop(key, None)

    def get(self, key: tuple[str, str]) -> IdempotencyRecord | None:
        now = time.time()
        with self._guard:
            record = self._records.get(key)
            if record is None:
                return None
            if record.expires_at <= now:
                self._records.pop(key, None)
                return None
            self._records.move_to_end(key)
            return record

    def put(self, key: tuple[str, str], record: IdempotencyRecord) -> None:
        with self._guard:
            self._records[key] = record
            self._records.move_to_end(key)
            while len(self._records) > self.max_records:
                self._records.popitem(last=False)

    def reset(self) -> None:
        with self._guard:
            self._records.clear()
            self._locks.clear()


idempotency_store = IdempotencyStore()


def _principal_scope(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    scheme, _, token = auth_header.partition(" ")

    if scheme.lower() != "bearer" or not token.strip():
        return None

    try:
        principal = get_current_principal(
            HTTPAuthorizationCredentials(
                scheme="Bearer",
                credentials=token.strip(),
            )
        )
    except HTTPException:
        return None

    return ":".join((
        principal.tenant_id or "__no_tenant__",
        principal.service_id or "__no_service__",
        principal.officer_id or principal.subject,
    ))


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Replay successful responses for repeated authenticated API requests."""

    def __init__(self, app, store: IdempotencyStore | None = None) -> None:
        super().__init__(app)
        self.store = store or idempotency_store
        self.ttl_seconds = max(
            1,
            int(os.getenv("API_IDEMPOTENCY_TTL_SECONDS", "86400")),
        )

    async def dispatch(self, request: Request, call_next):
        idempotency_key = request.headers.get("Idempotency-Key")

        if not idempotency_key:
            return await call_next(request)

        idempotency_key = idempotency_key.strip()
        if not idempotency_key or len(idempotency_key) > 128:
            return JSONResponse(
                status_code=400,
                content={"error": {
                    "code": "BAD_REQUEST",
                    "message": "Idempotency-Key must contain 1 to 128 characters.",
                }},
            )

        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return await call_next(request)

        principal = _principal_scope(request)
        if principal is None:
            return JSONResponse(
                status_code=401,
                content={"error": {
                    "code": "UNAUTHORIZED",
                    "message": "Authentication is required for idempotent requests.",
                }},
            )

        body = await request.body()
        fingerprint_data = b"\n".join((
            request.method.encode(),
            request.url.path.encode(),
            request.url.query.encode(),
            body,
        ))
        fingerprint = hashlib.sha256(fingerprint_data).hexdigest()

        scoped_key = (principal, idempotency_key)
        lock = self.store.acquire(scoped_key)

        try:
            existing = self.store.get(scoped_key)

            if existing is not None:
                if existing.fingerprint != fingerprint:
                    return JSONResponse(
                        status_code=409,
                        content={"error": {
                            "code": "CONFLICT",
                            "message": "Idempotency-Key was already used with a different request.",
                        }},
                    )

                return Response(
                    content=existing.body,
                    status_code=existing.status_code,
                    headers={
                        **existing.headers,
                        "Idempotency-Replayed": "true",
                    },
                )

            async def receive():
                return {
                    "type": "http.request",
                    "body": body,
                    "more_body": False,
                }

            request._receive = receive
            response = await call_next(request)

            response_body = b""
            async for chunk in response.body_iterator:
                if isinstance(chunk, str):
                    chunk = chunk.encode(response.charset or "utf-8")
                response_body += chunk

            response_headers = {
                name: value
                for name, value in response.headers.items()
                if name.lower() not in {"content-length", "transfer-encoding"}
            }

            if 200 <= response.status_code < 300:
                self.store.put(
                    scoped_key,
                    IdempotencyRecord(
                        fingerprint=fingerprint,
                        status_code=response.status_code,
                        headers=response_headers,
                        body=response_body,
                        expires_at=time.time() + self.ttl_seconds,
                    ),
                )

            return Response(
                content=response_body,
                status_code=response.status_code,
                headers=response_headers,
                media_type=response.media_type,
                background=response.background,
            )
        finally:
            self.store.release(scoped_key, lock)
