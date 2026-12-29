"""Unit and API tests for distributed tracing context propagation & span export (#1003)."""

from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import distributed_tracing as tracing_router
from app.services import distributed_tracing as tracing
from app.services.jwt_auth_ratelimit import jwt_auth_service


def test_traceparent_propagation_child_spans_and_redaction():
    tracing.clear_state()
    incoming = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    root = tracing.start_trace(incoming)
    assert root["trace_id"] == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert root["parent_span_id"] == "00f067aa0ba902b7"

    header = tracing.format_traceparent(root)
    assert header.startswith("00-4bf92f3577b34da6a3ce929d0e0e4736-")
    assert header.endswith("-01")

    token = tracing.set_current_trace(root)
    try:
        child = tracing.start_child_span()
        assert child["trace_id"] == root["trace_id"]
        assert child["parent_span_id"] == root["span_id"]

        tracing.record_span(
            child,
            service="api",
            operation="GET /api/incidents",
            status="ok",
            duration_ms=12.5,
            tenant_id="tenant-1",
            attributes={"route": "/api/incidents", "authorization": "Bearer secret"},
        )
    finally:
        tracing.reset_current_trace(token)

    exported = tracing.export_spans(tenant_id="tenant-1", is_admin=False)
    assert len(exported) == 1
    assert "authorization" not in exported[0]["attributes"]
    assert exported[0]["attributes"]["route"] == "/api/incidents"

    # Invalid traceparent generates fresh trace
    fresh = tracing.start_trace("not-valid-traceparent")
    assert len(fresh["trace_id"]) == 32
    assert fresh["parent_span_id"] is None

    # Correlation ID sanitization fallback
    assert tracing.resolve_correlation_id("bad id!!", root) == "badid"
    assert tracing.resolve_correlation_id(None, root) == root["trace_id"]


def test_concurrent_async_tasks_isolate_trace_context():
    async def run_task(tid: str) -> tuple[str, str]:
        tr = tracing.start_trace(f"00-{tid}-00f067aa0ba902b7-01")
        tok = tracing.set_current_trace(tr)
        try:
            await asyncio.sleep(0.01)
            active = tracing.current_trace()
            return tid, active["trace_id"]
        finally:
            tracing.reset_current_trace(tok)

    async def main():
        t1 = "1" * 32
        t2 = "2" * 32
        return await asyncio.gather(run_task(t1), run_task(t2))

    results = asyncio.run(main())
    assert all(expected == actual for expected, actual in results)


def test_spans_export_api_endpoint():
    tracing.clear_state()
    tr = tracing.start_trace()
    tracing.record_span(tr, service="api", operation="ping", tenant_id="t-trace", attributes={"method": "GET"})

    test_app = FastAPI()
    test_app.include_router(tracing_router.router)
    token = jwt_auth_service.issue_token(subject="trace-admin", role="admin")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {token}"})

    resp = client.get("/api/tracing/spans?limit=10")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    assert resp.json()["spans"][0]["trace_id"] == tr["trace_id"]
