"""Scam Victim Risk Propagation Simulator service."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

VALID_ENTITY_TYPES = {
    "victim",
    "phone",
    "email",
    "bank_account",
    "upi",
    "digital_account",
    "suspicious_url",
    "social_account",
    "scam_incident",
}

VALID_VERIFICATION_STATUSES = {"verified", "suspected", "hypothetical"}

PROPAGATION_RULES: dict[str, dict[str, Any]] = {
    "shared_contact": {
        "name": "Shared Contact Information",
        "risk_contribution": 40,
        "explanation": "Entities share a phone number or email address referenced in an incident.",
    },
    "compromised_account": {
        "name": "Reused or Compromised Account",
        "risk_contribution": 55,
        "explanation": "An account identifier associated with compromise links multiple services or individuals.",
    },
    "suspicious_link_shared": {
        "name": "Suspicious Link Shared",
        "risk_contribution": 45,
        "explanation": "A reported phishing or scam URL was shared between connected contacts.",
    },
    "impersonation_attempt": {
        "name": "Impersonation Campaign Link",
        "risk_contribution": 50,
        "explanation": "A suspected impersonation account targets or references connected contacts.",
    },
    "related_incident": {
        "name": "Connected Scam Incident",
        "risk_contribution": 60,
        "explanation": "Entity appears across multiple reported scam incidents.",
    },
}

_VERIFICATION_MULTIPLIER = {
    "verified": 1.0,
    "suspected": 0.7,
    "hypothetical": 0.5,
}

_LOCK = Lock()
_SIMULATIONS: dict[str, dict[str, Any]] = {}


def reset_propagation_store() -> None:
    with _LOCK:
        _SIMULATIONS.clear()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _risk_level(score: int) -> str:
    if score >= 75:
        return "Critical"
    if score >= 50:
        return "High"
    if score >= 25:
        return "Medium"
    return "Low"


def _compute_propagation(
    source_entity_id: str,
    entities: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    *,
    max_depth: int = 3,
    include_hypothetical: bool = True,
) -> dict[str, Any]:
    entity_map = {e["id"]: e for e in entities if isinstance(e, dict) and e.get("id")}
    if source_entity_id not in entity_map:
        raise ValueError(f"Source entity '{source_entity_id}' not found in simulation entities.")

    adj: dict[str, list[dict[str, Any]]] = {}
    for rel in relationships:
        src = rel.get("source")
        tgt = rel.get("target")
        if src not in entity_map or tgt not in entity_map:
            continue
        vstatus = (rel.get("verification_status") or "suspected").lower()
        if vstatus == "hypothetical" and not include_hypothetical:
            continue
        adj.setdefault(src, []).append(rel)

    # Track best deterministic exposure score per entity (prevents duplicate-evidence inflation)
    best_scores: dict[str, dict[str, Any]] = {
        source_entity_id: {
            "entity_id": source_entity_id,
            "depth": 0,
            "risk_score": 100,
            "risk_level": "Critical",
            "path": [source_entity_id],
            "exposure_type": "origin",
            "verification_status": "verified",
            "explanation": "Originating incident or source entity.",
        }
    }

    queue: deque[tuple[str, int, list[str], float]] = deque([(source_entity_id, 0, [source_entity_id], 100.0)])
    exposure_paths: list[dict[str, Any]] = []
    seen_path_keys: set[tuple[str, ...]] = set()

    while queue:
        curr, depth, path, parent_score = queue.popleft()
        if depth >= max_depth:
            continue

        for rel in adj.get(curr, []):
            nxt = rel["target"]
            if nxt in path:
                # Cycle prevention
                continue
            rule_id = rel.get("rule_id") or "shared_contact"
            rule = PROPAGATION_RULES.get(rule_id, PROPAGATION_RULES["shared_contact"])
            vstatus = (rel.get("verification_status") or "suspected").lower()
            vmult = _VERIFICATION_MULTIPLIER.get(vstatus, 0.7)
            confidence = max(0.1, min(1.0, float(rel.get("confidence", 0.7))))
            next_depth = depth + 1
            depth_decay = 1.0 / (next_depth + 0.5)

            raw_contrib = rule["risk_contribution"] * vmult * confidence * depth_decay
            propagated_score = min(99, max(1, int(round(parent_score * 0.4 + raw_contrib))))
            new_path = path + [nxt]
            path_key = tuple(new_path)

            if path_key not in seen_path_keys:
                seen_path_keys.add(path_key)
                exposure_paths.append(
                    {
                        "path": new_path,
                        "depth": next_depth,
                        "rule_id": rule_id,
                        "verification_status": vstatus,
                        "estimated_risk": propagated_score,
                        "explanation": f"{rule['explanation']} (status: {vstatus}, depth: {next_depth}).",
                        "evidence_ref": rel.get("evidence_ref"),
                    }
                )

            existing = best_scores.get(nxt)
            if existing is None or propagated_score > existing["risk_score"]:
                best_scores[nxt] = {
                    "entity_id": nxt,
                    "depth": next_depth,
                    "risk_score": propagated_score,
                    "risk_level": _risk_level(propagated_score),
                    "path": new_path,
                    "exposure_type": "direct" if next_depth == 1 else "indirect",
                    "verification_status": vstatus,
                    "explanation": f"Reached via {rule['name']} at depth {next_depth} ({vstatus}).",
                }
                queue.append((nxt, next_depth, new_path, float(propagated_score)))

    nodes = []
    risk_dist = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for eid, ent in entity_map.items():
        info = best_scores.get(
            eid,
            {
                "entity_id": eid,
                "depth": None,
                "risk_score": 0,
                "risk_level": "Low",
                "path": [],
                "exposure_type": "unreached",
                "verification_status": ent.get("verification_status", "suspected"),
                "explanation": "No exposure path within configured max depth.",
            },
        )
        if eid != source_entity_id:
            risk_dist[info["risk_level"]] += 1
        nodes.append(
            {
                "id": eid,
                "entity_type": ent.get("entity_type", "digital_account"),
                "display_identifier": ent.get("display_identifier", eid),
                "depth": info["depth"],
                "risk_score": info["risk_score"],
                "risk_level": info["risk_level"],
                "exposure_type": info["exposure_type"],
                "verification_status": info["verification_status"],
                "explanation": info["explanation"],
            }
        )

    direct_count = sum(1 for n in nodes if n["exposure_type"] == "direct")
    indirect_count = sum(1 for n in nodes if n["exposure_type"] == "indirect")

    # Preventive recommendations (deduplicated, human approval required)
    recs: list[dict[str, Any]] = []
    seen_rec_keys: set[str] = set()
    for n in nodes:
        if n["exposure_type"] in {"direct", "indirect"} and n["risk_level"] in {"High", "Critical", "Medium"}:
            key = f"notify:{n['entity_type']}"
            if key not in seen_rec_keys:
                seen_rec_keys.add(key)
                recs.append(
                    {
                        "priority": "high" if n["risk_level"] in {"High", "Critical"} else "medium",
                        "target_entity_type": n["entity_type"],
                        "action": f"Review security and consider notifying potentially exposed {n['entity_type']} owner(s) after human approval.",
                        "requires_human_approval": True,
                    }
                )

    return {
        "summary": {
            "total_entities": len(nodes),
            "direct_exposures": direct_count,
            "indirect_exposures": indirect_count,
            "high_risk_paths": sum(1 for p in exposure_paths if p["estimated_risk"] >= 50),
            "max_depth": max_depth,
            "risk_distribution": risk_dist,
        },
        "nodes": nodes,
        "edges": relationships,
        "exposure_paths": exposure_paths,
        "recommendations": recs,
        "disclaimer": (
            "Simulation output is decision-support only. Connectivity or hypothetical exposure does not "
            "prove wrongdoing, compromise, or victimization."
        ),
    }


def create_simulation(
    user_subject: str,
    *,
    title: str,
    source_entity_id: str,
    entities: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    max_depth: int = 3,
    incident_reference: str | None = None,
) -> dict[str, Any]:
    sim_id = f"sim-{uuid4().hex[:12]}"
    now = _now_iso()
    baseline = _compute_propagation(
        source_entity_id,
        entities,
        relationships,
        max_depth=max_depth,
        include_hypothetical=True,
    )
    record = {
        "simulation_id": sim_id,
        "user_subject": user_subject,
        "title": title,
        "incident_reference": incident_reference,
        "source_entity_id": source_entity_id,
        "max_depth": max_depth,
        "entities": deepcopy(entities),
        "relationships": deepcopy(relationships),
        "result": baseline,
        "scenarios": [],
        "created_at": now,
        "updated_at": now,
    }
    with _LOCK:
        _SIMULATIONS[sim_id] = record
    return _strip_owner(record)


def _strip_owner(rec: dict[str, Any]) -> dict[str, Any]:
    copy = deepcopy(rec)
    copy.pop("user_subject", None)
    return copy


def list_simulations(user_subject: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [_strip_owner(r) for r in _SIMULATIONS.values() if r["user_subject"] == user_subject]
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return items


def get_simulation(simulation_id: str, user_subject: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _SIMULATIONS.get(simulation_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        return _strip_owner(rec)


def run_simulation(simulation_id: str, user_subject: str, *, max_depth: int | None = None) -> dict[str, Any] | None:
    with _LOCK:
        rec = _SIMULATIONS.get(simulation_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        depth = max_depth if max_depth is not None else rec["max_depth"]
        rec["max_depth"] = depth
        rec["result"] = _compute_propagation(
            rec["source_entity_id"],
            rec["entities"],
            rec["relationships"],
            max_depth=depth,
        )
        rec["updated_at"] = _now_iso()
        return _strip_owner(rec)


def add_what_if_scenario(
    simulation_id: str,
    user_subject: str,
    *,
    name: str,
    hypothetical_relationships: list[dict[str, Any]],
    max_depth: int | None = None,
) -> dict[str, Any] | None:
    """Run an isolated what-if scenario without mutating original incident entities or relationships."""
    with _LOCK:
        rec = _SIMULATIONS.get(simulation_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        depth = max_depth if max_depth is not None else rec["max_depth"]
        tagged_rels = [
            {**r, "verification_status": "hypothetical"}
            for r in hypothetical_relationships
        ]
        combined_rels = deepcopy(rec["relationships"]) + tagged_rels
        scenario_result = _compute_propagation(
            rec["source_entity_id"],
            rec["entities"],
            combined_rels,
            max_depth=depth,
            include_hypothetical=True,
        )
        baseline_exposed = rec["result"]["summary"]["direct_exposures"] + rec["result"]["summary"]["indirect_exposures"]
        scenario_exposed = scenario_result["summary"]["direct_exposures"] + scenario_result["summary"]["indirect_exposures"]
        scenario = {
            "scenario_id": f"scn-{uuid4().hex[:8]}",
            "name": name,
            "is_hypothetical": True,
            "max_depth": depth,
            "added_relationships_count": len(tagged_rels),
            "exposure_delta": scenario_exposed - baseline_exposed,
            "result": scenario_result,
            "created_at": _now_iso(),
        }
        rec["scenarios"].append(scenario)
        rec["updated_at"] = _now_iso()
        return deepcopy(scenario)


def delete_simulation(simulation_id: str, user_subject: str) -> bool:
    with _LOCK:
        rec = _SIMULATIONS.get(simulation_id)
        if not rec or rec["user_subject"] != user_subject:
            return False
        _SIMULATIONS.pop(simulation_id, None)
        return True
