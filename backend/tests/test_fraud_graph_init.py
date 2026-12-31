"""Focused unit tests for thread-safe lazy initialization in fraud_graph."""

import threading
from unittest.mock import patch

import networkx as nx

from app.services import fraud_graph


class _CountingStore:
    def __init__(self):
        self.seed_calls = 0
        self.closed = False
        self._graph = nx.Graph()

    def seed_graph(self, accounts, edges, flagged_accounts, known_mule_accounts):
        self.seed_calls += 1
        for acc in accounts:
            self._graph.add_node(
                acc,
                flagged=acc in flagged_accounts,
                known_mule=acc in known_mule_accounts,
                harvested=False,
            )

    def load_graph(self):
        return self._graph.copy()

    def close(self):
        self.closed = True


def test_cold_start_get_graph_lazily_initializes_store():
    fraud_graph.reset_graph_state()
    store = _CountingStore()

    with patch.object(fraud_graph, "create_graph_store", return_value=store) as factory:
        graph = fraud_graph.get_graph()
        assert graph.number_of_nodes() > 0
        assert factory.call_count == 1
        assert store.seed_calls == 1

    fraud_graph.reset_graph_state(close_store=True)
    assert store.closed is True


def test_concurrent_get_graph_initializes_and_seeds_once():
    fraud_graph.reset_graph_state()
    store = _CountingStore()
    results = []
    errors = []

    def worker():
        try:
            results.append(fraud_graph.get_graph())
        except Exception as exc:  # pragma: no cover - test assertion catches errors
            errors.append(exc)

    with patch.object(fraud_graph, "create_graph_store", return_value=store) as factory:
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert len(results) == 8
        assert factory.call_count == 1
        assert store.seed_calls == 1

    fraud_graph.reset_graph_state()
