"""Opt-in isolation for a bounded set of stateful backend tests."""
from contextlib import contextmanager
from copy import deepcopy
from itertools import count
from pathlib import Path
import random
from tempfile import TemporaryDirectory

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--state-order-seed", type=int, default=None,
        help="Shuffle collected tests reproducibly using this seed.",
    )


def pytest_report_header(config):
    seed = config.getoption("--state-order-seed")
    if seed is not None:
        return f"Stateful test order seed: {seed}"


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    seed = config.getoption("--state-order-seed")
    if seed is not None:
        # Sort first so collection order and filesystem enumeration do not
        # influence the permutation. Leave ordinary pytest runs untouched.
        items.sort(key=lambda item: item.nodeid)
        random.Random(seed).shuffle(items)


@pytest.fixture
def scam_state_scope():
    """Fresh model config, history and vocabulary; restore originals on exit."""
    from app.services import scam_detection as scam

    @contextmanager
    def scope():
        with pytest.MonkeyPatch.context() as patch:
            config = {
                "active_version": "v2.0-calibrated-ensemble",
                "available_versions": [
                    "v2.0-calibrated-ensemble", "v1.0-legacy-rules",
                ],
                "thresholds": {
                    "critical": 75, "high": 50, "medium": 25,
                    "inconclusive_min_words": 5, "confidence_cutoff": 0.50,
                },
                "fallback_enabled": True,
                "last_updated_at": 0,
                "history": [{
                    "version": "v2.0-calibrated-ensemble",
                    "action": "deploy", "timestamp": 0,
                    "reason": "Initial activation of calibrated multi-signal risk model",
                }],
            }
            vocabulary = {}
            for document in scam._ALL_DOCS:
                for token in scam._tokenize(document):
                    vocabulary.setdefault(token, len(vocabulary))
            patch.setattr(scam, "_MODEL_CONFIG", deepcopy(config))
            patch.setattr(scam, "_VOCAB", vocabulary.copy())
            patch.setattr(scam, "_CORPUS_VECTORS", [])

            def assert_clean():
                assert scam.get_model_config() == config, "scam configuration/history leaked"
                assert scam._VOCAB == vocabulary, "scam vocabulary leaked"
                assert not scam._CORPUS_VECTORS, "scam corpus cache leaked"

            assert_clean()
            yield assert_clean

    return scope


@pytest.fixture
def isolated_scam_state(scam_state_scope):
    with scam_state_scope() as assert_clean:
        yield assert_clean


@pytest.fixture
def graph_state_scope():
    """Use a fresh in-memory adapter, not a re-seed of a used adapter."""
    from app.data import seed_graph
    from app.services import fraud_graph
    from app.services.graph_store import NetworkXGraphStore

    @contextmanager
    def scope():
        with pytest.MonkeyPatch.context() as patch:
            store = NetworkXGraphStore()
            patch.setenv("GRAPH_BACKEND", "networkx")
            patch.setattr(fraud_graph, "_graph", None)
            patch.setattr(fraud_graph, "_graph_store", store)
            # These sets are imported by reference from seed_graph. Replace
            # both bindings, including the mutable membership caches.
            flagged = {"ACC-1001", "ACC-1008"}
            mules = {"ACC-1002", "ACC-1009"}
            for name, values in (
                ("FLAGGED_ACCOUNTS", flagged),
                ("KNOWN_MULE_ACCOUNTS", mules),
            ):
                fresh = values.copy()
                patch.setattr(seed_graph, name, fresh)
                patch.setattr(fraud_graph, name, fresh)
            patch.setattr(fraud_graph, "HARVESTED_HONEYPOT_ACCOUNTS", set())
            graph = fraud_graph.get_graph_snapshot()
            expected_nodes = set(seed_graph.ACCOUNTS)
            expected_edges = {frozenset((e["source"], e["target"])) for e in seed_graph.EDGES}
            expected_graph = deepcopy(graph)

            def assert_clean():
                for current in (fraud_graph.get_graph_snapshot(), store.load_graph()):
                    assert set(current.nodes) == expected_nodes, "fraud graph nodes leaked"
                    assert {frozenset(edge) for edge in current.edges} == expected_edges, (
                        "fraud graph edges leaked"
                    )
                assert dict(fraud_graph.get_graph_snapshot().nodes(data=True)) == dict(
                    expected_graph.nodes(data=True)
                ), "fraud graph attributes leaked"
                assert fraud_graph.FLAGGED_ACCOUNTS == flagged, "fraud flags leaked"
                assert fraud_graph.KNOWN_MULE_ACCOUNTS == mules, "mule flags leaked"
                assert not fraud_graph.HARVESTED_HONEYPOT_ACCOUNTS, "harvested accounts leaked"

            assert_clean()
            try:
                yield assert_clean
            finally:
                store.close()

    return scope


