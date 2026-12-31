import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "openapi_drift.py"
SPEC = importlib.util.spec_from_file_location("openapi_drift", SCRIPT)
DRIFT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DRIFT)


def operation():
    return {
        "parameters": [],
        "responses": {
            "200": {
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "integer"},
                                "name": {"type": "string"},
                            },
                        }
                    }
                }
            }
        },
    }


def schema(paths):
    return {
        "paths": paths,
        "components": {"schemas": {}},
    }


def test_new_endpoint_is_reported_separately():
    old = schema({"/items": {"get": operation()}})
    new = schema({
        "/items": {"get": operation()},
        "/users": {"get": operation()},
    })

    removed, added, breaking = DRIFT.compare(old, new)

    assert removed == []
    assert added == [("/users", "GET")]
    assert breaking == []


def test_removed_endpoint_is_detected():
    old = schema({"/items": {"get": operation()}})
    new = schema({})

    removed, added, breaking = DRIFT.compare(old, new)

    assert removed == [("/items", "GET")]
    assert added == []
    assert breaking == []


def test_removed_response_property_is_breaking():
    old_operation = operation()
    new_operation = operation()
    del new_operation["responses"]["200"]["content"][
        "application/json"
    ]["schema"]["properties"]["name"]

    old = schema({"/items": {"get": old_operation}})
    new = schema({"/items": {"get": new_operation}})

    _, _, breaking = DRIFT.compare(old, new)

    assert any("response property removed" in item for item in breaking)


def test_new_required_request_property_is_breaking():
    old_operation = operation()
    new_operation = operation()

    old_operation["requestBody"] = {
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                }
            }
        }
    }
    new_operation["requestBody"] = {
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                    "required": ["name"],
                }
            }
        }
    }

    old = schema({"/items": {"post": old_operation}})
    new = schema({"/items": {"post": new_operation}})

    _, _, breaking = DRIFT.compare(old, new)

    assert any("newly required request property" in item for item in breaking)


def test_optional_response_property_addition_is_nonbreaking():
    old_operation = operation()
    new_operation = operation()
    new_operation["responses"]["200"]["content"][
        "application/json"
    ]["schema"]["properties"]["description"] = {"type": "string"}

    old = schema({"/items": {"get": old_operation}})
    new = schema({"/items": {"get": new_operation}})

    _, _, breaking = DRIFT.compare(old, new)

    assert breaking == []
