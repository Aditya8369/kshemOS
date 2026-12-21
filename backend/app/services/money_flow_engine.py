"""Financial Fraud Money Flow Reconstruction, Column Mapping, Graph & Pattern Detection Engine."""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_GRAPH_NODES = 250
MAX_GRAPH_EDGES = 600

REQUIRED_FIELDS = (
    "transaction_id",
    "timestamp",
    "amount",
    "sender_id",
    "recipient_id",
)

DEFAULT_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "transaction_id": ("transaction_id", "txn_id", "utr", "utr_number", "id"),
    "timestamp": ("timestamp", "timestamp_iso", "txn_time", "date", "created_at"),
    "amount": ("amount", "amount_inr", "value", "txn_amount"),
    "currency": ("currency", "ccy"),
    "sender_id": ("sender_id", "sender_account", "from_account", "sender", "remitter"),
    "recipient_id": ("recipient_id", "receiver_account", "to_account", "recipient", "beneficiary"),
    "payment_reference": ("payment_reference", "reference", "ref_no", "utr_number", "utr"),
    "status": ("status", "txn_status"),
    "transaction_type": ("transaction_type", "txn_type", "channel", "mode"),
}


def mask_entity_id(identifier: str) -> str:
    """Mask account or UPI identifiers to protect sensitive financial details."""
    raw = (identifier or "").strip()
    if not raw:
        return "UNKNOWN"
    if "@" in raw:
        local, domain = raw.split("@", 1)
        if len(local) <= 3:
            return f"{local[:1]}***@{domain}"
        return f"{local[:2]}***{local[-1]}@{domain}"
    if len(raw) <= 4:
        return "****"
    return f"{'*' * (len(raw) - 4)}{raw[-4:]}"


def _infer_entity_type(identifier: str) -> str:
    raw = (identifier or "").lower()
    if "@" in raw:
        return "upi"
    if "wallet" in raw or raw.startswith("wlt"):
        return "wallet"
    return "bank_account"


def _parse_iso_ts(raw_ts: str) -> datetime:
    cleaned = (raw_ts or "").strip()
    if not cleaned:
        raise ValueError("Missing transaction timestamp.")
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(cleaned, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"Invalid timestamp format: '{raw_ts}'")
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _auto_detect_mapping(headers: list[str]) -> dict[str, str]:
    lower_map = {h.strip().lower(): h for h in headers if h}
    mapping: dict[str, str] = {}
    for canonical, aliases in DEFAULT_COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower_map:
                mapping[canonical] = lower_map[alias]
                break
    return mapping


