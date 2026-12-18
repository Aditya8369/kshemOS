from app.services import distributed_tracing as tracing


def setup_function():
    tracing.clear_state()


def test_traceparent_validation_and_context():
    valid = "00-1234567890abcdef1234567890abcdef-1234567890abcdef-01"
    parsed = tracing.parse_traceparent(valid)
    assert parsed["trace_id"] == "1234567890abcdef1234567890abcdef"
    assert tracing.parse_traceparent("invalid") is None
    assert tracing.parse_traceparent("00-" + "0" * 32 + "-" + "1" * 16 + "-01") is None


def test_trace_parent_is_preserved_and_span_is_new():
    parent = "00-1234567890abcdef1234567890abcdef-1234567890abcdef-01"
    trace = tracing.start_trace(parent)
    assert trace["trace_id"] == "1234567890abcdef1234567890abcdef"
    assert trace["span_id"] != "1234567890abcdef"
    assert trace["parent_span_id"] == "1234567890abcdef"


def test_sensitive_attributes_are_excluded():
    trace = tracing.start_trace()
    tracing.record_span(
        trace, service="api", operation="GET",
        attributes={
            "route": "/api/incidents",
            "password": "secret",
            "token": "secret",
            "body": "private evidence",
        },
    )
    result = tracing.search_traces(tenant_id=None)
    assert len(result) == 1
    assert result[0]["attributes"] == {"route": "/api/incidents"}


def test_trace_search_is_tenant_scoped():
    trace = tracing.start_trace()
    tracing.record_span(trace, service="api", operation="GET", tenant_id="tenant-a")
    assert len(tracing.search_traces(tenant_id="tenant-a")) == 1
    assert tracing.search_traces(tenant_id="tenant-b") == []
    assert len(tracing.search_traces(tenant_id=None, is_admin=True)) == 1


def test_dependency_health_reports_observed_errors():
    trace = tracing.start_trace()
    tracing.record_span(trace, service="api", operation="GET", status="error")
    services = tracing.dependency_health()["services"]
    api = next(item for item in services if item["service"] == "api")
    assert api["requests_5m"] == 1
    assert api["health"] == "unhealthy"