@pytest.fixture
def isolated_graph_state(graph_state_scope):
    with graph_state_scope() as assert_clean:
        yield assert_clean


@pytest.fixture
def incident_state_scope(tmp_path):
    """Replace incident and coupled runtime state without clearing real databases."""
    from app.services import idempotency, incident_event_bridge as bridge
    from app.services import incident_notifications as notifications, incidents
    from app.services.crdt_sync_engine import CRDTSyncEngine
    from app.services.sla_escalation import SLAEscalationEngine
    from app.services.ws_pubsub_broker import EventBroker

    @contextmanager
    def scope():
        with TemporaryDirectory(dir=tmp_path) as directory, pytest.MonkeyPatch.context() as patch:
            patch.setenv("PERSISTENCE_BACKEND", "memory")
            patch.delenv("DATABASE_URL", raising=False)
            patch.setattr(incidents, "_incidents", {})
            patch.setattr(incidents, "_staffing", dict.fromkeys(incidents.REGIONS, 0))
            patch.setattr(incidents, "_incident_id_counter", count(1))
            patch.setattr(idempotency, "_applied", {})
            patch.setattr(idempotency, "_operation_locks", {})
            patch.setattr(bridge, "_outbox_events", [])
            patch.setattr(bridge, "_last_broadcast_escalation_level", {})
            patch.setattr(bridge, "crdt_sync_engine", CRDTSyncEngine())
            patch.setattr(bridge, "default_event_broker", EventBroker())
            patch.setattr(notifications, "_NOTIFICATIONS", {})
            patch.setattr(notifications, "_OFFICERS", deepcopy(notifications.DEFAULT_OFFICERS))
            patch.setattr(notifications, "_SIMULATE_FAILURES", set())
            patch.setattr(notifications, "_notif_counter", count(1))
            # A private file-backed SQLite database also works when API
            # handlers run in a different thread. Never reset the global SLA DB.
            sla = SLAEscalationEngine(database_url=f"sqlite:///{Path(directory) / 'sla.db'}")
            patch.setattr(bridge, "sla_engine", sla)

            def assert_clean():
                assert not incidents._incidents, "incident records leaked"
                assert incidents._staffing == dict.fromkeys(incidents.REGIONS, 0), "staffing leaked"
                assert not idempotency._applied and not idempotency._operation_locks, "idempotency leaked"
                assert not bridge._outbox_events, "incident outbox leaked"
                assert not bridge._last_broadcast_escalation_level, "escalation cache leaked"
                assert not bridge.crdt_sync_engine._incidents, "CRDT state leaked"
                assert not bridge.crdt_sync_engine._processed_ops, "CRDT replay leaked"
                assert not sla._incidents, "SLA trackers leaked"
                assert not notifications._NOTIFICATIONS, "notification audit leaked"
                assert not notifications._SIMULATE_FAILURES, "notification failures leaked"
                assert notifications._OFFICERS == notifications.DEFAULT_OFFICERS, "officer directory leaked"

            try:
                incidents.reset()
                assert_clean()
                yield assert_clean
            finally:
                # Dispose only the fixture's engine; MonkeyPatch restores
                # the previous bindings even if a test assertion fails.
                sla._engine.dispose()

    return scope


@pytest.fixture
def isolated_incident_state(incident_state_scope, isolated_scam_state):
    with incident_state_scope() as assert_clean:
        yield assert_clean