def parse_transaction_dataset(
    filename: str,
    raw_bytes: bytes,
    column_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Parse, validate, normalize, and deduplicate a CSV or JSON transaction dataset."""
    if not raw_bytes:
        raise ValueError("Uploaded dataset file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded dataset exceeds the 5 MB maximum file size.")

    lower_name = (filename or "").lower()
    if lower_name.endswith(".csv"):
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        raw_rows = list(reader)
        headers = list(reader.fieldnames or [])
    elif lower_name.endswith(".json"):
        try:
            loaded = json.loads(raw_bytes.decode("utf-8-sig"))
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"Malformed JSON dataset: {exc}") from exc
        if isinstance(loaded, dict) and isinstance(loaded.get("transactions"), list):
            raw_rows = loaded["transactions"]
        elif isinstance(loaded, list):
            raw_rows = loaded
        else:
            raise ValueError("JSON dataset must be an array of transactions or an object with 'transactions' list.")
        headers = list(raw_rows[0].keys()) if raw_rows and isinstance(raw_rows[0], dict) else []
    else:
        raise ValueError("Unsupported dataset format. Upload a .csv or .json file.")

    effective_mapping = _auto_detect_mapping(headers)
    if column_mapping:
        effective_mapping.update({k: v for k, v in column_mapping.items() if v})

    normalized: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    duplicate_count = 0

    for row_idx, row in enumerate(raw_rows, start=1):
        if not isinstance(row, dict):
            errors.append({"row": row_idx, "error": "Row is not a key-value object."})
            continue

        def get_field(canonical: str, default: str = "") -> str:
            col = effective_mapping.get(canonical, canonical)
            val = row.get(col)
            return str(val).strip() if val is not None else default

        missing = [f for f in REQUIRED_FIELDS if not get_field(f)]
        if missing:
            errors.append({"row": row_idx, "error": f"Missing required field(s): {', '.join(missing)}"})
            continue

        txn_id = get_field("transaction_id")
        if txn_id in seen_ids:
            duplicate_count += 1
            continue

        try:
            dt = _parse_iso_ts(get_field("timestamp"))
        except ValueError as exc:
            errors.append({"row": row_idx, "error": str(exc)})
            continue

        raw_amt = get_field("amount").replace(",", "").replace("₹", "").strip()
        try:
            amount = float(raw_amt)
            if amount <= 0:
                raise ValueError("Amount must be greater than 0.")
        except ValueError:
            errors.append({"row": row_idx, "error": f"Invalid amount: '{raw_amt}'"})
            continue

        seen_ids.add(txn_id)
        normalized.append(
            {
                "transaction_id": txn_id,
                "timestamp": dt.isoformat(),
                "amount": round(amount, 2),
                "currency": (get_field("currency", "INR") or "INR").upper(),
                "sender_id": get_field("sender_id"),
                "recipient_id": get_field("recipient_id"),
                "payment_reference": get_field("payment_reference") or txn_id,
                "status": (get_field("status", "completed") or "completed").lower(),
                "transaction_type": (get_field("transaction_type", "transfer") or "transfer").lower(),
            }
        )

    normalized.sort(key=lambda t: t["timestamp"])
    return {
        "detected_headers": headers,
        "applied_mapping": effective_mapping,
        "total_rows": len(raw_rows),
        "valid_count": len(normalized),
        "duplicate_count": duplicate_count,
        "error_count": len(errors),
        "errors": errors[:50],
        "transactions": normalized,
    }


def _filter_transactions(
    transactions: list[dict[str, Any]],
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    entity_query: str | None = None,
    status: str | None = None,
    transaction_type: str | None = None,
) -> list[dict[str, Any]]:
    result = []
    q = (entity_query or "").strip().lower()
    st = (status or "").strip().lower()
    tt = (transaction_type or "").strip().lower()

    for txn in transactions:
        ts = txn["timestamp"]
        if date_from and ts < date_from:
            continue
        if date_to and ts > date_to:
            continue
        if min_amount is not None and txn["amount"] < min_amount:
            continue
        if max_amount is not None and txn["amount"] > max_amount:
            continue
        if st and txn["status"] != st:
            continue
        if tt and txn["transaction_type"] != tt:
            continue
        if q and q not in txn["sender_id"].lower() and q not in txn["recipient_id"].lower() and q not in txn["transaction_id"].lower():
            continue
        result.append(txn)
    return result


def reconstruct_money_flow(
    transactions: list[dict[str, Any]],
    *,
    rapid_window_minutes: int = 60,
    fan_in_min_sources: int = 3,
    high_freq_min_txns: int = 5,
    date_from: str | None = None,
    date_to: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    entity_query: str | None = None,
    status: str | None = None,
    transaction_type: str | None = None,
) -> dict[str, Any]:
    """Reconstruct directed transaction graph, intermediary accounts, and deterministic suspicious patterns."""
    filtered = _filter_transactions(
        transactions,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        entity_query=entity_query,
        status=status,
        transaction_type=transaction_type,
    )

    entity_stats: dict[str, dict[str, Any]] = {}
    incoming_by_node: dict[str, list[dict[str, Any]]] = defaultdict(list)
    outgoing_by_node: dict[str, list[dict[str, Any]]] = defaultdict(list)
    adjacency: dict[str, set[str]] = defaultdict(set)

    def ensure_entity(eid: str) -> dict[str, Any]:
        if eid not in entity_stats:
            entity_stats[eid] = {
                "id": eid,
                "masked_id": mask_entity_id(eid),
                "entity_type": _infer_entity_type(eid),
                "incoming_total": 0.0,
                "outgoing_total": 0.0,
                "incoming_count": 0,
                "outgoing_count": 0,
                "connected_entities": set(),
                "transaction_refs": [],
            }
        return entity_stats[eid]

    edges: list[dict[str, Any]] = []
    for txn in filtered:
        s = ensure_entity(txn["sender_id"])
        r = ensure_entity(txn["recipient_id"])
        amt = float(txn["amount"])
        s["outgoing_total"] = round(s["outgoing_total"] + amt, 2)
        s["outgoing_count"] += 1
        s["connected_entities"].add(txn["recipient_id"])
        s["transaction_refs"].append(txn["payment_reference"])

        r["incoming_total"] = round(r["incoming_total"] + amt, 2)
        r["incoming_count"] += 1
        r["connected_entities"].add(txn["sender_id"])
        r["transaction_refs"].append(txn["payment_reference"])

        outgoing_by_node[txn["sender_id"]].append(txn)
        incoming_by_node[txn["recipient_id"]].append(txn)
        adjacency[txn["sender_id"]].add(txn["recipient_id"])

        edges.append(
            {
                "id": txn["transaction_id"],
                "source": txn["sender_id"],
                "target": txn["recipient_id"],
                "source_masked": s["masked_id"],
                "target_masked": r["masked_id"],
                "amount": amt,
                "currency": txn["currency"],
                "timestamp": txn["timestamp"],
                "payment_reference": txn["payment_reference"],
                "status": txn["status"],
                "transaction_type": txn["transaction_type"],
            }
        )

    # Pattern Detection (deterministic, documented thresholds)
    patterns: list[dict[str, Any]] = []

    # A. Rapid Fund Movement
    for eid in entity_stats:
        inc_list = incoming_by_node.get(eid, [])
        out_list = outgoing_by_node.get(eid, [])
        if inc_list and out_list:
            for inc_t in inc_list:
                inc_dt = _parse_iso_ts(inc_t["timestamp"])
                for out_t in out_list:
                    out_dt = _parse_iso_ts(out_t["timestamp"])
                    diff_min = (out_dt - inc_dt).total_seconds() / 60.0
                    if 0 <= diff_min <= rapid_window_minutes:
                        patterns.append(
                            {
                                "rule": "rapid_fund_movement",
                                "severity": "high",
                                "entity_id": eid,
                                "masked_entity": mask_entity_id(eid),
                                "explanation": (
                                    f"Entity received {inc_t['amount']} {inc_t['currency']} and forwarded "
                                    f"{out_t['amount']} {out_t['currency']} within {round(diff_min, 1)} minutes "
                                    f"(threshold: {rapid_window_minutes} min)."
                                ),
                                "supporting_references": [inc_t["payment_reference"], out_t["payment_reference"]],
                            }
                        )
                        break

    # B. Multiple Incoming Transfers & C. Consolidated Outgoing
    for eid, inc_list in incoming_by_node.items():
        unique_sources = {t["sender_id"] for t in inc_list}
        if len(unique_sources) >= fan_in_min_sources:
            patterns.append(
                {
                    "rule": "multiple_incoming_transfers",
                    "severity": "medium",
                    "entity_id": eid,
                    "masked_entity": mask_entity_id(eid),
                    "explanation": (
                        f"Entity received incoming transfers from {len(unique_sources)} distinct sources "
                        f"(threshold: {fan_in_min_sources})."
                    ),
                    "supporting_references": [t["payment_reference"] for t in inc_list[:10]],
                }
            )
            out_list = outgoing_by_node.get(eid, [])
            if out_list:
                patterns.append(
                    {
                        "rule": "consolidated_outgoing_transfers",
                        "severity": "high",
                        "entity_id": eid,
                        "masked_entity": mask_entity_id(eid),
                        "explanation": (
                            f"Entity aggregated funds from {len(unique_sources)} sources followed by "
                            f"{len(out_list)} outgoing transfer(s)."
                        ),
                        "supporting_references": [t["payment_reference"] for t in (inc_list[:5] + out_list[:5])],
                    }
                )

    # D. Circular Transaction Paths (bounded DFS)
    found_cycles: set[tuple[str, ...]] = set()
    for start in list(adjacency.keys())[:100]:
        stack: list[tuple[str, list[str]]] = [(start, [start])]
        while stack and len(found_cycles) < 20:
            curr, path = stack.pop()
            if len(path) > 5:
                continue
            for nxt in adjacency.get(curr, ()):
                if nxt == start and len(path) >= 2:
                    cycle = tuple(path)
                    min_idx = cycle.index(min(cycle))
                    canon = cycle[min_idx:] + cycle[:min_idx]
                    found_cycles.add(canon)
                elif nxt not in path:
                    stack.append((nxt, path + [nxt]))

    for cyc in sorted(found_cycles):
        patterns.append(
            {
                "rule": "circular_transaction_path",
                "severity": "high",
                "entity_id": cyc[0],
                "masked_entity": mask_entity_id(cyc[0]),
                "explanation": (
                    f"Potential circular transfer loop detected across {len(cyc)} entities: "
                    f"{' -> '.join(mask_entity_id(c) for c in cyc)} -> {mask_entity_id(cyc[0])}."
                ),
                "supporting_references": [],
            }
        )

    # E. High-Frequency & F. Intermediary Accounts
    intermediaries: list[str] = []
    for eid, st in entity_stats.items():
        total_tx = st["incoming_count"] + st["outgoing_count"]
        if total_tx >= high_freq_min_txns:
            patterns.append(
                {
                    "rule": "high_frequency_transactions",
                    "severity": "medium",
                    "entity_id": eid,
                    "masked_entity": st["masked_id"],
                    "explanation": f"Entity participated in {total_tx} transactions (threshold: {high_freq_min_txns}).",
                    "supporting_references": st["transaction_refs"][:10],
                }
            )
        if st["incoming_count"] > 0 and st["outgoing_count"] > 0:
            intermediaries.append(eid)
            patterns.append(
                {
                    "rule": "intermediary_account_pattern",
                    "severity": "medium",
                    "entity_id": eid,
                    "masked_entity": st["masked_id"],
                    "explanation": (
                        f"Entity both received ({st['incoming_count']}) and forwarded ({st['outgoing_count']}) funds."
                    ),
                    "supporting_references": st["transaction_refs"][:10],
                }
            )

    nodes = [
        {
            "id": st["id"],
            "masked_id": st["masked_id"],
            "entity_type": st["entity_type"],
            "incoming_total": st["incoming_total"],
            "outgoing_total": st["outgoing_total"],
            "incoming_count": st["incoming_count"],
            "outgoing_count": st["outgoing_count"],
            "connected_count": len(st["connected_entities"]),
            "is_intermediary": st["id"] in intermediaries,
            "transaction_refs": st["transaction_refs"][:20],
        }
        for st in entity_stats.values()
    ]
    nodes_truncated = len(nodes) > MAX_GRAPH_NODES
    edges_truncated = len(edges) > MAX_GRAPH_EDGES

    total_volume = round(sum(t["amount"] for t in filtered), 2)
    return {
        "summary": {
            "total_transactions": len(filtered),
            "connected_entities": len(nodes),
            "intermediary_count": len(intermediaries),
            "total_volume": total_volume,
            "indicator_count": len(patterns),
        },
        "graph": {
            "nodes": nodes[:MAX_GRAPH_NODES],
            "edges": edges[:MAX_GRAPH_EDGES],
            "nodes_truncated": nodes_truncated,
            "edges_truncated": edges_truncated,
        },
        "patterns": patterns,
        "timeline": filtered,
        "methodology_note": (
            "Analytical indicators are rule-based observations over uploaded records. "
            "They do not prove ownership, direct fund tracing, or criminal intent."
        ),
    }
