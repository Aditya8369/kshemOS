import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.routers import csp_reporting
from app.routers.csp_reporting import (
    MAX_BATCH_REPORTS,
    MAX_REPORT_BYTES,
    MAX_STORED_REPORTS,
    _strip_query,
)
from app.security import Principal, get_current_principal


def _make_app() -> FastAPI:
    app = FastAPI()
    app.include_router(csp_reporting.router)
    return app


@pytest.fixture(autouse=True)
def _isolated_csp_state():
    csp_reporting.reset_reports()
    yield
    csp_reporting.reset_reports()


@pytest.fixture
def admin_client():
    app = _make_app()
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="admin", subject="ADMIN-TEST", officer_id="ADMIN-TEST"
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_strip_query_removes_sensitive_params():
    assert (
        _strip_query("https://kshemos.example/callback?token=secret&otp=1234")
        == "https://kshemos.example/callback"
    )
    assert _strip_query("") == ""


def test_strip_query_removes_userinfo_fragments_and_preserves_port_and_ipv6():
    assert (
        _strip_query("https://alice:s3cr3t@kshemos.example:8443/app.js?sig=1#frag")
        == "https://kshemos.example:8443/app.js"
    )
    assert (
        _strip_query("http://[::1]:8080/static/bundle.js?v=2")
        == "http://[::1]:8080/static/bundle.js"
    )
    assert (
        _strip_query("//user:pass@cdn.kshemos.example/widget.js?key=1")
        == "//cdn.kshemos.example/widget.js"
    )


def test_strip_query_collapses_opaque_schemes_and_handles_malformed_uris():
    assert _strip_query("data:text/html,<script>alert(1)</script>") == "data"
    assert (
        _strip_query("blob:https://kshemos.example/550e8400-e29b-41d4-a716-446655440000")
        == "blob"
    )
    assert _strip_query("javascript:void(0)") == "javascript"
    assert _strip_query("file:///etc/passwd") == "file"
    assert _strip_query("inline") == "inline"
    assert _strip_query("http://[::1") == ""
    assert _strip_query("https://kshemos.example:99999/path") == ""
    assert (
        _strip_query("https://kshemos.example/path\r\nX-Injected: 1?token=abc")
        == "https://kshemos.example/pathX-Injected: 1"
    )


def test_ingest_legacy_csp_report_and_admin_listing(admin_client):
    resp = admin_client.post(
        "/api/security/csp-report",
        headers={"Content-Type": "application/csp-report"},
        json={
            "csp-report": {
                "violated-directive": "script-src 'self'\r\n",
                "effective-directive": "script-src",
                "blocked-uri": "https://user:pw@evil.example/a.js?secret=1",
                "document-uri": "https://kshemos.example/portal?otp=9999#top",
                "disposition": "Report",
            }
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"accepted": True, "ingested": 1}

    listing = admin_client.get("/api/security/csp-report")
    assert listing.status_code == 200
    body = listing.json()
    assert body["count"] == 1
    report = body["reports"][0]
    assert report["violated_directive"] == "script-src 'self'"
    assert report["effective_directive"] == "script-src"
    assert report["blocked_uri"] == "https://evil.example/a.js"
    assert report["document_uri"] == "https://kshemos.example/portal"
    assert report["disposition"] == "report"
    assert report["received_at"]


def test_ingest_reporting_api_v1_batch(admin_client):
    resp = admin_client.post(
        "/api/security/csp-report",
        headers={"Content-Type": "application/reports+json"},
        json=[
            {"type": "deprecation", "body": {"id": "ignored"}},
            {
                "type": "csp-violation",
                "body": {
                    "effectiveDirective": "img-src",
                    "blockedURL": "data:image/svg+xml;base64,PHN2Zz4=",
                    "documentURL": "https://kshemos.example/case?session=xyz",
                    "disposition": "enforce",
                },
            },
        ],
    )
    assert resp.status_code == 200
    assert resp.json() == {"accepted": True, "ingested": 1}

    reports = admin_client.get("/api/security/csp-report").json()["reports"]
    assert len(reports) == 1
    assert reports[0]["violated_directive"] == "img-src"
    assert reports[0]["effective_directive"] == "img-src"
    assert reports[0]["blocked_uri"] == "data"
    assert reports[0]["document_uri"] == "https://kshemos.example/case"
    assert reports[0]["disposition"] == "enforce"


def test_rejects_oversized_and_malformed_payloads(admin_client):
    oversized = b'{"csp-report":{"violated-directive":"' + (b"a" * MAX_REPORT_BYTES) + b'"}}'
    resp_big = admin_client.post(
        "/api/security/csp-report",
        content=oversized,
        headers={"Content-Type": "application/csp-report"},
    )
    assert resp_big.status_code == 413

    resp_bad_cl = admin_client.post(
        "/api/security/csp-report",
        content=b"{}",
        headers={"Content-Length": "not-a-number"},
    )
    assert resp_bad_cl.status_code == 400

    resp_empty = admin_client.post("/api/security/csp-report", content=b"   ")
    assert resp_empty.status_code == 400

    resp_bad_utf8 = admin_client.post("/api/security/csp-report", content=b"\xff\xfe")
    assert resp_bad_utf8.status_code == 400

    resp_bad_json = admin_client.post("/api/security/csp-report", content=b"{invalid")
    assert resp_bad_json.status_code == 400

    resp_missing = admin_client.post("/api/security/csp-report", json={"other": {}})
    assert resp_missing.status_code == 400

    resp_empty_report = admin_client.post("/api/security/csp-report", json={"csp-report": {}})
    assert resp_empty_report.status_code == 400

    resp_non_str = admin_client.post(
        "/api/security/csp-report",
        json={"csp-report": {"violated-directive": ["script-src"]}},
    )
    assert resp_non_str.status_code == 400

    resp_empty_batch = admin_client.post("/api/security/csp-report", json=[])
    assert resp_empty_batch.status_code == 400

    resp_too_many = admin_client.post(
        "/api/security/csp-report",
        json=[
            {"type": "csp-violation", "body": {"effectiveDirective": "script-src"}}
            for _ in range(MAX_BATCH_REPORTS + 1)
        ],
    )
    assert resp_too_many.status_code == 400


def test_list_csp_reports_requires_admin_role():
    app = _make_app()
    client = TestClient(app)

    # Unauthenticated request is rejected
    assert client.get("/api/security/csp-report").status_code == 401

    # Non-admin authenticated officer is rejected
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    assert client.get("/api/security/csp-report").status_code == 403

    # Admin is allowed
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="admin", subject="ADMIN-1", officer_id="ADMIN-1"
    )
    assert client.get("/api/security/csp-report").status_code == 200
    app.dependency_overrides.clear()


