"""Regression checks for test-only singleton scopes and reproducible ordering."""
from pathlib import Path
import subprocess
import sys

import pytest

from app.services import fraud_graph, incidents, scam_detection


def test_incident_scope_detects_deliberate_leak_and_starts_fresh(incident_state_scope, isolated_scam_state):
    original = incidents._incidents
    with incident_state_scope() as assert_clean:
        incident = incidents.create_incident(category="other", description="Synthetic test", now=1000)
        assert incident["id"] == "INC-0001"
        incidents.set_staffing("East Zone", 3)
        with pytest.raises(AssertionError, match="incident records leaked"):
            assert_clean()
    assert incidents._incidents is original
    with incident_state_scope() as assert_clean:
        assert_clean()
        assert incidents.create_incident(category="other", description="Synthetic test", now=1000)["id"] == "INC-0001"


def test_graph_scope_detects_mutation_and_discards_adapter(graph_state_scope):
    original = fraud_graph._graph_store
    with graph_state_scope() as assert_clean:
        with fraud_graph.mutate_graph() as graph:
            graph.add_node("TEST-ISOLATION-NODE")
            fraud_graph._get_store().upsert_account("TEST-ISOLATION-NODE", flagged=True)
            fraud_graph.FLAGGED_ACCOUNTS.add("TEST-ISOLATION-NODE")
        with pytest.raises(AssertionError, match="fraud graph nodes leaked"):
            assert_clean()
    assert fraud_graph._graph_store is original
    with graph_state_scope() as assert_clean:
        assert_clean()
        assert "TEST-ISOLATION-NODE" not in fraud_graph.get_graph_snapshot()
        assert "TEST-ISOLATION-NODE" not in fraud_graph._get_store().load_graph()
        assert "TEST-ISOLATION-NODE" not in fraud_graph.FLAGGED_ACCOUNTS


def test_scam_scope_detects_nested_config_and_cache_leak(scam_state_scope):
    original = scam_detection._MODEL_CONFIG
    with scam_state_scope() as assert_clean:
        scam_detection.update_model_config(thresholds={"critical": 91}, fallback_enabled=False)
        scam_detection.rollback_model()
        scam_detection.known_scam_similarity("syntheticunseenword")
        with pytest.raises(AssertionError, match="scam configuration/history leaked"):
            assert_clean()
    assert scam_detection._MODEL_CONFIG is original
    with scam_state_scope() as assert_clean:
        assert_clean()
        assert scam_detection.get_model_config()["active_version"] == "v2.0-calibrated-ensemble"
        assert len(scam_detection.get_model_config()["history"]) == 1
        assert "syntheticunseenword" not in scam_detection._VOCAB


def test_fixture_scope_restores_state_after_exception(scam_state_scope):
    original = scam_detection._MODEL_CONFIG
    with pytest.raises(RuntimeError, match="deliberate"):
        with scam_state_scope():
            scam_detection.rollback_model()
            raise RuntimeError("deliberate")
    assert scam_detection._MODEL_CONFIG is original


def test_seeded_collection_is_reproducible_and_changes_order(tmp_path):
    # Run the real pytest hook in a tiny independent suite. No application
    # import, pytest plugin dependency, or machine-specific path is required.
    (tmp_path / "conftest.py").write_text(
        Path(__file__).with_name("conftest.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "test_sample.py").write_text(
        "\n".join(f"def test_case_{i:02d}(): pass" for i in range(12)),
        encoding="utf-8",
    )

    def collect(seed=None):
        args = [sys.executable, "-m", "pytest", "--collect-only", "-q"]
        if seed is not None:
            args += ["--state-order-seed", str(seed)]
        result = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr
        return [line for line in result.stdout.splitlines() if line.startswith("test_sample.py::")]

    baseline = collect()
    first = collect(17)
    assert len(baseline) == len(first) == 12
    assert first == collect(17)
    second = collect(73)
    assert first != second
    assert sorted(first) == sorted(second) == sorted(baseline)
