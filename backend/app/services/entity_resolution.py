"""Cross-channel entity normalization, multi-key blocking, fuzzy matching, and incremental clustering."""

from __future__ import annotations

import hashlib
import re
import threading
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


def normalize_email(raw: str) -> str:
    cleaned = (raw or "").strip().lower()
    if "@" not in cleaned:
        return ""
    user, domain = cleaned.split("@", 1)
    if not user or "." not in domain:
        return ""
    if domain == "gmail.com":
        user = user.split("+", 1)[0].replace(".", "")
    return f"{user}@{domain}"


def normalize_device_id(raw: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "", (raw or "").strip().lower())


DEFAULT_SIGNAL_WEIGHTS: dict[str, float] = {
    "exact_phone": 0.45,
    "exact_vpa": 0.50,
    "exact_bank_account": 0.60,
    "exact_device": 0.40,
    "exact_email": 0.35,
    "fuzzy_name": 0.25,
}


def compute_link_confidence(
    reasons: list[str],
    weights: dict[str, float] | None = None,
) -> tuple[float, list[dict[str, Any]], str]:
    """Compute a deterministic bounded [0.0, 1.0] confidence score using noisy-OR weighting."""
    active_weights = {**DEFAULT_SIGNAL_WEIGHTS, **(weights or {})}
    breakdown: list[dict[str, Any]] = []
    miss_prob = 1.0

    for reason in reasons:
        if reason.startswith("fuzzy_name:"):
            try:
                sim = float(reason.split(":", 1)[1])
            except ValueError:
                sim = 0.0
            base_w = max(0.0, min(1.0, float(active_weights.get("fuzzy_name", 0.25))))
            contribution = round(base_w * max(0.0, min(1.0, sim)), 4)
            signal = "fuzzy_name"
        else:
            signal = reason
            contribution = round(max(0.0, min(1.0, float(active_weights.get(reason, 0.1)))), 4)
        miss_prob *= 1.0 - contribution
        breakdown.append({"signal": signal, "reason": reason, "weight": contribution})

    score = round(max(0.0, min(1.0, 1.0 - miss_prob)), 4)
    if score >= 0.80:
        tier = "confirmed_identity"
    elif score >= 0.55:
        tier = "high_confidence"
    elif score >= 0.35:
        tier = "possible_match"
    else:
        tier = "low_confidence"
    return score, breakdown, tier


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


def _name_blocking_keys(name: str) -> set[str]:
    """Generate compact phonetic & prefix blocking keys for sub-quadratic candidate lookup."""
    cleaned = re.sub(r"[^a-z0-9\s]", "", (name or "").lower()).strip()
    if not cleaned:
        return set()
    keys: set[str] = set()
    collapsed = re.sub(r"\s+", "", cleaned)
    if len(collapsed) >= 3:
        keys.add(f"p3:{collapsed[:3]}")
    elif collapsed:
        keys.add(f"p1:{collapsed}")

    tokens = [tok for tok in cleaned.split() if len(tok) >= 2]
    for tok in tokens[:2]:
        skeleton = re.sub(r"([a-z])\1+", r"\1", tok)
        keys.add(f"sk:{skeleton[:4]}")
    return keys


def _pair_reasons(ri: dict[str, Any], rj: dict[str, Any], name_threshold: float) -> list[str]:
    reasons: list[str] = []
    if ri["phone"] and ri["phone"] == rj["phone"]:
        reasons.append("exact_phone")
    if ri["vpa"] and ri["vpa"] == rj["vpa"]:
        reasons.append("exact_vpa")
    if ri["account"] and ri["account"] == rj["account"] and ri["ifsc"] == rj["ifsc"]:
        reasons.append("exact_bank_account")
    if ri.get("device_id") and ri["device_id"] == rj.get("device_id"):
        reasons.append("exact_device")
    if ri.get("email") and ri["email"] == rj.get("email"):
        reasons.append("exact_email")
    if ri["name"] and rj["name"]:
        sim = jaro_winkler_similarity(ri["name"], rj["name"])
        if sim >= name_threshold:
            reasons.append(f"fuzzy_name:{sim:.2f}")
    return reasons


