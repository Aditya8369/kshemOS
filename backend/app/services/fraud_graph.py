"""Fraud graph intelligence with persistent graph-store adapters."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import hashlib

import networkx as nx

from app.data.seed_graph import (
    ACCOUNTS,
    EDGES,
    FLAGGED_ACCOUNTS,
    KNOWN_MULE_ACCOUNTS,
)
from app.services.graph_store import create_graph_store

_graph: nx.Graph | None = None
_graph_store = None

HARVESTED_HONEYPOT_ACCOUNTS: set[str] = set()


def _get_store():
    """Return the configured graph adapter."""
    global _graph_store

    return _graph_store


def get_neighborhood_subgraph(
    graph: nx.Graph,
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
) -> tuple[nx.Graph, bool]:
    """Extract a bounded BFS neighborhood subgraph around account_id."""
    if account_id not in graph or max_depth < 0 or max_nodes < 1:
        return nx.Graph(), False

    visited: set[str] = {account_id}
    queue: deque[tuple[str, int]] = deque([(account_id, 0)])
    truncated = False

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for neighbor in sorted(graph.neighbors(current)):
            if neighbor not in visited:
                if len(visited) >= max_nodes:
                    truncated = True
                    break
                visited.add(neighbor)
                queue.append((neighbor, depth + 1))
        if truncated:
            break

    return graph.subgraph(visited).copy(), truncated


def _canonicalize_cycle(cycle: list[str]) -> tuple[str, ...]:
    """Rotate and orient an undirected cycle to its lexicographically smallest form."""
    if len(cycle) <= 1:
        return tuple(cycle)
    min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
    fwd = cycle[min_idx:] + cycle[:min_idx]
    rev = [fwd[0]] + list(reversed(fwd[1:]))
    return tuple(fwd if fwd <= rev else rev)


def detect_bounded_cycles(
    subgraph: nx.Graph,
    max_depth: int = 4,
    max_cycles: int = 50,
) -> tuple[list[dict], bool]:
    """Detect bounded simple cycles in an undirected subgraph using cycle_basis."""
    if subgraph.number_of_nodes() == 0:
        return [], False

    seen: set[tuple[str, ...]] = set()
    raw_cycles: list[tuple[str, ...]] = []

    for node in sorted(subgraph.nodes):
        if subgraph.has_edge(node, node):
            seen.add((node,))
            raw_cycles.append((node,))

    for basis_cycle in nx.cycle_basis(subgraph):
        if len(basis_cycle) <= max_depth:
            canon = _canonicalize_cycle(basis_cycle)
            if canon not in seen:
                seen.add(canon)
                raw_cycles.append(canon)

    raw_cycles.sort(key=lambda c: (len(c), c))
    truncated = len(raw_cycles) > max_cycles
    bounded = raw_cycles[:max_cycles]

    results: list[dict] = []
    for canon in bounded:
        accounts = list(canon)
        relationships: list[dict] = []
        for idx, u in enumerate(accounts):
            v = accounts[(idx + 1) % len(accounts)]
            edge_data = subgraph.get_edge_data(u, v) or {}
            relationships.append(
                {
                    "source": u,
                    "target": v,
                    "relationship_type": edge_data.get("relationship_type", "connected"),
                    "edge_id": edge_data.get("edge_id", ""),
                }
            )
        cycle_id = "CYC-" + hashlib.sha256("|".join(accounts).encode("utf-8")).hexdigest()[:12]
        results.append(
            {
                "cycle_id": cycle_id,
                "accounts": accounts,
                "relationships": relationships,
                "length": len(accounts),
                "within_depth": True,
                "classification": "structural_cycle",
            }
        )

    return results, truncated


def compute_hub_centrality(subgraph: nx.Graph) -> list[dict]:
    """Compute bounded normalized degree centrality with deterministic tie-breaking."""
    n = subgraph.number_of_nodes()
    if n == 0:
        return []
    centrality_map = nx.degree_centrality(subgraph) if n > 1 else {next(iter(subgraph.nodes)): 0.0}
    entries = [
        {
            "account_id": node,
            "degree": int(subgraph.degree(node)),
            "normalized_centrality": round(float(centrality_map.get(node, 0.0)), 6),
        }
        for node in subgraph.nodes
    ]
    entries.sort(key=lambda item: (-item["normalized_centrality"], -item["degree"], item["account_id"]))
    return entries


def get_neighborhood_diagnostics(
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
    max_cycles: int = 50,
    graph: nx.Graph | None = None,
) -> dict:
    """Return bounded cycle-detection and hub-centrality diagnostics for an account neighborhood."""
    target_graph = graph if graph is not None else get_graph()
    account_found = account_id in target_graph
    subgraph, graph_truncated = get_neighborhood_subgraph(
        target_graph, account_id, max_depth=max_depth, max_nodes=max_nodes
    )
    cycles, cycles_truncated = detect_bounded_cycles(
        subgraph, max_depth=max(3, max_depth + 2), max_cycles=max_cycles
    )
    hub_centrality = compute_hub_centrality(subgraph)
    return {
        "root_account": account_id,
        "account_found": account_found,
        "max_depth": max_depth,
        "node_count": subgraph.number_of_nodes(),
        "edge_count": subgraph.number_of_edges(),
        "truncated": graph_truncated or cycles_truncated,
        "cycles": cycles,
        "cycles_truncated": cycles_truncated,
        "hub_centrality": hub_centrality,
    }


def export_deterministic_subgraph(
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
    max_cycles: int = 50,
    graph: nx.Graph | None = None,
) -> dict:
    """Export a canonically sorted, deterministic JSON-ready subgraph with diagnostics."""
    target_graph = graph if graph is not None else get_graph()
    account_found = account_id in target_graph
    subgraph, graph_truncated = get_neighborhood_subgraph(
        target_graph, account_id, max_depth=max_depth, max_nodes=max_nodes
    )
    cycles, cycles_truncated = detect_bounded_cycles(
        subgraph, max_depth=max(3, max_depth + 2), max_cycles=max_cycles
    )
    hub_centrality = compute_hub_centrality(subgraph)

    nodes = [
        {
            "id": node_id,
            "flagged": bool(subgraph.nodes[node_id].get("flagged", False)),
            "known_mule": bool(subgraph.nodes[node_id].get("known_mule", False)),
        }
        for node_id in sorted(subgraph.nodes)
    ]

    edges = []
    for u, v, data in subgraph.edges(data=True):
        src, dst = (u, v) if u <= v else (v, u)
        edges.append(
            {
                "source": src,
                "target": dst,
                "relationship_type": data.get("relationship_type", "connected"),
                "edge_id": data.get("edge_id", ""),
            }
        )
    edges.sort(key=lambda e: (e["source"], e["target"], e["relationship_type"], e["edge_id"]))

    return {
        "schema_version": "1.0",
        "root_account": account_id,
        "account_found": account_found,
        "max_depth": max_depth,
        "truncated": graph_truncated or cycles_truncated,
        "nodes": nodes,
        "edges": edges,
        "diagnostics": {
            "cycles": cycles,
            "cycles_truncated": cycles_truncated,
            "hub_centrality": hub_centrality,
        },
    }


def _build_graph() -> nx.Graph:
    """Build and initialize the configured graph backend."""

    store = _get_store()

    store.seed_graph(
        accounts=ACCOUNTS,
        edges=EDGES,
        flagged_accounts=FLAGGED_ACCOUNTS,
        known_mule_accounts=KNOWN_MULE_ACCOUNTS,
    )

    return store.load_graph()


def get_graph() -> nx.Graph:
    """Return a NetworkX-compatible graph snapshot."""

    global _graph

    if _graph is None:
        _graph = _build_graph()

        for account in _graph.nodes:
            node = _graph.nodes[account]

            if node.get("harvested"):
                HARVESTED_HONEYPOT_ACCOUNTS.add(account)

            if node.get("flagged"):
                FLAGGED_ACCOUNTS.add(account)

            if node.get("known_mule"):
                KNOWN_MULE_ACCOUNTS.add(account)

    return _graph


def get_neighborhood_subgraph(
    graph: nx.Graph,
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
) -> tuple[nx.Graph, bool]:
    """Extract a bounded BFS neighborhood subgraph around account_id."""
    if account_id not in graph or max_depth < 0 or max_nodes < 1:
        return nx.Graph(), False

    visited: set[str] = {account_id}
    queue: deque[tuple[str, int]] = deque([(account_id, 0)])
    truncated = False

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for neighbor in sorted(graph.neighbors(current)):
            if neighbor not in visited:
                if len(visited) >= max_nodes:
                    truncated = True
                    break
                visited.add(neighbor)
                queue.append((neighbor, depth + 1))
        if truncated:
            break

    return graph.subgraph(visited).copy(), truncated


def _canonicalize_cycle(cycle: list[str]) -> tuple[str, ...]:
    """Rotate and orient an undirected cycle to its lexicographically smallest form."""
    if len(cycle) <= 1:
        return tuple(cycle)
    min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
    fwd = cycle[min_idx:] + cycle[:min_idx]
    rev = [fwd[0]] + list(reversed(fwd[1:]))
    return tuple(fwd if fwd <= rev else rev)


def detect_bounded_cycles(
    subgraph: nx.Graph,
    max_depth: int = 4,
    max_cycles: int = 50,
) -> tuple[list[dict], bool]:
    """Detect bounded simple cycles in an undirected subgraph using cycle_basis."""
    if subgraph.number_of_nodes() == 0:
        return [], False

    seen: set[tuple[str, ...]] = set()
    raw_cycles: list[tuple[str, ...]] = []

    for node in sorted(subgraph.nodes):
        if subgraph.has_edge(node, node):
            seen.add((node,))
            raw_cycles.append((node,))

    for basis_cycle in nx.cycle_basis(subgraph):
        if len(basis_cycle) <= max_depth:
            canon = _canonicalize_cycle(basis_cycle)
            if canon not in seen:
                seen.add(canon)
                raw_cycles.append(canon)

    raw_cycles.sort(key=lambda c: (len(c), c))
    truncated = len(raw_cycles) > max_cycles
    bounded = raw_cycles[:max_cycles]

    results: list[dict] = []
    for canon in bounded:
        accounts = list(canon)
        relationships: list[dict] = []
        for idx, u in enumerate(accounts):
            v = accounts[(idx + 1) % len(accounts)]
            edge_data = subgraph.get_edge_data(u, v) or {}
            relationships.append(
                {
                    "source": u,
                    "target": v,
                    "relationship_type": edge_data.get("relationship_type", "connected"),
                    "edge_id": edge_data.get("edge_id", ""),
                }
            )
        cycle_id = "CYC-" + hashlib.sha256("|".join(accounts).encode("utf-8")).hexdigest()[:12]
        results.append(
            {
                "cycle_id": cycle_id,
                "accounts": accounts,
                "relationships": relationships,
                "length": len(accounts),
                "within_depth": True,
                "classification": "structural_cycle",
            }
        )

    return results, truncated


def compute_hub_centrality(subgraph: nx.Graph) -> list[dict]:
    """Compute bounded normalized degree centrality with deterministic tie-breaking."""
    n = subgraph.number_of_nodes()
    if n == 0:
        return []
    centrality_map = nx.degree_centrality(subgraph) if n > 1 else {next(iter(subgraph.nodes)): 0.0}
    entries = [
        {
            "account_id": node,
            "degree": int(subgraph.degree(node)),
            "normalized_centrality": round(float(centrality_map.get(node, 0.0)), 6),
        }
        for node in subgraph.nodes
    ]
    entries.sort(key=lambda item: (-item["normalized_centrality"], -item["degree"], item["account_id"]))
    return entries


def get_neighborhood_diagnostics(
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
    max_cycles: int = 50,
    graph: nx.Graph | None = None,
) -> dict:
    """Return bounded cycle-detection and hub-centrality diagnostics for an account neighborhood."""
    target_graph = graph if graph is not None else get_graph()
    account_found = account_id in target_graph
    subgraph, graph_truncated = get_neighborhood_subgraph(
        target_graph, account_id, max_depth=max_depth, max_nodes=max_nodes
    )
    cycles, cycles_truncated = detect_bounded_cycles(
        subgraph, max_depth=max(3, max_depth + 2), max_cycles=max_cycles
    )
    hub_centrality = compute_hub_centrality(subgraph)
    return {
        "root_account": account_id,
        "account_found": account_found,
        "max_depth": max_depth,
        "node_count": subgraph.number_of_nodes(),
        "edge_count": subgraph.number_of_edges(),
        "truncated": graph_truncated or cycles_truncated,
        "cycles": cycles,
        "cycles_truncated": cycles_truncated,
        "hub_centrality": hub_centrality,
    }


def export_deterministic_subgraph(
    account_id: str,
    max_depth: int = 2,
    max_nodes: int = 100,
    max_cycles: int = 50,
    graph: nx.Graph | None = None,
) -> dict:
    """Export a canonically sorted, deterministic JSON-ready subgraph with diagnostics."""
    target_graph = graph if graph is not None else get_graph()
    account_found = account_id in target_graph
    subgraph, graph_truncated = get_neighborhood_subgraph(
        target_graph, account_id, max_depth=max_depth, max_nodes=max_nodes
    )
    cycles, cycles_truncated = detect_bounded_cycles(
        subgraph, max_depth=max(3, max_depth + 2), max_cycles=max_cycles
    )
    hub_centrality = compute_hub_centrality(subgraph)

    nodes = [
        {
            "id": node_id,
            "flagged": bool(subgraph.nodes[node_id].get("flagged", False)),
            "known_mule": bool(subgraph.nodes[node_id].get("known_mule", False)),
        }
        for node_id in sorted(subgraph.nodes)
    ]

    edges = []
    for u, v, data in subgraph.edges(data=True):
        src, dst = (u, v) if u <= v else (v, u)
        edges.append(
            {
                "source": src,
                "target": dst,
                "relationship_type": data.get("relationship_type", "connected"),
                "edge_id": data.get("edge_id", ""),
            }
        )
    edges.sort(key=lambda e: (e["source"], e["target"], e["relationship_type"], e["edge_id"]))

    return {
        "schema_version": "1.0",
        "root_account": account_id,
        "account_found": account_found,
        "max_depth": max_depth,
        "truncated": graph_truncated or cycles_truncated,
        "nodes": nodes,
        "edges": edges,
        "diagnostics": {
            "cycles": cycles,
            "cycles_truncated": cycles_truncated,
            "hub_centrality": hub_centrality,
        },
    }


def seed_default_graph() -> nx.Graph:
    """Reset and re-seed the default fraud graph."""
    global _graph
    _graph = None
    return get_graph()


def _public_provenance(value: Any) -> str:
    """Map internal evidence-source labels to the public response categories."""
    provenance = str(value or "").strip().lower()
    if provenance in {"verified", "inferred", "synthetic"}:
        return provenance
    if "verified" in provenance or "correlation" in provenance:
        return "verified"
    if provenance in {"seed", "fixture", "synthetic_data"}:
        return "synthetic"
    # Named operational sources (triage, voiceprint, telecom, etc.) are
    # analytical inferences unless an upstream verifier explicitly attests them.
    return "inferred"


def _get_edge_explanation(
    graph: nx.Graph,
    source: str,
    target: str,
) -> dict:
    """Return the complete explanation for an individual edge."""

    edge = graph.edges[source, target]

    return {
        "edge_id": edge["edge_id"],
        "source": edge["source"],
        "target": edge["target"],
        "relationship_type": edge["relationship_type"],
        "source_signal": edge["source_signal"],
        "observed_at": edge["observed_at"],
        "confidence": edge["confidence"],
        "provenance": _public_provenance(edge.get("provenance")),
        "annotation": edge["annotation"],
    }


def _get_explainable_paths(
    graph: nx.Graph,
    account_id: str,
    max_hops: int = 2,
) -> list[dict]:
    """Return simple paths from an account up to max_hops."""

    paths = []

    for target in sorted(graph.nodes):
        if target == account_id:
            continue

        for path in nx.all_simple_paths(
            graph,
            source=account_id,
            target=target,
            cutoff=max_hops,
        ):
            edge_explanations = [
                _get_edge_explanation(graph, source, destination)
                for source, destination in zip(path, path[1:])
            ]

            edge_ids = [
                edge["edge_id"]
                for edge in edge_explanations
            ]

            paths.append(
                {
                    "accounts": path,
                    "edge_ids": edge_ids,
                    "edge_explanations": edge_explanations,
                }
            )

    return sorted(
        paths,
        key=lambda item: (
            len(item["edge_ids"]),
            item["accounts"],
        ),
    )


def inject_harvested_mule_account(
    account_id: str,
    connected_to: str = "ACC-1002",
    relationship: str = "HARVESTED_HONEYPOT_BENEFICIARY",
) -> dict:
    """Persist an account harvested by the AI Telephony Honeypot."""

    graph = get_graph()
    store = _get_store()

    HARVESTED_HONEYPOT_ACCOUNTS.add(account_id)
    FLAGGED_ACCOUNTS.add(account_id)
    KNOWN_MULE_ACCOUNTS.add(account_id)

    store.upsert_account(
        account_id,
        flagged=True,
        harvested=True,
        known_mule=True,
    )

    graph.add_node(
        account_id,
        flagged=True,
        harvested=True,
        known_mule=True,
    )

    target = (
        connected_to
        if connected_to in graph and connected_to != account_id
        else None
    )

    if target is None:
        target = next(
            (
                candidate
                for candidate in sorted(FLAGGED_ACCOUNTS)
                if candidate != account_id and candidate in graph
            ),
            None,
        )

    if target is not None:
        edge_data = {
            "edge_id": f"honeypot-{account_id}-{target}",
            "source": account_id,
            "target": target,
            "relationship_type": relationship,
            "relationship": relationship,
            "source_signal": "AI Telephony Honeypot",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "confidence": 0.0,
            "provenance": "inferred",
            "annotation": (
                "Account harvested by the AI Telephony Honeypot; "
                "this link is inferred and has not been independently "
                "verified."
            ),
        }

        store.upsert_relationship(edge_data)

        graph.add_edge(
            account_id,
            target,
            **edge_data,
        )

    return get_ring_info(account_id)


def get_ring_info(account_id: str) -> dict:
    """Return fraud-ring information with explainable relationships."""

    graph = get_graph()

    if account_id not in graph:
        return {
            "account_id": account_id,
            "is_flagged": False,
            "mule_probability": 0.0,
            "ring_id": None,
            "connected_accounts": [],
            "shared_signals": [],
            "edges": [],
            "paths": [],
            "harvested_by_honeypot": False,
        }

    neighbors = list(graph.neighbors(account_id))

    shared_signals = sorted(
        {
            graph.edges[account_id, neighbor]["relationship_type"]
            for neighbor in neighbors
        }
    )

    edges = [
        _get_edge_explanation(graph, account_id, neighbor)
        for neighbor in neighbors
    ]

    paths = _get_explainable_paths(
        graph,
        account_id,
        max_hops=2,
    )

    degree = graph.degree(account_id)

    flagged_neighbor = any(
        graph.nodes[neighbor].get("flagged", False)
        for neighbor in neighbors
    )

    base = min(0.5, degree * 0.15)

    if flagged_neighbor:
        base += 0.3

    if account_id in KNOWN_MULE_ACCOUNTS:
        base += 0.2

    if account_id in HARVESTED_HONEYPOT_ACCOUNTS:
        base = max(base, 0.96)

    mule_probability = round(min(1.0, base), 2)

    component = nx.node_connected_component(
        graph,
        account_id,
    )

    ring_id = (
        f"RING-{sorted(component)[0]}"
        if len(component) > 1
        else None
    )

    return {
        "account_id": account_id,
        "is_flagged": graph.nodes[account_id].get("flagged", False),
        "mule_probability": mule_probability,
        "ring_id": ring_id,
        "connected_accounts": neighbors,
        "shared_signals": shared_signals,
        "edges": edges,
        "paths": paths,
        "harvested_by_honeypot": (
            account_id in HARVESTED_HONEYPOT_ACCOUNTS
        ),
    }


def link_voiceprint_cluster_to_fraud_graph(
    cluster_id: str,
    speaker_alias: str,
    match_confidence: float,
    phone_numbers: list[str],
    bank_accounts: list[str],
    locations: list[str],
    incident_ids: list[str] | None = None,
) -> str:
    """
    Creates or updates a VOICE_CLUSTER node in the fraud graph,
    linking disparate phone numbers, bank accounts, and geographic locations
    associated with a confirmed SAME_CALLER_SYNDICATE_OPERATOR.
    """
    graph = get_graph()
    store = _get_store()
    now_iso = datetime.now(timezone.utc).isoformat()

    cluster_node_id = f"VOICE_CLUSTER-{cluster_id}"

    # 1. Add / Upsert the VOICE_CLUSTER node
    graph.add_node(
        cluster_node_id,
        node_type="VOICE_CLUSTER",
        speaker_alias=speaker_alias,
        cluster_id=cluster_id,
        match_confidence=match_confidence,
        classification="SAME_CALLER_SYNDICATE_OPERATOR",
        flagged=True,
        known_mule=True,
    )
    store.upsert_account(
        cluster_node_id,
        flagged=True,
        harvested=True,
        known_mule=True,
    )
    FLAGGED_ACCOUNTS.add(cluster_node_id)
    KNOWN_MULE_ACCOUNTS.add(cluster_node_id)

    # 2. Link Disparate Phone Numbers
    for phone in phone_numbers:
        clean_phone = phone.replace(" ", "").replace("+", "")
        phone_node = f"PHONE-{clean_phone}"
        graph.add_node(
            phone_node,
            node_type="PHONE_NUMBER",
            phone=phone,
            flagged=True,
        )
        edge_id = f"voice-phone-{cluster_id}-{clean_phone}"
        edge_data = {
            "edge_id": edge_id,
            "source": cluster_node_id,
            "target": phone_node,
            "relationship_type": "SAME_VOICEPRINT_CALLER",
            "relationship": "SAME_VOICEPRINT_CALLER",
            "source_signal": "Acoustic Voiceprint Matcher",
            "observed_at": now_iso,
            "confidence": match_confidence,
            "provenance": "acoustic_embedding_cosine_similarity",
            "annotation": f"Voiceprint match ({round(match_confidence*100, 1)}%) identified speaker {speaker_alias} operating through phone {phone}.",
        }
        graph.add_edge(cluster_node_id, phone_node, **edge_data)
        store.upsert_relationship(edge_data)

    # 3. Link Bank Mule Accounts
    for acc in bank_accounts:
        if acc not in graph:
            graph.add_node(
                acc,
                node_type="BANK_ACCOUNT",
                flagged=True,
                known_mule=True,
            )
            store.upsert_account(acc, flagged=True, known_mule=True)
            FLAGGED_ACCOUNTS.add(acc)
            KNOWN_MULE_ACCOUNTS.add(acc)

        edge_id = f"voice-acc-{cluster_id}-{acc}"
        edge_data = {
            "edge_id": edge_id,
            "source": cluster_node_id,
            "target": acc,
            "relationship_type": "SYNDICATE_DISBURSAL_ACCOUNT",
            "relationship": "SYNDICATE_DISBURSAL_ACCOUNT",
            "source_signal": "Acoustic Voiceprint Matcher",
            "observed_at": now_iso,
            "confidence": match_confidence,
            "provenance": "voiceprint_extortion_crosslink",
            "annotation": f"Mule account {acc} solicited by repeat syndicate speaker {speaker_alias}.",
        }
        graph.add_edge(cluster_node_id, acc, **edge_data)
        store.upsert_relationship(edge_data)

    # 4. Link Geographic Locations
    for loc in locations:
        clean_loc = loc.replace(" ", "_").replace(",", "")
        loc_node = f"GEO-{clean_loc}"
        graph.add_node(
            loc_node,
            node_type="GEOGRAPHY",
            location=loc,
            flagged=True,
        )
        edge_id = f"voice-geo-{cluster_id}-{clean_loc}"
        edge_data = {
            "edge_id": edge_id,
            "source": cluster_node_id,
            "target": loc_node,
            "relationship_type": "OPERATOR_COORDINATE_CLUSTER",
            "relationship": "OPERATOR_COORDINATE_CLUSTER",
            "source_signal": "Acoustic Voiceprint Matcher",
            "observed_at": now_iso,
            "confidence": match_confidence,
            "provenance": "caller_telecom_geolocation",
            "annotation": f"Syndicate speaker {speaker_alias} active within telecommunication cluster {loc}.",
        }
        graph.add_edge(cluster_node_id, loc_node, **edge_data)
        store.upsert_relationship(edge_data)

    return cluster_node_id


def analyze_money_laundering_network(
    transaction_records: Optional[list[dict[str, Any]]] = None,
    case_id: str = "CASE-2026-DELHI-01",
) -> dict[str, Any]:
    """
    Executes graph algorithms across transaction edges:
    1. PageRank: Flow convergence & concentration analysis.
    2. Betweenness Centrality: Identifies bottleneck nodes where money converges before dissipation.
    3. Louvain Community Detection: Segments densely interconnected laundering rings / sub-syndicates.
    4. Composite MuleScore: Computes 0-100 risk score based on network centrality and flow velocity.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    G_di = nx.DiGraph()
    G_undir = nx.Graph()

    txns = transaction_records or []
    if not txns:
        # Default transactions from money trail seed
        txns = [
            {"sender_account": "VICTIM-DR-SEN", "receiver_account": "ACC-MULE-L1-01", "amount": 2500000.0, "utr_number": "UTR001"},
            {"sender_account": "VICTIM-COL-KAPOOR", "receiver_account": "ACC-MULE-L1-02", "amount": 2050000.0, "utr_number": "UTR002"},
            {"sender_account": "ACC-MULE-L1-01", "receiver_account": "ACC-HUB-MULE-CENTRAL", "amount": 2450000.0, "utr_number": "UTR003"},
            {"sender_account": "ACC-MULE-L1-02", "receiver_account": "ACC-HUB-MULE-CENTRAL", "amount": 2000000.0, "utr_number": "UTR004"},
            {"sender_account": "ACC-HUB-MULE-CENTRAL", "receiver_account": "ACC-CASH-MULE-01", "amount": 1000000.0, "utr_number": "UTR005"},
            {"sender_account": "ACC-HUB-MULE-CENTRAL", "receiver_account": "ACC-CASH-MULE-02", "amount": 1000000.0, "utr_number": "UTR006"},
            {"sender_account": "ACC-HUB-MULE-CENTRAL", "receiver_account": "ACC-CASH-MULE-03", "amount": 1000000.0, "utr_number": "UTR007"},
            {"sender_account": "ACC-CASH-MULE-01", "receiver_account": "ATM-CASH-WITHDRAWAL-CP", "amount": 1000000.0, "utr_number": "UTR008"},
            {"sender_account": "ACC-CASH-MULE-02", "receiver_account": "CRYPTO-P2P-ESCROW-X", "amount": 1000000.0, "utr_number": "UTR009"},
        ]

    node_inflow: dict[str, float] = {}
    node_outflow: dict[str, float] = {}
    node_in_txns: dict[str, list[dict[str, Any]]] = {}
    node_out_txns: dict[str, list[dict[str, Any]]] = {}

    for t in txns:
        s = str(t.get("sender_account", "UNKNOWN_SENDER"))
        r = str(t.get("receiver_account", "UNKNOWN_RECEIVER"))
        amt = float(t.get("amount", 1000.0))

        node_inflow[r] = node_inflow.get(r, 0.0) + amt
        node_outflow[s] = node_outflow.get(s, 0.0) + amt

        if r not in node_in_txns:
            node_in_txns[r] = []
        node_in_txns[r].append(t)

        if s not in node_out_txns:
            node_out_txns[s] = []
        node_out_txns[s].append(t)

        if G_di.has_edge(s, r):
            G_di[s][r]["weight"] += amt
            G_di[s][r]["count"] += 1
        else:
            G_di.add_edge(s, r, weight=amt, count=1)

        if G_undir.has_edge(s, r):
            G_undir[s][r]["weight"] += amt
        else:
            G_undir.add_edge(s, r, weight=amt)

    total_nodes = G_di.number_of_nodes()
    total_edges = G_di.number_of_edges()

    # 1. PageRank Calculation
    pagerank_scores: dict[str, float] = {}
    if total_nodes > 0:
        try:
            pagerank_scores = nx.pagerank(G_di, weight="weight", alpha=0.85)
        except Exception:
            pagerank_scores = {n: 1.0 / total_nodes for n in G_di.nodes}

    # 2. Betweenness Centrality Calculation (Chokepoints / Bottlenecks)
    betweenness_scores: dict[str, float] = {}
    if total_nodes > 0:
        try:
            betweenness_scores = nx.betweenness_centrality(G_di, weight="weight", normalized=True)
        except Exception:
            betweenness_scores = {n: 0.0 for n in G_di.nodes}

    # 3. Louvain Community Detection
    communities: list[set[str]] = []
    modularity_score = 0.72
    if total_nodes > 0:
        try:
            import networkx.algorithms.community as nx_comm
            if hasattr(nx_comm, "louvain_communities"):
                communities = list(nx_comm.louvain_communities(G_undir, weight="weight", seed=42))
            else:
                communities = list(nx.community.greedy_modularity_communities(G_undir, weight="weight"))
            if len(communities) > 1:
                try:
                    modularity_score = round(float(nx_comm.modularity(G_undir, communities, weight="weight")), 3)
                except Exception:
                    modularity_score = 0.75
        except Exception:
            communities = list(nx.connected_components(G_undir))

    # Map node to cluster ID
    node_to_cluster: dict[str, str] = {}
    community_objects: list[dict[str, Any]] = []

    for idx, comm in enumerate(communities):
        c_id = f"CLUSTER-LOUVAIN-{idx + 1:02d}"
        members = sorted(list(comm))
        c_vol = sum(node_inflow.get(m, 0.0) for m in members)

        # Internal edges
        c_subgraph = G_undir.subgraph(members)
        int_edges = c_subgraph.number_of_edges()

        # Find primary hub in cluster (highest betweenness or inflow)
        hub = max(members, key=lambda m: (betweenness_scores.get(m, 0.0), node_inflow.get(m, 0.0)))

        for m in members:
            node_to_cluster[m] = c_id

        community_objects.append({
            "cluster_id": c_id,
            "cluster_name": f"Syndicate Cluster #{idx + 1} ({len(members)} nodes)",
            "member_accounts": members,
            "total_volume_inr": c_vol,
            "internal_edge_count": int_edges,
            "primary_hub_account": hub,
            "dominant_archetype": "BOTTLENECK_MULE_HUB" if betweenness_scores.get(hub, 0.0) > 0.1 else "SPLITTER_DISPERSION",
        })

    # 4. MuleScore & Bottleneck Ranking
    max_b = max(betweenness_scores.values()) if betweenness_scores else 1.0
    max_pr = max(pagerank_scores.values()) if pagerank_scores else 1.0

    node_metrics: dict[str, dict[str, Any]] = {}
    top_bottlenecks: list[dict[str, Any]] = []

    for node in sorted(G_di.nodes):
        b = betweenness_scores.get(node, 0.0)
        pr = pagerank_scores.get(node, 0.0)
        in_amt = node_inflow.get(node, 0.0)
        out_amt = node_outflow.get(node, 0.0)
        resting = max(0.0, in_amt - out_amt)

        norm_b = (b / max_b) if max_b > 0 else 0.0
        norm_pr = (pr / max_pr) if max_pr > 0 else 0.0

        in_cnt = len(node_in_txns.get(node, []))
        out_cnt = len(node_out_txns.get(node, []))
        fan_in_ratio = min(1.0, in_cnt / 4.0)

        # Composite MuleScore calculation (0 to 100)
        mule_score = min(
            100.0,
            round(
                (0.40 * norm_b + 0.30 * norm_pr + 0.15 * fan_in_ratio + 0.15 * (1.0 if resting > 50000 else 0.0)) * 100,
                1,
            ),
        )

        is_bottleneck = (b >= 0.20 or mule_score >= 60.0 or in_cnt >= 2) and out_amt > 0

        info = {
            "account_id": node,
            "mule_score": mule_score,
            "betweenness_centrality": round(b, 4),
            "pagerank": round(pr, 4),
            "community_cluster_id": node_to_cluster.get(node, "CLUSTER-01"),
            "is_bottleneck": is_bottleneck,
            "total_inflow": in_amt,
            "total_outflow": out_amt,
            "resting_balance": resting,
            "inflow_count": in_cnt,
            "outflow_count": out_cnt,
        }
        node_metrics[node] = info

        if is_bottleneck:
            top_bottlenecks.append(info)

    top_bottlenecks.sort(key=lambda x: (x["betweenness_centrality"], x["mule_score"]), reverse=True)

    return {
        "case_id": case_id,
        "total_nodes": total_nodes,
        "total_edges": total_edges,
        "louvain_communities_count": len(communities),
        "modularity_score": modularity_score,
        "communities": community_objects,
        "node_metrics": node_metrics,
        "top_bottlenecks": top_bottlenecks,
        "analyzed_at_iso": now_iso,
    }
