"""Route contract verification for reconciled unmounted routers and threat pipeline."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_reconciled_router_endpoints_registered_and_responding():
    routes = {getattr(r, "path", "") for r in app.routes}
    expected_paths = {
        "/api/audio/analyze",
        "/api/packet/compile",
        "/api/currency-batch/watch-ranges",
        "/api/notices/banks",
        "/api/graph-sim/baseline",
        "/api/rat-shield/evaluate",
        "/api/benchmark/suite",
        "/api/simulator/scenarios",
        "/api/telecom/verify",
        "/api/upi/inspect",
        "/api/vernacular/languages",
        "/api/pipeline/correlate",
        "/api/pipeline/proposals",
    }
    missing = expected_paths - routes
    assert not missing, f"Missing expected registered paths: {missing}"

    for get_path in (
        "/api/currency-batch/watch-ranges",
        "/api/notices/banks",
        "/api/graph-sim/baseline",
        "/api/benchmark/suite",
        "/api/simulator/scenarios",
        "/api/vernacular/languages",
        "/api/pipeline/proposals",
    ):
        resp = client.get(get_path)
        assert resp.status_code == 200, f"GET {get_path} failed with {resp.status_code}: {resp.text}"


def test_openapi_contract_matches_registered_api_routes():
    """Ensure registered API routes are represented in the generated OpenAPI contract."""
    schema = app.openapi()
    documented_paths = schema["paths"]

    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/"):
            continue

        assert path in documented_paths, (
            f"API route missing from OpenAPI contract: {path}"
        )

        methods = getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}
        for method in methods:
            operation = documented_paths[path].get(method.lower())
            assert operation is not None, (
                f"{method} {path} missing from OpenAPI contract"
            )
            assert operation.get("responses"), (
                f"{method} {path} has no documented responses"
            )
