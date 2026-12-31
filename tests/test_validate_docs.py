"""Self-contained regression tests: no network or running server required."""
import importlib.util
import json
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "validate_docs.py"
SPEC = importlib.util.spec_from_file_location("validate_docs", MODULE)
validator = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = validator
SPEC.loader.exec_module(validator)

def setup(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("# Start\n\n[guide](docs/guide.md)\n")
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n")
    return tmp_path

def schema():
    return {"paths": {"/api/items/{item_id}": {"post": {"requestBody": {"content": {
        "application/json": {"schema": {"$ref": "#/components/schemas/Item"}}}}}}},
        "components": {"schemas": {"Item": {"type": "object", "required": ["name"],
        "additionalProperties": False, "properties": {"name": {"type": "string"},
        "count": {"type": "integer"}}}}}}

def test_good_links_and_anchors(tmp_path):
    root = setup(tmp_path)
    (root / "README.md").write_text("[guide](docs/guide.md#guide)\n[here](#intro)\n# Intro\n")
    assert validator.check_links(root, validator.markdown_files(root)) == []

def test_missing_file_and_anchor_include_line(tmp_path):
    root = setup(tmp_path)
    (root / "README.md").write_text("[bad](docs/nope.md)\n[bad](docs/guide.md#missing)\n")
    errors = validator.check_links(root, validator.markdown_files(root))
    assert len(errors) == 2
    assert [error.line for error in errors] == [1, 2]

def test_external_links_are_not_fetched(tmp_path):
    root = setup(tmp_path)
    (root / "README.md").write_text("[public](https://example.invalid/missing)\n")
    assert validator.check_links(root, validator.markdown_files(root)) == []

def test_valid_contract_and_illustrative_exemption(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text(
        '\x60\x60\x60api-contract\nPOST /api/items/123\n{"name":"sample","count":2}\n\x60\x60\x60\n'
        '\x60\x60\x60api-illustrative\nPOST /api/nonexistent\n\x60\x60\x60\n'
        '\x60\x60\x60api-contract skip\nPOST /api/nonexistent\n\x60\x60\x60\n')
    assert validator.parse_contracts(root, validator.markdown_files(root), schema()) == []

def test_missing_route_invalid_method_required_and_unknown_field(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text(
        '\x60\x60\x60api-contract\nGET /api/missing\n\x60\x60\x60\n'
        '\x60\x60\x60api-contract\nDELETE /api/items/123\n\x60\x60\x60\n'
        '\x60\x60\x60api-contract\nPOST /api/items/123\n{"unexpected":5}\n\x60\x60\x60\n')
    errors = validator.parse_contracts(root, validator.markdown_files(root), schema())
    assert len(errors) == 4
    assert any("missing" in error.message for error in errors)
    assert any("method" in error.message for error in errors)
    assert any("required" in error.message for error in errors)
    assert any("unknown" in error.message for error in errors)
    assert all(error.line > 0 for error in errors)

def test_invalid_json_and_wrong_type(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text(
        '\x60\x60\x60api-contract\nPOST /api/items/123\n{"name":1}\n\x60\x60\x60\n'
        '\x60\x60\x60api-contract\nPOST /api/items/123\n{invalid}\n\x60\x60\x60\n')
    errors = validator.parse_contracts(root, validator.markdown_files(root), schema())
    assert len(errors) == 2
    assert any("expected string" in e.message for e in errors)
    assert any("invalid JSON" in e.message for e in errors)

def test_opt_in_route_table_detects_missing_method(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text(
        "<!-- api-routes:check -->\n"
        "| Method | Path |\n|---|---|\n"
        "| \x60POST\x60 | \x60/api/items/{item_id}\x60 |\n"
        "| \x60GET\x60 | \x60/api/items/{item_id}\x60 |\n\n")
    errors = validator.check_route_tables(root, validator.markdown_files(root), schema())
    assert len(errors) == 1
    assert errors[0].line == 5
    assert "method" in errors[0].message

def test_cli_with_supplied_openapi(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text('\x60\x60\x60api-contract\nPOST /api/items/1\n{"name":"ok"}\n\x60\x60\x60\n')
    openapi = root / "openapi.json"
    openapi.write_text(json.dumps(schema()))
    assert validator.main(["--root", str(root), "--openapi", str(openapi)]) == 0
    (root / "docs" / "guide.md").write_text('\x60\x60\x60api-contract\nGET /api/not-found\n\x60\x60\x60\n')
    assert validator.main(["--root", str(root), "--openapi", str(openapi)]) == 1

def test_route_table_markers_inside_fences_are_ignored(tmp_path):
    root = setup(tmp_path)
    (root / "docs" / "guide.md").write_text(
        "~~~md\n"
        "<!-- api-routes:check -->\n"
        "| Method | Path |\n|---|---|\n"
        "| POST | /api/fictional |\n"
        "~~~\n"
        "<!-- api-routes:check -->\n"
        "| POST | /api/items/123 |\n"
        "~~~text\n"
        "| GET | /api/fictional |\n"
        "~~~\n"
        "| GET | /api/also-fictional |\n"
        "\n<!-- api-routes:check -->\n"
        "| GET | /api/items/123 |\n"
    )
    errors = validator.check_route_tables(root, validator.markdown_files(root), schema())
    assert len(errors) == 1
    assert errors[0].line == 15
    assert "method" in errors[0].message
