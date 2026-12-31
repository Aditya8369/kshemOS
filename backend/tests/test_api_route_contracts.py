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


def test_openapi_contract_has_valid_schema_references_and_unique_operations():
    """Detect broken schema references and duplicate operation IDs."""
    schema = app.openapi()
    component_schemas = schema.get("components", {}).get("schemas", {})
    operation_ids = set()

    def validate_references(value, location):
        if isinstance(value, dict):
            ref = value.get("$ref")
            if ref and ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                assert name in component_schemas, (
                    f"Broken schema reference {ref} at {location}"
                )

            for key, nested in value.items():
                validate_references(nested, f"{location}.{key}")

        elif isinstance(value, list):
            for index, nested in enumerate(value):
                validate_references(nested, f"{location}[{index}]")

    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method.lower() not in {
                "get", "post", "put", "patch", "delete", "options", "head"
            }:
                continue

            operation_id = operation.get("operationId")
            assert operation_id, f"Missing operationId: {method.upper()} {path}"
            assert operation_id not in operation_ids, (
                f"Duplicate operationId: {operation_id}"
            )
            operation_ids.add(operation_id)

            validate_references(
                operation,
                f"{method.upper()} {path}",
            )
