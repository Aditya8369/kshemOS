"""Concurrency, OCC conflict, delta time-travel, bounds, and jurisdiction isolation tests."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.graph_occ_store import GraphVersionConflictError, VersionedFraudGraphStore


def test_occ_stale_version_raises_conflict(tmp_path):
    store = VersionedFraudGraphStore(database_url=f"sqlite:///{tmp_path / 'g1.db'}")
    s1 = store.add_edge_occ(
        source="acct-a",
        target="acct-b",
        relationship_type="UPI_TRANSFER",
        jurisdiction="MH-PUNE",
        case_id="CASE-101",
        expected_version=0,
    )
    assert s1.version == 1

    with pytest.raises(GraphVersionConflictError) as exc_info:
        store.add_edge_occ(
            source="acct-b",
            target="acct-c",
            relationship_type="UPI_TRANSFER",
            jurisdiction="MH-PUNE",
            case_id="CASE-101",
            expected_version=0,
        )
    assert exc_info.value.actual_version == 1


def test_concurrent_reads_and_writes_are_thread_safe(tmp_path):
    store = VersionedFraudGraphStore(database_url=f"sqlite:///{tmp_path / 'g2.db'}")

    def task(i: int):
        if i % 2 == 0:
            return store.add_edge_occ(
                source=f"src-{i}",
                target=f"dst-{i}",
                relationship_type="MULE_HOP",
                jurisdiction="MH-PUNE",
                case_id=f"CASE-{i}",
            ).version
        return store.get_snapshot().version

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(task, range(30)))

    assert len(results) == 30
    assert store.get_snapshot().version == 15


def test_jurisdiction_subgraph_isolation_redacts_foreign_nodes(tmp_path):
    store = VersionedFraudGraphStore(database_url=f"sqlite:///{tmp_path / 'g3.db'}")
    store.add_edge_occ(
        source="pune-mule@okaxis",
        target="pune-hub@okicici",
        relationship_type="UPI_TRANSFER",
        jurisdiction="MH-PUNE",
        case_id="CASE-1",
    )
    store.add_edge_occ(
        source="delhi-mule@ybl",
        target="delhi-hub@sbi",
        relationship_type="UPI_TRANSFER",
        jurisdiction="DL-NEW",
        case_id="CASE-2",
    )

    pune_view = store.project_subgraph(role="officer", jurisdictions={"MH-PUNE"})
    assert len(pune_view["edges"]) == 1
    assert pune_view["edges"][0]["jurisdiction"] == "MH-PUNE"
    node_ids = {n["id"] for n in pune_view["nodes"]}
    assert "pune-mule@okaxis" in node_ids
    assert "delhi-mule@ybl" not in node_ids
    assert any(n.get("redacted") for n in pune_view["nodes"])

    admin_view = store.project_subgraph(role="admin")
    assert len(admin_view["edges"]) == 2


def test_persistence_time_travel_and_bounded_projection(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'g_travel.db'}"
    s1 = VersionedFraudGraphStore(database_url=db_url)
    for i in range(5):
        s1.add_edge_occ(
            source=f"n{i}",
            target=f"n{i + 1}",
            relationship_type="HOP",
            jurisdiction="KA-BLR",
            case_id="CASE-TT",
        )

    # Restart simulation: replay delta log to version 2.
    s2 = VersionedFraudGraphStore(database_url=db_url)
    hist = s2.get_snapshot(as_of_version=2)
    assert hist.version == 2
    assert len(hist.edges) == 2

    bounded = s2.project_subgraph(role="admin", max_edges=2, max_nodes=3)
    assert bounded["truncated"] is True
    assert len(bounded["edges"]) == 2
    assert len(bounded["nodes"]) == 3
    assert len(s2.list_deltas(since_version=2)) == 3
