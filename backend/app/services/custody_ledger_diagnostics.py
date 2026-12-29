"""Deterministic custody ledger snapshot diffing and sequence-gap diagnostics."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any


def _canonical_digest(entry: dict[str, Any]) -> str:
    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_seq(entry: dict[str, Any]) -> int:
    for key in ("sequence", "sequence_id", "seq", "index"):
        if key in entry and entry[key] is not None:
            return int(entry[key])
    raise ValueError("Entry is missing a sequence number field")


def _parse_ts(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def diagnose_sequence_integrity(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Scan custody entries for sequence gaps, duplicates, ordering violations, and timestamp regressions."""
    if not entries:
        return {
            "healthy": True,
            "entry_count": 0,
            "gaps": [],
            "duplicates": [],
            "out_of_order_sequences": [],
            "timestamp_regressions": [],
        }

    seen_seqs: set[int] = set()
    duplicates: set[int] = set()
    out_of_order: list[int] = []
    timestamp_regressions: list[dict[str, Any]] = []
    all_seqs: list[int] = []

    prev_seq: int | None = None
    prev_ts: datetime | None = None

    for entry in entries:
        seq = _extract_seq(entry)
        all_seqs.append(seq)

        if seq in seen_seqs:
            duplicates.add(seq)
        seen_seqs.add(seq)

        if prev_seq is not None and seq < prev_seq:
            out_of_order.append(seq)

        cur_ts = _parse_ts(entry.get("timestamp") or entry.get("occurred_at"))
        if prev_ts is not None and cur_ts is not None and cur_ts < prev_ts:
            timestamp_regressions.append(
                {
                    "sequence": seq,
                    "previous_timestamp": prev_ts.isoformat(),
                    "current_timestamp": cur_ts.isoformat(),
                }
            )
        if cur_ts is not None:
            prev_ts = cur_ts
        prev_seq = seq

    sorted_unique = sorted(seen_seqs)
    gaps: list[int] = []
    for i in range(len(sorted_unique) - 1):
        cur, nxt = sorted_unique[i], sorted_unique[i + 1]
        if nxt - cur > 1:
            gaps.extend(range(cur + 1, nxt))

    dup_list = sorted(duplicates)
    out_of_order.sort()
    timestamp_regressions.sort(key=lambda r: r["sequence"])

    healthy = not (gaps or dup_list or out_of_order or timestamp_regressions)
    return {
        "healthy": healthy,
        "entry_count": len(entries),
        "min_sequence": sorted_unique[0],
        "max_sequence": sorted_unique[-1],
        "gaps": gaps,
        "duplicates": dup_list,
        "out_of_order_sequences": out_of_order,
        "timestamp_regressions": timestamp_regressions,
    }


def diff_ledger_snapshots(
    before_entries: list[dict[str, Any]],
    after_entries: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministically diff two custody ledger snapshots to detect added, missing, or modified records."""
    before_map = {_extract_seq(e): e for e in before_entries}
    after_map = {_extract_seq(e): e for e in after_entries}

    before_keys = set(before_map.keys())
    after_keys = set(after_map.keys())

    added_seqs = sorted(after_keys - before_keys)
    missing_seqs = sorted(before_keys - after_keys)
    common_seqs = sorted(before_keys & after_keys)

    modified: list[dict[str, Any]] = []
    unchanged_count = 0

    for seq in common_seqs:
        b_digest = _canonical_digest(before_map[seq])
        a_digest = _canonical_digest(after_map[seq])
        if b_digest != a_digest:
            modified.append(
                {
                    "sequence": seq,
                    "before_sha256": b_digest,
                    "after_sha256": a_digest,
                }
            )
        else:
            unchanged_count += 1

    tamper_suspected = bool(missing_seqs or modified)
    return {
        "before_count": len(before_entries),
        "after_count": len(after_entries),
        "added_sequences": added_seqs,
        "missing_sequences": missing_seqs,
        "modified": modified,
        "unchanged_count": unchanged_count,
        "tamper_suspected": tamper_suspected,
        "identical": not (added_seqs or missing_seqs or modified),
    }
