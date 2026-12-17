from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
import uuid
from collections import deque
from typing import Any

_lock = threading.RLock()
_artifacts: dict[str, dict[str, Any]] = {}
_runs: dict[str, dict[str, Any]] = {}
_events: list[dict[str, Any]] = []
GENESIS_HASH = "0" * 64


class ProvenanceError(ValueError):
    pass


def _hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _event(action: str, actor: str, details: dict[str, Any]) -> dict:
    previous = _events[-1]["event_hash"] if _events else GENESIS_HASH
    event = {
        "event_id": str(uuid.uuid4()),
        "sequence": len(_events) + 1,
        "action": action,
        "actor": actor,
        "timestamp_ms": int(time.time() * 1000),
        "details": copy.deepcopy(details),
        "previous_hash": previous,
    }
    event["event_hash"] = _hash(event)
    _events.append(event)
    return copy.deepcopy(event)


def _detect_cycle(child_id: str, parent_ids: list[str]) -> bool:
    visited = set()
    stack = list(parent_ids)
    while stack:
        current = stack.pop()
        if current == child_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        parent = _artifacts.get(current)
        if parent:
            stack.extend(parent["parent_ids"])
    return False


def create_artifact(
    case_id: str,
    artifact_type: str,
    content_hash: str,
    actor: str,
    parent_ids: list[str] | None = None,
    metadata: dict | None = None,
) -> dict:
    if not case_id or not artifact_type:
        raise ProvenanceError("case_id and artifact_type are required")
    if len(content_hash) != 64:
        raise ProvenanceError("content_hash must be a SHA-256 hex digest")
    try:
        int(content_hash, 16)
    except ValueError as exc:
        raise ProvenanceError("content_hash must be hexadecimal") from exc

    parents = list(dict.fromkeys(parent_ids or []))

    with _lock:
        for parent_id in parents:
            parent = _artifacts.get(parent_id)
            if parent is None:
                raise ProvenanceError(f"Parent artifact not found: {parent_id}")
            if parent["case_id"] != case_id:
                raise ProvenanceError("Cross-case parent relationships are forbidden")

        artifact_id = "ART-" + str(uuid.uuid4())
        if _detect_cycle(artifact_id, parents):
            raise ProvenanceError("Provenance cycle detected")

        artifact = {
            "artifact_id": artifact_id,
            "case_id": case_id,
            "artifact_type": artifact_type,
            "content_hash": content_hash.lower(),
            "parent_ids": parents,
            "metadata": copy.deepcopy(metadata or {}),
            "created_by": actor,
            "created_at_ms": int(time.time() * 1000),
            "schema_version": "1.0",
        }
        _artifacts[artifact_id] = artifact
        _event("ARTIFACT_CREATED", actor, {
            "artifact_id": artifact_id,
            "case_id": case_id,
            "content_hash": artifact["content_hash"],
            "parent_ids": parents,
        })
        return copy.deepcopy(artifact)


def create_run(
    case_id: str,
    tool_name: str,
    tool_version: str,
    config: dict,
    input_ids: list[str],
    output_ids: list[str],
    actor: str,
    status: str = "completed",
    error: str | None = None,
) -> dict:
    allowed = {"completed", "failed", "cancelled", "partial"}
    if status not in allowed:
        raise ProvenanceError("Invalid processing status")

    with _lock:
        for artifact_id in input_ids + output_ids:
            artifact = _artifacts.get(artifact_id)
            if artifact is None:
                raise ProvenanceError(f"Artifact not found: {artifact_id}")
            if artifact["case_id"] != case_id:
                raise ProvenanceError("Cross-case processing is forbidden")

        run_id = "RUN-" + str(uuid.uuid4())
        run = {
            "run_id": run_id,
            "case_id": case_id,
            "tool_name": tool_name,
            "tool_version": tool_version,
            "config_hash": _hash(config),
            "config": copy.deepcopy(config),
            "input_artifact_ids": list(input_ids),
            "output_artifact_ids": list(output_ids),
            "input_hashes": {
                aid: _artifacts[aid]["content_hash"] for aid in input_ids
            },
            "output_hashes": {
                aid: _artifacts[aid]["content_hash"] for aid in output_ids
            },
            "initiated_by": actor,
            "started_at_ms": int(time.time() * 1000),
            "finished_at_ms": int(time.time() * 1000),
            "status": status,
            "error": error,
            "schema_version": "1.0",
        }
        _runs[run_id] = run
        _event("PROCESSING_RUN_RECORDED", actor, {
            "run_id": run_id,
            "case_id": case_id,
            "status": status,
            "input_hashes": run["input_hashes"],
            "output_hashes": run["output_hashes"],
        })
        return copy.deepcopy(run)