def test_ring_buffer_bound_limit_param_and_copy_isolation(admin_client):
    total_to_send = MAX_STORED_REPORTS + 25
    for idx in range(total_to_send):
        r = admin_client.post(
            "/api/security/csp-report",
            json={
                "csp-report": {
                    "violated-directive": f"script-src-{idx}",
                    "blocked-uri": f"https://cdn.kshemos.example/s{idx}.js",
                }
            },
        )
        assert r.status_code == 200

    default_resp = admin_client.get("/api/security/csp-report").json()
    assert default_resp["count"] == MAX_STORED_REPORTS
    assert len(default_resp["reports"]) == 50
    assert default_resp["reports"][-1]["violated_directive"] == f"script-src-{total_to_send - 1}"

    limited_resp = admin_client.get("/api/security/csp-report?limit=5").json()
    assert len(limited_resp["reports"]) == 5
    assert limited_resp["reports"][0]["violated_directive"] == f"script-src-{total_to_send - 5}"

    # Invalid limit rejected by FastAPI validation
    assert admin_client.get("/api/security/csp-report?limit=0").status_code == 422
    assert (
        admin_client.get(f"/api/security/csp-report?limit={MAX_STORED_REPORTS + 1}").status_code
        == 422
    )

    # Returned dicts are isolated from internal storage
    first_read = csp_reporting.list_csp_reports(
        limit=1,
        _principal=Principal(role="admin", subject="ADMIN-1", officer_id="ADMIN-1"),
    )
    first_read["reports"][0]["violated_directive"] = "TAMPERED"
    second_read = csp_reporting.list_csp_reports(
        limit=1,
        _principal=Principal(role="admin", subject="ADMIN-1", officer_id="ADMIN-1"),
    )
    assert second_read["reports"][0]["violated_directive"] != "TAMPERED"

def test_rejects_oversized_chunked_stream_and_remaining_batch_edge_cases(admin_client):
    # Generator body forces Transfer-Encoding: chunked (no Content-Length header)
    def _oversized_chunks():
        yield b'{"csp-report":{"violated-directive":"'
        yield b"a" * (MAX_REPORT_BYTES // 2)
        yield b"b" * (MAX_REPORT_BYTES // 2 + 64)
        yield b'"}}'

    resp_stream = admin_client.post(
        "/api/security/csp-report",
        content=_oversized_chunks(),
        headers={"Content-Type": "application/csp-report"},
    )
    assert resp_stream.status_code == 413

    assert (
        admin_client.post(
            "/api/security/csp-report",
            content=b"{}",
            headers={"Content-Length": "-1"},
        ).status_code
        == 400
    )
    assert admin_client.post("/api/security/csp-report", json=["not-an-object"]).status_code == 400
    assert (
        admin_client.post(
            "/api/security/csp-report",
            json=[{"type": "csp-violation", "body": "not-an-object"}],
        ).status_code
        == 400
    )
    assert (
        admin_client.post(
            "/api/security/csp-report",
            json=[{"type": "deprecation", "body": {"id": "ignored"}}],
        ).status_code
        == 400
    )
    assert admin_client.post("/api/security/csp-report", json="raw-string").status_code == 400    