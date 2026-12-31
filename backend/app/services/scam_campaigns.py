from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from itertools import combinations
from urllib.parse import urlsplit

import networkx as nx

from app.services import incidents
from app.services.fraud_graph import get_mutable_graph, graph_mutation
from app.services.fraud_graph_reviews import get_review_history


DEFAULT_THRESHOLDS = {
    "minimum_confidence": 0.35,
    "strong_confidence": 0.65,
    "minimum_shared_indicators": 1,
}

MAX_INCIDENTS = 2000
MAX_CANDIDATE_PAIRS = 10000


def normalize_text(value: str) -> str:
    return " ".join((value or "").casefold().split())


def extract_indicators(incident: dict) -> dict[str, set[str]]:
    """Extract normalized indicators without exposing raw values in graph labels."""
    text = normalize_text(
        incident.get("description", "") + " " +
        incident.get("title", "")
    )

    indicators = defaultdict(set)

    for raw_url in re.findall(
        r"(?:https?://|www\.)[^\s<>'\"]+",
        text,
        flags=re.IGNORECASE,
    ):
        candidate = raw_url.rstrip(".,;:!?)\"]}")
        parsed = urlsplit(
            candidate if "://" in candidate else "https://" + candidate
        )
        domain = (parsed.hostname or "").lower().removeprefix("www.")
        if domain and "." in domain:
            indicators["domain"].add(domain)

    for phone in re.findall(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)", text):
        digits = re.sub(r"\D", "", phone)
        if 10 <= len(digits) <= 15:
            indicators["phone"].add(digits)

    for account in re.findall(
        r"\b(?:upi|vpa)\s*[:=]?\s*([a-z0-9._-]+@[a-z0-9.-]+)\b",
        text,
        flags=re.IGNORECASE,
    ):
        indicators["payment_id"].add(account.casefold())

    for account in re.findall(
        r"\b(?:account|acct|wallet|iban)\s*(?:no\.?|number|id)?\s*[:=#-]?\s*([a-z0-9-]{8,34})\b",
        text,
        flags=re.IGNORECASE,
    ):
        indicators["payment_id"].add(account.casefold())

    linked_account = normalize_text(incident.get("linked_account") or "")
    if linked_account:
        indicators["linked_account"].add(linked_account)

    return dict(indicators)


def _text_similarity(left: str, right: str) -> float:
    a = set(re.findall(r"\w+", normalize_text(left)))
    b = set(re.findall(r"\w+", normalize_text(right)))
    return len(a & b) / len(a | b) if a and b else 0.0


def _edge_id(left: str, right: str) -> str:
    pair = "|".join(sorted((left, right)))
    digest = hashlib.sha256(pair.encode()).hexdigest()[:20]
    return f"CAMPAIGN-{digest}"


def _candidate_pairs(records: list[dict]) -> set[tuple[int, int]]:
    """Use an inverted index to avoid comparing every incident pair."""
    index = defaultdict(list)

    for position, record in enumerate(records):
        for kind, values in record["_indicators"].items():
            for value in values:
                index[(kind, value)].append(position)

    pairs = set()
    for positions in index.values():
        if len(positions) > 1:
            for pair in combinations(positions, 2):
                pairs.add(pair)
                if len(pairs) >= MAX_CANDIDATE_PAIRS:
                    return pairs

    return pairs


def _score_pair(left: dict, right: dict, thresholds: dict) -> dict | None:
    shared = {}
    for kind in set(left["_indicators"]) & set(right["_indicators"]):
        overlap = left["_indicators"][kind] & right["_indicators"][kind]
        if overlap:
            shared[kind] = len(overlap)

    shared_count = sum(shared.values())
    if shared_count < thresholds["minimum_shared_indicators"]:
        return None

    text_score = _text_similarity(
        left.get("description", ""),
        right.get("description", ""),
    )

    # Indicator evidence carries more weight than wording overlap.
    indicator_score = min(shared_count / 3, 1.0)
    confidence = min(
        1.0,
        0.75 * indicator_score + 0.25 * text_score,
    )

    if confidence < thresholds["minimum_confidence"]:
        return None

    return {
        "shared_indicators": shared,
        "shared_indicator_count": shared_count,
        "text_similarity": round(text_score, 4),
        "confidence": round(confidence, 4),
    }


@graph_mutation
def _register_candidate_edge(left: dict, right: dict, score: dict) -> str:
    graph = get_mutable_graph()
    left_id = left["id"]
    right_id = right["id"]
    edge_id = _edge_id(left_id, right_id)

    edge = {
        "edge_id": edge_id,
        "source": left_id,
        "target": right_id,
        "relationship_type": "POTENTIAL_SCAM_CAMPAIGN",
        "relationship": "POTENTIAL_SCAM_CAMPAIGN",
        "source_signal": ", ".join(sorted(score["shared_indicators"])),
        "observed_at": None,
        "confidence": score["confidence"],
        "provenance": "inferred",
        "annotation": (
            "Automatically generated candidate. "
            "Requires analyst confirmation; not an incident merge."
        ),
    }

    graph.add_node(left_id, node_type="incident")
    graph.add_node(right_id, node_type="incident")
    graph.add_edge(left_id, right_id, **edge)

    return edge_id


def get_campaign_overview(
    thresholds: dict | None = None,
) -> dict:
    """Return review candidates and confirmed campaign groups."""
    config = {**DEFAULT_THRESHOLDS, **(thresholds or {})}

    minimum = config["minimum_confidence"]
    if not isinstance(minimum, (int, float)) or not 0 <= minimum <= 1:
        raise ValueError("minimum_confidence must be between 0 and 1")

    if config["minimum_shared_indicators"] < 1:
        raise ValueError("minimum_shared_indicators must be positive")

    source_records = incidents.get_feed().get("incidents", [])
    records = [dict(item) for item in source_records[:MAX_INCIDENTS]]

    for record in records:
        record["_indicators"] = extract_indicators(record)

    pairs = _candidate_pairs(records)
    candidates = []
    confirmed_graph = nx.Graph()

    for left_index, right_index in sorted(pairs):
        left = records[left_index]
        right = records[right_index]

        score = _score_pair(left, right, config)
        if score is None:
            continue

        edge_id = _register_candidate_edge(left, right, score)

        try:
            history = get_review_history(edge_id)
            decision = history["current_decision"]
        except KeyError:
            decision = None

        candidate = {
            "edge_id": edge_id,
            "source": left["id"],
            "target": right["id"],
            **score,
            "decision": decision,
            "requires_review": decision is None,
        }
        candidates.append(candidate)

        if decision == "confirm":
            confirmed_graph.add_edge(left["id"], right["id"])

    campaigns = []
    for index, component in enumerate(
        sorted(
            nx.connected_components(confirmed_graph),
            key=lambda group: (-len(group), sorted(group)),
        ),
        start=1,
    ):
        member_ids = sorted(component)
        campaigns.append({
            "campaign_id": f"CAMPAIGN-{index:04d}",
            "incident_count": len(member_ids),
            "incident_ids": member_ids,
            "relationship_count": confirmed_graph.subgraph(
                component
            ).number_of_edges(),
        })

    return {
        "incident_count": len(records),
        "candidate_relationship_count": len(candidates),
        "pending_review_count": sum(
            item["decision"] is None for item in candidates
        ),
        "confirmed_relationship_count": sum(
            item["decision"] == "confirm" for item in candidates
        ),
        "rejected_relationship_count": sum(
            item["decision"] == "reject" for item in candidates
        ),
        "campaign_count": len(campaigns),
        "campaigns": campaigns,
        "relationships": candidates,
        "thresholds": config,
    }