def get_graph(case_id: str, artifact_id: str | None = None) -> dict:
    with _lock:
        nodes = [
            copy.deepcopy(a) for a in _artifacts.values()
            if a["case_id"] == case_id
        ]
        if artifact_id and not any(
            n["artifact_id"] == artifact_id for n in nodes
        ):
            raise ProvenanceError("Artifact not found in authorized case")

        ids = {n["artifact_id"] for n in nodes}
        edges = [
            {"parent_id": parent, "child_id": node["artifact_id"]}
            for node in nodes for parent in node["parent_ids"] if parent in ids
        ]
        if artifact_id:
            relevant = {artifact_id}
            changed = True
            while changed:
                changed = False
                for edge in edges:
                    if edge["parent_id"] in relevant or edge["child_id"] in relevant:
                        before = len(relevant)
                        relevant.update((edge["parent_id"], edge["child_id"]))
                        changed |= len(relevant) != before
            nodes = [n for n in nodes if n["artifact_id"] in relevant]
            edges = [
                e for e in edges
                if e["parent_id"] in relevant and e["child_id"] in relevant
            ]

        return {"case_id": case_id, "nodes": nodes, "edges": edges}


def traverse(artifact_id: str, direction: str, case_id: str, limit: int = 100) -> list:
    if direction not in {"upstream", "downstream"}:
        raise ProvenanceError("direction must be upstream or downstream")
    if not 1 <= limit <= 500:
        raise ProvenanceError("limit must be between 1 and 500")

    with _lock:
        if artifact_id not in _artifacts or _artifacts[artifact_id]["case_id"] != case_id:
            raise ProvenanceError("Artifact not found in authorized case")

        result, visited = [], {artifact_id}
        queue = deque([artifact_id])
        while queue and len(result) < limit:
            current = queue.popleft()
            if direction == "upstream":
                adjacent = _artifacts[current]["parent_ids"]
            else:
                adjacent = [
                    a["artifact_id"] for a in _artifacts.values()
                    if current in a["parent_ids"] and a["case_id"] == case_id
                ]
            for aid in adjacent:
                if aid not in visited:
                    visited.add(aid)
                    result.append(copy.deepcopy(_artifacts[aid]))
                    queue.append(aid)
                    if len(result) >= limit:
                        break
        return result


def export_manifest(case_id: str) -> dict:
    with _lock:
        graph = get_graph(case_id)
        runs = [
            copy.deepcopy(r) for r in _runs.values()
            if r["case_id"] == case_id
        ]
        manifest = {
            "schema_version": "1.0",
            "case_id": case_id,
            "exported_at_ms": int(time.time() * 1000),
            "artifacts": graph["nodes"],
            "edges": graph["edges"],
            "processing_runs": runs,
        }
        manifest["manifest_hash"] = _hash(manifest)
        return manifest


def verify_ledger() -> dict:
    with _lock:
        previous = GENESIS_HASH
        for index, event in enumerate(_events, start=1):
            expected = event["event_hash"]
            payload = {k: v for k, v in event.items() if k != "event_hash"}
            if event["sequence"] != index or event["previous_hash"] != previous:
                return {"valid": False, "broken_at": index}
            if _hash(payload) != expected:
                return {"valid": False, "broken_at": index}
            previous = expected
        return {"valid": True, "event_count": len(_events), "head_hash": previous}


def list_events(case_id: str, offset: int = 0, limit: int = 100) -> dict:
    if offset < 0 or not 1 <= limit <= 500:
        raise ProvenanceError("Invalid pagination")
    with _lock:
        matching = [
            copy.deepcopy(e) for e in _events
            if e["details"].get("case_id") == case_id
            or (
                e["details"].get("artifact_id") in _artifacts
                and _artifacts[e["details"]["artifact_id"]]["case_id"] == case_id
            )
        ]
        return {
            "total": len(matching),
            "offset": offset,
            "limit": limit,
            "events": matching[offset:offset + limit],
        }


def reset():
    with _lock:
        _artifacts.clear()
        _runs.clear()
        _events.clear()