def resolve_entities(
    records: list[dict[str, Any]],
    name_threshold: float = 0.88,
    min_confidence: float = 0.0,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Resolve and cluster cross-channel scam reports using indexed multi-key blocking + weighted scoring."""
    threshold = max(0.0, min(1.0, float(min_confidence)))
    n = len(records)
    uf = UnionFind(n)
    normalized: list[dict[str, Any]] = []

    exact_buckets: dict[str, list[int]] = {}
    name_buckets: dict[str, list[int]] = {}

    for idx, rec in enumerate(records):
        item = {
            "index": idx,
            "report_id": rec.get("report_id", f"R-{idx}"),
            "phone": normalize_phone(rec.get("phone", "")),
            "vpa": normalize_vpa(rec.get("vpa", "")),
            "ifsc": normalize_ifsc(rec.get("ifsc", "")),
            "account": re.sub(r"\s+", "", rec.get("account", "")),
            "device_id": normalize_device_id(rec.get("device_id", "")),
            "email": normalize_email(rec.get("email", "")),
            "name": (rec.get("name") or "").strip(),
        }
        normalized.append(item)

        if item["phone"]:
            exact_buckets.setdefault(f"ph:{item['phone']}", []).append(idx)
        if item["vpa"]:
            exact_buckets.setdefault(f"vpa:{item['vpa']}", []).append(idx)
        if item["account"]:
            exact_buckets.setdefault(f"acct:{item['ifsc']}:{item['account']}", []).append(idx)
        if item["device_id"]:
            exact_buckets.setdefault(f"dev:{item['device_id']}", []).append(idx)
        if item["email"]:
            exact_buckets.setdefault(f"em:{item['email']}", []).append(idx)
        for bkey in _name_blocking_keys(item["name"]):
            name_buckets.setdefault(bkey, []).append(idx)

    candidate_pairs: set[tuple[int, int]] = set()
    for bucket in exact_buckets.values():
        if len(bucket) > 1:
            anchor = bucket[0]
            for other in bucket[1:]:
                pair = (anchor, other) if anchor < other else (other, anchor)
                candidate_pairs.add(pair)

    for bucket in name_buckets.values():
        b_len = len(bucket)
        if b_len < 2:
            continue
        # Cap local bucket scan if degenerate prefix occurs
        limit = min(b_len, 250)
        for p in range(limit):
            i = bucket[p]
            for q in range(p + 1, limit):
                j = bucket[q]
                candidate_pairs.add((i, j) if i < j else (j, i))

    links: list[dict[str, Any]] = []
    comparisons_evaluated = 0
    for i, j in sorted(candidate_pairs):
        comparisons_evaluated += 1
        ri, rj = normalized[i], normalized[j]
        reasons = _pair_reasons(ri, rj, name_threshold)
        if reasons:
            confidence, breakdown, match_tier = compute_link_confidence(reasons, weights=weights)
            if confidence >= threshold:
                uf.union(i, j)
                links.append(
                    {
                        "source": ri["report_id"],
                        "target": rj["report_id"],
                        "reasons": reasons,
                        "confidence": confidence,
                        "match_tier": match_tier,
                        "signal_breakdown": breakdown,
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
        "comparisons_evaluated": comparisons_evaluated,
        "brute_force_pairs": (n * (n - 1)) // 2,
        "min_confidence": threshold,
    }


class IncrementalEntityRegistry:
    """Thread-safe persistent incremental entity resolver with stable CLU-* IDs."""

    def __init__(self, name_threshold: float = 0.88) -> None:
        self.name_threshold = name_threshold
        self._lock = threading.RLock()
        self._records: list[dict[str, Any]] = []
        self._key_index: dict[str, list[int]] = {}
        self._name_blocks: dict[str, list[int]] = {}
        self._parent: list[int] = []
        self._cluster_ids: dict[int, str] = {}

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
            self._key_index.clear()
            self._name_blocks.clear()
            self._parent.clear()
            self._cluster_ids.clear()

    def _find(self, x: int) -> int:
        while self._parent[x] != x:
            self._parent[x] = self._parent[self._parent[x]]
            x = self._parent[x]
        return x

    def _union(self, a: int, b: int) -> int:
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            return ra
        keep, drop = (ra, rb) if ra < rb else (rb, ra)
        self._parent[drop] = keep
        self._cluster_ids.pop(drop, None)
        return keep

    def ingest_record(self, rec: dict[str, Any]) -> dict[str, Any]:
        norm = {
            "report_id": str(rec.get("report_id") or f"INC-ENT-{len(self._records) + 1}"),
            "phone": normalize_phone(rec.get("phone", "")),
            "vpa": normalize_vpa(rec.get("vpa", "")),
            "ifsc": normalize_ifsc(rec.get("ifsc", "")),
            "account": re.sub(r"\s+", "", rec.get("account", "")),
            "name": (rec.get("name") or "").strip(),
        }
        with self._lock:
            idx = len(self._records)
            self._records.append(norm)
            self._parent.append(idx)

            candidates: set[int] = set()
            exact_keys = []
            if norm["phone"]:
                exact_keys.append(f"ph:{norm['phone']}")
            if norm["vpa"]:
                exact_keys.append(f"vpa:{norm['vpa']}")
            if norm["account"]:
                exact_keys.append(f"acct:{norm['ifsc']}:{norm['account']}")

            for ek in exact_keys:
                candidates.update(self._key_index.get(ek, []))
                self._key_index.setdefault(ek, []).append(idx)

            for bkey in _name_blocking_keys(norm["name"]):
                candidates.update(self._name_blocks.get(bkey, [])[:200])
                self._name_blocks.setdefault(bkey, []).append(idx)

            matched_reasons: list[dict[str, Any]] = []
            for cand in sorted(candidates):
                reasons = _pair_reasons(self._records[cand], norm, self.name_threshold)
                if reasons:
                    self._union(cand, idx)
                    matched_reasons.append(
                        {"matched_report_id": self._records[cand]["report_id"], "reasons": reasons}
                    )

            root = self._find(idx)
            cluster_id = self._cluster_ids.get(root)
            if cluster_id is None:
                digest = hashlib.sha256(self._records[root]["report_id"].encode("utf-8")).hexdigest()[:8].upper()
                cluster_id = f"CLU-{digest}"
                self._cluster_ids[root] = cluster_id

            members = [
                self._records[i]["report_id"]
                for i in range(len(self._records))
                if self._find(i) == root
            ]
            return {
                "cluster_id": cluster_id,
                "members": members,
                "matched_links": matched_reasons,
            }

    def get_cluster(self, cluster_id: str) -> dict[str, Any] | None:
        with self._lock:
            target_root = next((r for r, cid in self._cluster_ids.items() if cid == cluster_id), None)
            if target_root is None:
                return None
            members = [
                self._records[i]
                for i in range(len(self._records))
                if self._find(i) == target_root
            ]
            return {
                "cluster_id": cluster_id,
                "member_count": len(members),
                "members": [dict(m) for m in members],
            }


entity_registry = IncrementalEntityRegistry()
