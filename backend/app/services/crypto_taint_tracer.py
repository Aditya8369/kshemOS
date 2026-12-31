"""Deterministic bounded BFS taint propagation for crypto wallet sanctions & mixer-hop screening."""

from __future__ import annotations

from collections import deque
from typing import Any

HOP_SCORE_DECAY: dict[int, int] = {
    0: 100,
    1: 70,
    2: 45,
    3: 25,
}


def trace_wallet_taint(
    *,
    target_wallet: str,
    edges: list[dict[str, str]],
    sanctioned_addresses: list[str],
    max_hops: int = 3,
) -> dict[str, Any]:
    """Run bounded deterministic BFS from sanctioned/mixer seeds to target_wallet."""
    target = (target_wallet or "").strip().lower()
    if not target:
        raise ValueError("target_wallet is required")
    if max_hops < 1 or max_hops > 6:
        raise ValueError("max_hops must be between 1 and 6")

    seeds = sorted({str(a).strip().lower() for a in (sanctioned_addresses or []) if str(a).strip()})
    adj: dict[str, set[str]] = {}
    for edge in edges or []:
        src = str(edge.get("from") or edge.get("source") or "").strip().lower()
        dst = str(edge.get("to") or edge.get("target") or "").strip().lower()
        if src and dst:
            adj.setdefault(src, set()).add(dst)

    if target in seeds:
        return {
            "target_wallet": target,
            "exposure_type": "direct_match",
            "shortest_hop_distance": 0,
            "risk_score": 100,
            "risk_band": "critical",
            "trace_path": [target],
            "max_hops": max_hops,
            "uncertainty_note": "Screening indicator only; not a definitive legal finding.",
        }

    # Deterministic BFS (sorted adjacency) with cycle protection
    queue: deque[tuple[str, list[str]]] = deque((s, [s]) for s in seeds)
    visited: set[str] = set(seeds)

    while queue:
        node, path = queue.popleft()
        depth = len(path) - 1
        if depth >= max_hops:
            continue
        for nxt in sorted(adj.get(node, ())):
            if nxt in visited:
                continue
            new_path = path + [nxt]
            if nxt == target:
                hops = len(new_path) - 1
                score = HOP_SCORE_DECAY.get(hops, max(10, int(100 * (0.55 ** hops))))
                band = "critical" if score >= 75 else "high" if score >= 50 else "medium" if score >= 25 else "low"
                return {
                    "target_wallet": target,
                    "exposure_type": "indirect_exposure",
                    "shortest_hop_distance": hops,
                    "risk_score": score,
                    "risk_band": band,
                    "trace_path": new_path,
                    "max_hops": max_hops,
                    "uncertainty_note": "Screening indicator only; not a definitive legal finding.",
                }
            visited.add(nxt)
            queue.append((nxt, new_path))

    return {
        "target_wallet": target,
        "exposure_type": "none_within_hops",
        "shortest_hop_distance": None,
        "risk_score": 0,
        "risk_band": "low",
        "trace_path": [],
        "max_hops": max_hops,
        "uncertainty_note": "No path found within configured hop bound; does not guarantee absence of risk.",
    }
