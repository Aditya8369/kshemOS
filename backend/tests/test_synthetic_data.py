import pytest
from pathlib import Path

from app.synthetic_data.generator import (
    FixtureConfig,
    generate_dataset,
    load_dataset,
    validate_relationships,
    write_dataset,
)
from app.synthetic_data.privacy import validate_dataset, validate_fixture_tree
from app.synthetic_data.cli import _development_only, main


@pytest.fixture(autouse=True)
def synthetic_test_environment(monkeypatch):
    monkeypatch.setenv("KSHEMOS_ENVIRONMENT", "test")
    monkeypatch.setenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "1")


def test_same_seed_and_configuration_are_reproducible():
    config = FixtureConfig(seed=448, size=20)
    assert generate_dataset(config) == generate_dataset(config)


def test_records_are_schema_valid_and_relationships_are_consistent():
    bundle = generate_dataset({"seed": 7, "size": 15})
    data = bundle["data"]
    validate_relationships(data)
    citizen_ids = {item["id"] for item in data["citizens"]}
    incident_ids = {item["id"] for item in data["incidents"]}
    assert all(item["citizen_id"] in citizen_ids for item in data["incidents"])
    assert all(
        item["incident_id"] in incident_ids
        for key in ("transactions", "reports", "evidence", "analyst_actions", "notifications")
        for item in data[key]
    )


def test_generated_contacts_and_account_references_are_reserved():
    data = generate_dataset({"size": 8})["data"]
    assert all(item["email"].endswith("@example.invalid") for item in data["citizens"])
    assert all(item["phone"].startswith("TEST-PHONE-") for item in data["citizens"])
    assert all(item["account_reference"].startswith("TEST-ACCT-") for item in data["transactions"])


def test_generated_payloads_validate_against_real_backend_models():
    bundle = generate_dataset({"seed": 19, "size": 4})
    payloads = bundle["application_payloads"]
    assert len(payloads["citizen_reports"]) >= 4
    assert len(payloads["incident_creates"]) == 4
    assert len(payloads["incidents"]) == 4
    assert len(payloads["transactions"]) >= 4
    assert len(payloads["evidence_items"]) == 4
    assert all(item["status"] == "synthetic_unverified" for item in payloads["evidence_items"])
    assert len(payloads["analyst_actions"]) >= 8
    assert payloads["graph_edges"]
    assert all(
        item["beneficiary_account"].startswith("TEST-ACCT-")
        and item["beneficiary_ifsc"] == "TEST-IFSC-NOT-VALID"
        for item in payloads["transactions"]
    )


def test_privacy_scanner_rejects_non_reserved_email_and_identity_patterns():
    with pytest.raises(ValueError, match="privacy validation"):
        validate_dataset({"note": "contact person@example.com"})
    with pytest.raises(ValueError, match="privacy validation"):
        validate_dataset({"note": "1234 5678 9012"})
    with pytest.raises(ValueError, match="privacy validation"):
        validate_dataset({"note": "Call 9876543210"})


def test_privacy_scanner_rejects_blocklisted_production_identifier():
    with pytest.raises(ValueError, match="production identifier"):
        validate_dataset({"reference": "CASE-REAL-123"}, {"CASE-REAL-123"})


def test_scenarios_create_duplicates_and_incomplete_evidence():
    data = generate_dataset({"seed": 1, "size": 12})["data"]
    assert any(report["is_duplicate"] for report in data["reports"])
    assert any(not item["metadata_complete"] for item in data["evidence"])
    assert any(item["status"] == "delayed" for item in data["notifications"])
    assert data["graph_edges"]
    account_refs = {item["account_reference"] for item in data["graph_nodes"]}
    assert all(
        edge["source"] in account_refs and edge["target"] in account_refs
        for edge in data["graph_edges"]
    )


def test_invalid_distribution_is_rejected():
    with pytest.raises(ValueError, match="sum to 1.0"):
        FixtureConfig.model_validate({"severity_distribution": {"low": 0.2, "high": 0.2}})


def test_cli_fails_closed_when_environment_is_not_explicitly_development(monkeypatch):
    monkeypatch.delenv("KSHEMOS_ENVIRONMENT", raising=False)
    monkeypatch.setenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "1")
    with pytest.raises(SystemExit, match="disabled"):
        _development_only()


def test_cli_rejects_production_environment(monkeypatch):
    monkeypatch.setenv("KSHEMOS_ENVIRONMENT", "production")
    monkeypatch.setenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "1")
    with pytest.raises(SystemExit, match="disabled"):
        _development_only()


def test_generated_bundle_round_trips_and_validates_every_export(tmp_path):
    bundle = generate_dataset({"seed": 448, "size": 5})
    output = tmp_path / "synthetic"
    write_dataset(bundle, output)
    loaded = load_dataset(output / "dataset.json")
    assert loaded == bundle["data"]
    validate_fixture_tree(output)


def test_generator_fails_closed_in_production(monkeypatch):
    monkeypatch.setenv("KSHEMOS_ENVIRONMENT", "production")
    monkeypatch.setenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "1")
    with pytest.raises(RuntimeError, match="disabled"):
        generate_dataset({"size": 1})


def test_demo_simulator_uses_non_dialable_test_caller_identifier():
    backend_root = Path(__file__).resolve().parents[1]
    repository_root = backend_root.parent
    backend_scenarios = (backend_root / "app" / "data" / "simulator_scenarios.py").read_text()
    frontend_scenarios = (repository_root / "frontend" / "src" / "simulatorEngine.js").read_text()
    for source in (backend_scenarios, frontend_scenarios):
        assert "TEST-PHONE-SCENARIO-001" in source
        assert "+91-22-4890-7712" not in source


def test_privacy_scanner_rejects_secret_fields_and_payment_handles():
    with pytest.raises(ValueError, match="sensitive field name"):
        validate_dataset({"api_key": "synthetic-placeholder"})
    with pytest.raises(ValueError, match="UPI handle"):
        validate_dataset({"payment_reference": "someone@oksbi"})
    with pytest.raises(ValueError, match="IFSC-like identifier"):
        validate_dataset({"ifsc": "ABCD0123456"})


def test_fixture_tree_scans_text_and_json_files(tmp_path):
    (tmp_path / "notes.md").write_text("api_key = do-not-commit-this", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsafe fixture content"):
        validate_fixture_tree(tmp_path)


def test_privacy_scanner_does_not_flag_sha256_digests():
    import hashlib

    validate_dataset({"checksum": hashlib.sha256(b"synthetic").hexdigest()})


def test_cli_removes_only_a_marked_generated_directory(tmp_path):
    output = tmp_path / "synthetic"
    write_dataset(generate_dataset({"seed": 4, "size": 2}), output)
    assert main(["remove", str(output)]) == 0
    assert not output.exists()


def test_cli_refuses_to_remove_an_unmarked_directory(tmp_path):
    output = tmp_path / "ordinary-data"
    output.mkdir()
    (output / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit, match="valid synthetic-fixture marker"):
        main(["remove", str(output)])
    assert (output / "keep.txt").is_file()
