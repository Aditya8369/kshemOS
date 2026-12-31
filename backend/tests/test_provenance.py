import pytest
from app.services import provenance as p


@pytest.fixture(autouse=True)
def clean():
    p.reset()
    yield
    p.reset()


def digest(char="a"):
    return char * 64


def test_artifact_lineage():
    first = p.create_artifact("CASE-1", "source", digest(), "analyst")
    second = p.create_artifact(
        "CASE-1", "derived", digest("b"), "analyst",
        [first["artifact_id"]],
    )
    graph = p.get_graph("CASE-1")
    assert len(graph["nodes"]) == 2
    assert graph["edges"][0]["parent_id"] == first["artifact_id"]
    assert p.traverse(second["artifact_id"], "upstream", "CASE-1")[0]["artifact_id"] == first["artifact_id"]


def test_missing_parent_rejected():
    with pytest.raises(p.ProvenanceError):
        p.create_artifact("CASE-1", "derived", digest(), "analyst", ["missing"])


def test_cross_case_parent_rejected():
    first = p.create_artifact("CASE-1", "source", digest(), "analyst")
    with pytest.raises(p.ProvenanceError):
        p.create_artifact("CASE-2", "derived", digest("b"), "analyst", [first["artifact_id"]])


def test_run_records_hashes_and_failure():
    item = p.create_artifact("CASE-1", "source", digest(), "analyst")
    run = p.create_run(
        "CASE-1", "analyzer", "1.0", {"mode": "strict"},
        [item["artifact_id"]], [], "analyst", "failed", "test failure",
    )
    assert run["status"] == "failed"
    assert run["input_hashes"][item["artifact_id"]] == digest()


def test_invalid_run_status_rejected():
    with pytest.raises(p.ProvenanceError):
        p.create_run("CASE-1", "tool", "1", {}, [], [], "analyst", "unknown")


def test_manifest_hash_and_ledger():
    p.create_artifact("CASE-1", "source", digest(), "analyst")
    manifest = p.export_manifest("CASE-1")
    assert len(manifest["manifest_hash"]) == 64
    assert p.verify_ledger()["valid"] is True


def test_event_tampering_detected():
    p.create_artifact("CASE-1", "source", digest(), "analyst")
    p._events[0]["actor"] = "tampered"
    assert p.verify_ledger()["valid"] is False


def test_downstream_lineage():
    first = p.create_artifact("CASE-1", "source", digest(), "analyst")
    second = p.create_artifact("CASE-1", "derived", digest("b"), "analyst", [first["artifact_id"]])
    result = p.traverse(first["artifact_id"], "downstream", "CASE-1")
    assert result[0]["artifact_id"] == second["artifact_id"]


def test_manifest_is_case_scoped():
    p.create_artifact("CASE-1", "source", digest(), "analyst")
    p.create_artifact("CASE-2", "source", digest("b"), "analyst")
    assert len(p.export_manifest("CASE-1")["artifacts"]) == 1


def test_multi_source_transformation_chain_preserves_provenance():
    source_a = p.create_artifact(
        "CASE-3", "source", digest("a"), "analyst"
    )
    source_b = p.create_artifact(
        "CASE-3", "source", digest("b"), "analyst"
    )

    combined = p.create_artifact(
        "CASE-3",
        "combined",
        digest("c"),
        "analyst",
        [source_a["artifact_id"], source_b["artifact_id"]],
    )

    transformed = p.create_artifact(
        "CASE-3",
        "transformed",
        digest("d"),
        "analyst",
        [combined["artifact_id"]],
    )

    graph = p.get_graph("CASE-3")

    assert len(graph["nodes"]) == 4
    assert len(graph["edges"]) == 3

    parent_ids = {
        edge["parent_id"] for edge in graph["edges"]
        if edge["child_id"] == combined["artifact_id"]
    }
    assert parent_ids == {
        source_a["artifact_id"],
        source_b["artifact_id"],
    }

    assert p.traverse(
        transformed["artifact_id"], "upstream", "CASE-3"
    )
    assert p.verify_ledger()["valid"] is True
