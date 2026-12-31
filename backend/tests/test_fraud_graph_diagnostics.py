"""Tests for fraud graph cycle-detection diagnostics, hub centrality, and deterministic exports."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import networkx as nx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.graph import router as graph_router
from app.services import fraud_graph
from app.services.fraud_graph import (
    compute_hub_centrality,
    detect_bounded_cycles,
    export_deterministic_subgraph,
    get_neighborhood_diagnostics,
    get_graph_snapshot,
)

ANALYST_TOKEN = "fRaUd_GrApH_AnAlYsT_ToKeN_2026_XyZ"


@pytest.fixture(autouse=True)
def _graph_auth_env(monkeypatch):
    monkeypatch.setenv("FRAUD_GRAPH_ANALYST_TOKENS", json.dumps({ANALYST_TOKEN: "ANALYST-001"}))


def _build_cycle_graph() -> nx.Graph:
    g = nx.Graph()
    g.add_edge("ACC-B", "ACC-A", relationship_type="transfer", edge_id="E-1")
    g.add_edge("ACC-C", "ACC-B", relationship_type="transfer", edge_id="E-2")
    g.add_edge("ACC-A", "ACC-C", relationship_type="transfer", edge_id="E-3")
    g.add_edge("ACC-C", "ACC-D", relationship_type="device_share", edge_id="E-4")
    return g


def test_cycle_detection_simple_and_canonical():
    g = _build_cycle_graph()
    cycles, truncated = detect_bounded_cycles(g, max_depth=4)
    assert truncated is False
    assert len(cycles) == 1
    assert cycles[0]["accounts"] == ["ACC-A", "ACC-B", "ACC-C"]
    assert cycles[0]["length"] == 3
    assert cycles[0]["classification"] == "structural_cycle"


def test_cycle_detection_acyclic_empty_and_self_loop():
    empty = nx.Graph()
    assert detect_bounded_cycles(empty) == ([], False)

    acyclic = nx.Graph()
    acyclic.add_edge("N1", "N2")
    acyclic.add_edge("N2", "N3")
    assert detect_bounded_cycles(acyclic) == ([], False)

    self_loop = nx.Graph()
    self_loop.add_edge("N1", "N1", relationship_type="self_transfer", edge_id="E-SELF")
    cycles, _ = detect_bounded_cycles(self_loop)
    assert len(cycles) == 1
    assert cycles[0]["accounts"] == ["N1"]


def test_cycle_detection_overlapping_and_bounded():
    g = nx.Graph()
    # Two triangles sharing edge B-C
    for u, v in [("A", "B"), ("B", "C"), ("C", "A"), ("B", "D"), ("D", "C")]:
        g.add_edge(u, v)
    cycles, truncated = detect_bounded_cycles(g, max_depth=4, max_cycles=1)
    assert truncated is True
    assert len(cycles) == 1


def test_hub_centrality_and_tie_breaking():
    g = nx.Graph()
    g.add_edge("HUB", "A")
    g.add_edge("HUB", "B")
    g.add_edge("HUB", "C")
    centrality = compute_hub_centrality(g)
    assert centrality[0]["account_id"] == "HUB"
    assert centrality[0]["degree"] == 3
    assert centrality[0]["normalized_centrality"] == 1.0
    # Tie-breaking by account_id ascending
    assert [c["account_id"] for c in centrality[1:]] == ["A", "B", "C"]

    single = nx.Graph()
    single.add_node("SOLO")
    assert compute_hub_centrality(single) == [{"account_id": "SOLO", "degree": 0, "normalized_centrality": 0.0}]
    assert compute_hub_centrality(nx.Graph()) == []


def test_deterministic_export_insertion_order_independent():
    g1 = nx.Graph()
    g1.add_edge("ACC-2", "ACC-1", relationship_type="transfer", edge_id="E-1")
    g1.add_edge("ACC-3", "ACC-2", relationship_type="transfer", edge_id="E-2")
    g1.add_edge("ACC-1", "ACC-3", relationship_type="transfer", edge_id="E-3")

    g2 = nx.Graph()
    g2.add_edge("ACC-1", "ACC-3", relationship_type="transfer", edge_id="E-3")
    g2.add_edge("ACC-3", "ACC-2", relationship_type="transfer", edge_id="E-2")
    g2.add_edge("ACC-2", "ACC-1", relationship_type="transfer", edge_id="E-1")

    exp1 = export_deterministic_subgraph("ACC-1", max_depth=2, graph=g1)
    exp2 = export_deterministic_subgraph("ACC-1", max_depth=2, graph=g2)
    assert json.dumps(exp1, sort_keys=True) == json.dumps(exp2, sort_keys=True)
    assert [n["id"] for n in exp1["nodes"]] == ["ACC-1", "ACC-2", "ACC-3"]
    node_ids = {n["id"] for n in exp1["nodes"]}
    for edge in exp1["edges"]:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids


def test_graph_snapshots_isolate_concurrent_callers(monkeypatch):
    shared_graph = nx.Graph()
    shared_graph.add_node("root", metadata={"events": ["created"]})
    monkeypatch.setattr(fraud_graph, "_graph", shared_graph)

    with ThreadPoolExecutor(max_workers=8) as executor:
        snapshots = list(executor.map(lambda _: get_graph_snapshot(), range(16)))

    snapshots[0].add_node("caller-only")
    snapshots[0].nodes["root"]["metadata"]["events"].append("caller-only")
    legacy_graph = fraud_graph.get_graph()
    legacy_graph.add_node("legacy-caller-only")

    assert set(shared_graph.nodes) == {"root"}
    assert shared_graph.nodes["root"]["metadata"]["events"] == ["created"]
    for snapshot in snapshots[1:]:
        assert set(snapshot.nodes) == {"root"}
        assert snapshot.nodes["root"]["metadata"]["events"] == ["created"]


def test_graph_diagnostics_and_export_api(monkeypatch):
    g = _build_cycle_graph()
    monkeypatch.setattr("app.services.fraud_graph.get_graph_snapshot", lambda: g)

    app = FastAPI()
    app.include_router(graph_router)
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {ANALYST_TOKEN}"}

    assert client.get("/api/graph/ACC-A/diagnostics").status_code == 401
    assert client.get("/api/graph/ACC-A/diagnostics?max_depth=0", headers=headers).status_code == 422

    diag = client.get("/api/graph/ACC-A/diagnostics?max_depth=2", headers=headers)
    assert diag.status_code == 200
    assert diag.json()["account_found"] is True
    assert len(diag.json()["cycles"]) == 1

    exp = client.get("/api/graph/ACC-A/export?max_depth=2", headers=headers)
    assert exp.status_code == 200
    assert exp.json()["schema_version"] == "1.0"
    assert len(exp.json()["nodes"]) == 4

    missing = client.get("/api/graph/NON-EXISTENT/export", headers=headers)
    assert missing.status_code == 200
    assert missing.json()["account_found"] is False
    assert missing.json()["nodes"] == []
