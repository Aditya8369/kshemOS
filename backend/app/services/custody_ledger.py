"""Thread-safe persistent SHA-256 chain-of-custody ledger with checkpoints & Merkle proofs."""

from __future__ import annotations

import copy
import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.custody_ledger_models import (
    CustodyArtifactRow,
    CustodyCheckpointRow,
    CustodyEntryRow,
)
from app.services.persistence import Base, get_session


@dataclass(frozen=True)
class CustodyEvent:
    index: int
    timestamp: str
    action: str
    actor: str
    recipient: str
    artifact_sha256: str
    prev_hash: str
    event_hash: str


def compute_sha256(content: bytes) -> str:
    """Compute hex SHA-256 digest of raw artifact bytes."""
    return hashlib.sha256(content).hexdigest()


def _hash_pair(left: str, right: str) -> str:
    return hashlib.sha256(f"{left}:{right}".encode("utf-8")).hexdigest()


def compute_merkle_root(leaves: list[str]) -> str:
    if not leaves:
        return "0" * 64
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def verify_inclusion_proof(leaf_hash: str, proof: list[dict[str, str]], merkle_root: str) -> bool:
    current = leaf_hash
    for step in proof:
        sibling = step["hash"]
        if step["position"] == "left":
            current = _hash_pair(sibling, current)
        else:
            current = _hash_pair(current, sibling)
    return current == merkle_root


