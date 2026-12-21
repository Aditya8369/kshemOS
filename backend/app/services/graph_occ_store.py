"""Transactional versioned fraud graph store with OCC, delta log & bounded subgraph projection."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, create_engine, delete, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.graph_occ_models import (
    FraudGraphDeltaRow,
    FraudGraphEdgeRow,
    FraudGraphMetaRow,
    FraudGraphNodeRow,
)
from app.services.persistence import Base, get_session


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


def _redact_id(node_id: str) -> str:
    digest = hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:6].upper()
    return f"REDACTED-{digest}"


def _edge_to_dict(row: FraudGraphEdgeRow) -> dict[str, Any]:
    return {
        "source": row.source,
        "target": row.target,
        "relationship_type": row.relationship_type,
        "jurisdiction": row.jurisdiction,
        "case_id": row.case_id,
        "confidence": float(row.confidence),
        "source_engine": row.source_engine,
        "observed_at": row.observed_at,
    }


def _apply_edge_to_state(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]], edge: dict[str, Any]) -> None:
    jurisdiction = edge["jurisdiction"]
    case_id = edge["case_id"]
    for node_id in (edge["source"], edge["target"]):
        existing = nodes.get(node_id)
        if existing is None:
            nodes[node_id] = {
                "id": node_id,
                "jurisdictions": [jurisdiction],
                "case_ids": [case_id],
            }
        else:
            if jurisdiction not in existing["jurisdictions"]:
                existing["jurisdictions"].append(jurisdiction)
            if case_id not in existing["case_ids"]:
                existing["case_ids"].append(case_id)
    edges.append(edge)


class VersionedFraudGraphStore:
    """Durable, OCC-guarded fraud graph store with incremental delta replay and bounded projection."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [
            FraudGraphMetaRow.__table__,
            FraudGraphNodeRow.__table__,
            FraudGraphEdgeRow.__table__,
            FraudGraphDeltaRow.__table__,
        ]
        if self._engine is not None:
            Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True
            return
        if not self._schema_ready:
            with self._lock:
                if not self._schema_ready:
                    try:
                        with get_session() as session:
                            Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                    except RuntimeError:
                        self._engine = create_engine(
                            "sqlite:///:memory:",
                            connect_args={"check_same_thread": False},
                            poolclass=StaticPool,
                            future=True,
                        )
                        self._session_factory = sessionmaker(
                            bind=self._engine,
                            autoflush=False,
                            autocommit=False,
                            expire_on_commit=False,
                        )
                        Base.metadata.create_all(bind=self._engine, tables=tables)
                    self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    @staticmethod
    def _ensure_meta(session) -> FraudGraphMetaRow:
        meta = session.get(FraudGraphMetaRow, "default")
        if meta is None:
            meta = FraudGraphMetaRow(graph_id="default", version=0, updated_at=datetime.now(timezone.utc))
            session.add(meta)
            session.flush()
        return meta

    def get_snapshot(self, *, as_of_version: int | None = None) -> GraphSnapshot:
        """Return current snapshot or deterministically replay delta log up to as_of_version."""
        with self._lock, self._open_session() as session:
            meta = self._ensure_meta(session)
            current_version = int(meta.version)

            if as_of_version is not None and as_of_version < current_version:
                if as_of_version < 0:
                    raise ValueError("as_of_version must be >= 0")
                nodes: dict[str, dict[str, Any]] = {}
                edges: list[dict[str, Any]] = []
                deltas = session.execute(
                    select(FraudGraphDeltaRow)
                    .where(FraudGraphDeltaRow.version <= as_of_version)
                    .order_by(FraudGraphDeltaRow.version.asc())
                ).scalars().all()
                for d in deltas:
                    if d.op_type == "ADD_EDGE":
                        _apply_edge_to_state(nodes, edges, dict(d.payload))
                return GraphSnapshot(version=as_of_version, nodes=nodes, edges=edges)

            node_rows = session.execute(select(FraudGraphNodeRow)).scalars().all()
            edge_rows = session.execute(select(FraudGraphEdgeRow).order_by(FraudGraphEdgeRow.id.asc())).scalars().all()
            nodes = {
                r.node_id: {
                    "id": r.node_id,
                    "jurisdictions": list(r.jurisdictions),
                    "case_ids": list(r.case_ids),
                }
                for r in node_rows
            }
            edges = [_edge_to_dict(r) for r in edge_rows]
            return GraphSnapshot(version=current_version, nodes=nodes, edges=edges)

    def reset(self) -> None:
        with self._lock, self._open_session() as session:
            session.execute(delete(FraudGraphEdgeRow))
            session.execute(delete(FraudGraphNodeRow))
            session.execute(delete(FraudGraphDeltaRow))
            meta = self._ensure_meta(session)
            meta.version = 0
            meta.updated_at = datetime.now(timezone.utc)
            session.commit()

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
        """Atomically add nodes + edge and append delta if expected_version matches."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            meta = self._ensure_meta(session)
            actual = int(meta.version)
            if expected_version is not None and expected_version != actual:
                raise GraphVersionConflictError(expected_version, actual)

            next_version = actual + 1
            res = session.execute(
                update(FraudGraphMetaRow)
                .where(and_(FraudGraphMetaRow.graph_id == "default", FraudGraphMetaRow.version == actual))
                .values(version=next_version, updated_at=now)
            )
            if (res.rowcount or 0) != 1:
                session.rollback()
                fresh_meta = self._ensure_meta(session)
                raise GraphVersionConflictError(actual, int(fresh_meta.version))

            for node_id in (source, target):
                node = session.get(FraudGraphNodeRow, node_id)
                if node is None:
                    session.add(
                        FraudGraphNodeRow(
                            node_id=node_id,
                            jurisdictions=[jurisdiction],
                            case_ids=[case_id],
                        )
                    )
                else:
                    j_list = list(node.jurisdictions)
                    c_list = list(node.case_ids)
                    if jurisdiction not in j_list:
                        j_list.append(jurisdiction)
                    if case_id not in c_list:
                        c_list.append(case_id)
                    node.jurisdictions = j_list
                    node.case_ids = c_list

            edge_payload = {
                "source": source,
                "target": target,
                "relationship_type": relationship_type,
                "jurisdiction": jurisdiction,
                "case_id": case_id,
                "confidence": float(confidence),
                "source_engine": source_engine,
                "observed_at": observed_at,
            }
            session.add(
                FraudGraphEdgeRow(
                    source=source,
                    target=target,
                    relationship_type=relationship_type,
                    jurisdiction=jurisdiction,
                    case_id=case_id,
                    confidence=float(confidence),
                    source_engine=source_engine,
                    observed_at=observed_at,
                    created_version=next_version,
                )
            )
            session.add(
                FraudGraphDeltaRow(
                    version=next_version,
                    op_type="ADD_EDGE",
                    payload=edge_payload,
                    committed_at=now,
                )
            )
            session.commit()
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
        max_retries: int = 32,
    ) -> tuple[GraphSnapshot, int]:
        """Optimistically add edge using current version with bounded CAS retry."""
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
        raise GraphVersionConflictError(-1, self.get_snapshot().version)

    def list_deltas(self, *, since_version: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(FraudGraphDeltaRow)
                .where(FraudGraphDeltaRow.version > max(0, since_version))
                .order_by(FraudGraphDeltaRow.version.asc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "version": r.version,
                    "op_type": r.op_type,
                    "payload": dict(r.payload),
                    "committed_at": r.committed_at.isoformat(),
                }
                for r in rows
            ]

    def project_subgraph(
        self,
        *,
        role: str,
        jurisdictions: set[str] | frozenset[str] = frozenset(),
        case_ids: set[str] | frozenset[str] = frozenset(),
        as_of_version: int | None = None,
        max_nodes: int | None = None,
        max_edges: int | None = None,
    ) -> dict[str, Any]:
        """Return a bounded, consistent snapshot scoped to the principal's jurisdictions/case_ids."""
        snap = self.get_snapshot(as_of_version=as_of_version)
        truncated = False

        if role == "admin":
            nodes_out = list(snap.nodes.values())
            edges_out = list(snap.edges)
        else:
            def _is_authorized_edge(edge: dict[str, Any]) -> bool:
                return edge["jurisdiction"] in jurisdictions or edge["case_id"] in case_ids

            edges_out = [e for e in snap.edges if _is_authorized_edge(e)]
            visible_node_ids = {e["source"] for e in edges_out} | {e["target"] for e in edges_out}
            nodes_out = []
            for nid, attrs in snap.nodes.items():
                if nid in visible_node_ids:
                    nodes_out.append(attrs)
                else:
                    nodes_out.append(
                        {
                            "id": _redact_id(nid),
                            "redacted": True,
                            "jurisdictions": [],
                            "case_ids": [],
                        }
                    )

        if max_edges is not None and len(edges_out) > max_edges:
            edges_out = edges_out[: max(0, max_edges)]
            truncated = True
        if max_nodes is not None and len(nodes_out) > max_nodes:
            nodes_out = nodes_out[: max(0, max_nodes)]
            truncated = True

        return {
            "version": snap.version,
            "nodes": nodes_out,
            "edges": edges_out,
            "truncated": truncated,
        }


graph_occ_store = VersionedFraudGraphStore()
