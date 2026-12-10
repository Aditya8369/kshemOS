"""Cross-channel entity normalization, fuzzy similarity, and Union-Find deduplication."""

from __future__ import annotations

import re
from typing import Any


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return f"+{digits}" if digits else ""


def normalize_vpa(raw: str) -> str:
    return (raw or "").strip().lower()


def normalize_ifsc(raw: str) -> str:
    return re.sub(r"\s+", "", (raw or "").strip().upper())


def jaro_winkler_similarity(s1: str, s2: str) -> float:
    """Compute Jaro-Winkler similarity in [0.0, 1.0]."""
    a, b = s1.lower().strip(), s2.lower().strip()
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0

    match_distance = max(len(a), len(b)) // 2 - 1
    match_distance = max(0, match_distance)
    a_matches = [False] * len(a)
    b_matches = [False] * len(b)
    matches = 0

    for i, ch_a in enumerate(a):
        start = max(0, i - match_distance)
        end = min(i + match_distance + 1, len(b))
        for j in range(start, end):
            if not b_matches[j] and ch_a == b[j]:
                a_matches[i] = True
                b_matches[j] = True
                matches += 1
                break

    if matches == 0:
        return 0.0

    transpositions = 0
    k = 0
    for i in range(len(a)):
        if a_matches[i]:
            while not b_matches[k]:
                k += 1
            if a[i] != b[k]:
                transpositions += 1
            k += 1

    jaro = (
        matches / len(a) + matches / len(b) + (matches - transpositions / 2) / matches
    ) / 3.0

    prefix = 0
    for ca, cb in zip(a[:4], b[:4]):
        if ca == cb:
            prefix += 1
        else:
            break
    return jaro + prefix * 0.1 * (1.0 - jaro)


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def resolve_entities(records: list[dict[str, Any]], name_threshold: float = 0.88) -> dict[str, Any]:
    """Resolve and cluster cross-channel scam reports using canonical keys + fuzzy name matching."""
    n = len(records)
    uf = UnionFind(n)
    normalized: list[dict[str, Any]] = []

    for idx, rec in enumerate(records):
        normalized.append(
            {
                "index": idx,
                "report_id": rec.get("report_id", f"R-{idx}"),
                "phone": normalize_phone(rec.get("phone", "")),
                "vpa": normalize_vpa(rec.get("vpa", "")),
                "ifsc": normalize_ifsc(rec.get("ifsc", "")),
                "account": re.sub(r"\s+", "", rec.get("account", "")),
                "name": (rec.get("name") or "").strip(),
            }
        )

    links: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            ri, rj = normalized[i], normalized[j]
            reasons: list[str] = []
            if ri["phone"] and ri["phone"] == rj["phone"]:
                reasons.append("exact_phone")
            if ri["vpa"] and ri["vpa"] == rj["vpa"]:
                reasons.append("exact_vpa")
            if ri["account"] and ri["account"] == rj["account"] and ri["ifsc"] == rj["ifsc"]:
                reasons.append("exact_bank_account")
            if ri["name"] and rj["name"]:
                sim = jaro_winkler_similarity(ri["name"], rj["name"])
                if sim >= name_threshold:
                    reasons.append(f"fuzzy_name:{sim:.2f}")

            if reasons:
                uf.union(i, j)
                links.append(
                    {
                        "source": ri["report_id"],
                        "target": rj["report_id"],
                        "reasons": reasons,
                    }
                )

    clusters_map: dict[int, list[str]] = {}
    for i in range(n):
        root = uf.find(i)
        clusters_map.setdefault(root, []).append(normalized[i]["report_id"])

    return {
        "cluster_count": len(clusters_map),
        "clusters": list(clusters_map.values()),
        "provenance_links": links,
    }