def _hash_event(
    index: int,
    timestamp: str,
    action: str,
    actor: str,
    recipient: str,
    artifact_sha256: str,
    prev_hash: str,
) -> str:
    payload = json.dumps(
        {
            "index": index,
            "timestamp": timestamp,
            "action": action,
            "actor": actor,
            "recipient": recipient,
            "artifact_sha256": artifact_sha256,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class EvidenceVaultLedger:
    """Thread-safe persistent evidence vault with hash-chained custody events & Merkle proofs."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._artifacts: dict[str, dict] = {}
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [CustodyArtifactRow.__table__, CustodyEntryRow.__table__, CustodyCheckpointRow.__table__]
        if self._engine is not None and self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            if self._engine is not None:
                Base.metadata.create_all(bind=self._engine, tables=tables)
            else:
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

    def _load_record(self, artifact_id: str) -> dict:
        if artifact_id in self._artifacts:
            return self._artifacts[artifact_id]
        with self._open_session() as session:
            art = session.get(CustodyArtifactRow, artifact_id)
            if art is None:
                raise KeyError(f"Unknown artifact_id: {artifact_id}")
            rows = session.execute(
                select(CustodyEntryRow)
                .where(CustodyEntryRow.artifact_id == artifact_id)
                .order_by(CustodyEntryRow.event_index.asc())
            ).scalars().all()
            record = {
                "artifact_id": art.artifact_id,
                "filename": art.filename,
                "artifact_sha256": art.artifact_sha256,
                "size_bytes": art.size_bytes,
                "events": [
                    {
                        "index": r.event_index,
                        "timestamp": r.timestamp,
                        "action": r.action,
                        "actor": r.actor,
                        "recipient": r.recipient,
                        "artifact_sha256": r.artifact_sha256,
                        "prev_hash": r.prev_hash,
                        "event_hash": r.event_hash,
                    }
                    for r in rows
                ],
            }
            self._artifacts[artifact_id] = record
            return record

    def intake_artifact(self, filename: str, content: bytes, actor: str) -> dict:
        artifact_id = str(uuid.uuid4())
        digest = compute_sha256(content)
        now = datetime.now(timezone.utc)
        ts = now.isoformat()
        prev_hash = "0" * 64
        event_hash = _hash_event(0, ts, "INTAKE", actor, actor, digest, prev_hash)
        event = CustodyEvent(
            index=0,
            timestamp=ts,
            action="INTAKE",
            actor=actor,
            recipient=actor,
            artifact_sha256=digest,
            prev_hash=prev_hash,
            event_hash=event_hash,
        )
        record = {
            "artifact_id": artifact_id,
            "filename": filename,
            "artifact_sha256": digest,
            "size_bytes": len(content),
            "events": [asdict(event)],
        }
        with self._lock, self._open_session() as session:
            session.add(
                CustodyArtifactRow(
                    artifact_id=artifact_id,
                    filename=filename,
                    artifact_sha256=digest,
                    size_bytes=len(content),
                    created_at=now,
                )
            )
            session.add(
                CustodyEntryRow(
                    artifact_id=artifact_id,
                    event_index=0,
                    timestamp=ts,
                    action="INTAKE",
                    actor=actor,
                    recipient=actor,
                    artifact_sha256=digest,
                    prev_hash=prev_hash,
                    event_hash=event_hash,
                )
            )
            session.commit()
            self._artifacts[artifact_id] = record
            return copy.deepcopy(record)

    def transfer_custody(
        self, artifact_id: str, actor: str, recipient: str, action: str = "TRANSFER"
    ) -> dict:
        with self._lock:
            record = self._load_record(artifact_id)
            events = record["events"]
            last = events[-1]
            idx = len(events)
            ts = datetime.now(timezone.utc).isoformat()
            event_hash = _hash_event(
                idx,
                ts,
                action,
                actor,
                recipient,
                record["artifact_sha256"],
                last["event_hash"],
            )
            event = CustodyEvent(
                index=idx,
                timestamp=ts,
                action=action,
                actor=actor,
                recipient=recipient,
                artifact_sha256=record["artifact_sha256"],
                prev_hash=last["event_hash"],
                event_hash=event_hash,
            )
            with self._open_session() as session:
                session.add(
                    CustodyEntryRow(
                        artifact_id=artifact_id,
                        event_index=idx,
                        timestamp=ts,
                        action=action,
                        actor=actor,
                        recipient=recipient,
                        artifact_sha256=record["artifact_sha256"],
                        prev_hash=last["event_hash"],
                        event_hash=event_hash,
                    )
                )
                session.commit()
            events.append(asdict(event))
            return copy.deepcopy(record)

    def verify_chain(self, artifact_id: str) -> dict:
        with self._lock:
            record = self._load_record(artifact_id)
            events = record["events"]
            expected_prev = "0" * 64
            for idx, ev in enumerate(events):
                if ev["index"] != idx or ev["prev_hash"] != expected_prev:
                    return {"artifact_id": artifact_id, "valid": False, "failed_at": idx}
                recomputed = _hash_event(
                    ev["index"],
                    ev["timestamp"],
                    ev["action"],
                    ev["actor"],
                    ev["recipient"],
                    ev["artifact_sha256"],
                    ev["prev_hash"],
                )
                if recomputed != ev["event_hash"]:
                    return {"artifact_id": artifact_id, "valid": False, "failed_at": idx}
                expected_prev = ev["event_hash"]
            return {
                "artifact_id": artifact_id,
                "valid": True,
                "event_count": len(events),
                "artifact_sha256": record["artifact_sha256"],
            }

    def create_checkpoint(self, artifact_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._load_record(artifact_id)
            leaves = [e["event_hash"] for e in record["events"]]
            root = compute_merkle_root(leaves)
            now = datetime.now(timezone.utc)
            to_idx = len(leaves) - 1
            with self._open_session() as session:
                session.add(
                    CustodyCheckpointRow(
                        artifact_id=artifact_id,
                        from_index=0,
                        to_index=to_idx,
                        merkle_root=root,
                        anchored_at=now,
                    )
                )
                session.commit()
            return {
                "artifact_id": artifact_id,
                "from_index": 0,
                "to_index": to_idx,
                "merkle_root": root,
                "anchored_at": now.isoformat(),
            }

    def generate_inclusion_proof(self, artifact_id: str, event_index: int) -> dict[str, Any]:
        with self._lock:
            record = self._load_record(artifact_id)
            leaves = [e["event_hash"] for e in record["events"]]
            if not 0 <= event_index < len(leaves):
                raise IndexError(f"Invalid event_index: {event_index}")
            target_hash = leaves[event_index]
            proof: list[dict[str, str]] = []
            idx = event_index
            level = list(leaves)
            while len(level) > 1:
                if len(level) % 2 == 1:
                    level.append(level[-1])
                if idx % 2 == 0:
                    proof.append({"position": "right", "hash": level[idx + 1]})
                else:
                    proof.append({"position": "left", "hash": level[idx - 1]})
                level = [_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
                idx //= 2
            return {
                "artifact_id": artifact_id,
                "event_index": event_index,
                "leaf_hash": target_hash,
                "merkle_root": level[0],
                "proof": proof,
            }


vault_ledger = EvidenceVaultLedger()
