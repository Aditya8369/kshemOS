"""Thread-safe versioned fraud graph store with OCC and jurisdiction subgraph isolation."""

from __future__ import annotations

import copy
import threading
from dataclasses import dataclass, field
from typing import Any


class GraphVersionConflictError(Exception):
    """Raised when an edge/node mutation supplies a stale expected_version."""

    def __init__(self, expected_version: int, actual_version: int) -> None:
        super().__init__(f"Version conflict: expected {expected_version}, actual {actual_version}")
        self.expected_version = expected_version
        self.actual_version = actual_version


@dataclass(frozen=True)
class GraphSnapshot:
    version: int
    nodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    edges: list[dict[str, Any]] = field(default_factory=list)


class VersionedFraudGraphStore:
    """Copy-on-write, lock-guarded graph store with optimistic concurrency and tenant projection."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._version = 0
        self._nodes: dict[str, dict[str, Any]] = {}
        self._edges: list[dict[str, Any]] = []

    def get_snapshot(self) -> GraphSnapshot:
        with self._lock:
            return GraphSnapshot(
                version=self._version,
                nodes=copy.deepcopy(self._nodes),
                edges=copy.deepcopy(self._edges),
            )

    def reset(self) -> None:
        with self._lock:
            self._version = 0
            self._nodes.clear()
            self._edges.clear()

    def add_edge_occ(
        self,
        *,
        source: str,
        target: str,
        relationship_type: str,
        jurisdiction: str,
        case_id: str,
        expected_version: int | None = None,
        confidence: float = 1.0,
        source_engine: str = "manual",
        observed_at: str | None = None,
    ) -> GraphSnapshot:
        """Atomically add nodes + edge if expected_version matches current version."""
        with self._lock:
            if expected_version is not None and expected_version != self._version:
                raise GraphVersionConflictError(expected_version, self._version)

            for node_id in (source, target):
                existing = self._nodes.get(node_id)
                if existing is None:
                    self._nodes[node_id] = {
                        "id": node_id,
                        "jurisdictions": [jurisdiction],
                        "case_ids": [case_id],
                    }
                else:
                    if jurisdiction not in existing["jurisdictions"]:
                        existing["jurisdictions"].append(jurisdiction)
                    if case_id not in existing["case_ids"]:
                        existing["case_ids"].append(case_id)

            self._edges.append(
                {
                    "source": source,
                    "target": target,
                    "relationship_type": relationship_type,
                    "jurisdiction": jurisdiction,
                    "case_id": case_id,
                    "confidence": float(confidence),
                    "source_engine": source_engine,
                    "observed_at": observed_at,
                }
            )
            self._version += 1
            return self.get_snapshot()

    def add_edge_with_retry(
        self,
        *,
        source: str,
        target: str,
        relationship_type: str,
        jurisdiction: str,
        case_id: str,
        confidence: float = 1.0,
        source_engine: str = "threat_pipeline",
        observed_at: str | None = None,
        max_retries: int = 8,
    ) -> tuple[GraphSnapshot, int]:
        """Optimistically add edge using current snapshot version with bounded CAS retry."""
        retries = 0
        for attempt in range(max_retries):
            snap = self.get_snapshot()
            try:
                updated = self.add_edge_occ(
                    source=source,
                    target=target,
                    relationship_type=relationship_type,
                    jurisdiction=jurisdiction,
                    case_id=case_id,
                    expected_version=snap.version,
                    confidence=confidence,
                    source_engine=source_engine,
                    observed_at=observed_at,
                )
                return updated, retries
            except GraphVersionConflictError:
                retries += 1
                if attempt + 1 >= max_retries:
                    raise
        raise GraphVersionConflictError(-1, self._version)

    def project_subgraph(
        self,
        *,
        role: str,
        jurisdictions: set[str] | frozenset[str] = frozenset(),
        case_ids: set[str] | frozenset[str] = frozenset(),
    ) -> dict[str, Any]:
        """Return a consistent snapshot scoped to the principal's jurisdictions/case_ids."""
        snap = self.get_snapshot()
        if role == "admin":
            return {
                "version": snap.version,
                "nodes": list(snap.nodes.values()),
                "edges": snap.edges,
            }

        def _is_authorized_edge(edge: dict[str, Any]) -> bool:
            return edge["jurisdiction"] in jurisdictions or edge["case_id"] in case_ids

        visible_edges = [e for e in snap.edges if _is_authorized_edge(e)]
        visible_node_ids = {e["source"] for e in visible_edges} | {e["target"] for e in visible_edges}

        scoped_nodes: list[dict[str, Any]] = []
        for nid, attrs in snap.nodes.items():
            if nid in visible_node_ids:
                scoped_nodes.append(attrs)
            else:
                scoped_nodes.append(
                    {
                        "id": f"REDACTED-{abs(hash(nid)) % 10000:04d}",
                        "redacted": True,
                        "jurisdictions": [],
                        "case_ids": [],
                    }
                )

        return {
            "version": snap.version,
            "nodes": scoped_nodes,
            "edges": visible_edges,
        }


graph_occ_store = VersionedFraudGraphStore()
