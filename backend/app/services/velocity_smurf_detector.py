"""Real-time UPI & IFSC velocity anomaly & mule-split (smurfing) pattern detector."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def analyze_velocity_splits(
    *,
    source_account: str,
    transfers: list[dict[str, Any]],
    window_seconds: int = 900,
) -> dict[str, Any]:
    """Detect rapid multi-IFSC fan-out structuring and rank mule accounts by freeze priority."""
    if not transfers:
        return {
            "source_account": source_account,
            "smurfing_detected": False,
            "risk_score": 0,
            "tx_count": 0,
            "unique_ifsc_count": 0,
            "cumulative_inr": 0.0,
            "freeze_priority_queue": [],
        }

    parsed = []
    for tx in transfers:
        ts = datetime.fromisoformat(str(tx["timestamp"]).replace("Z", "+00:00"))
        parsed.append(
            {
                "timestamp": ts,
                "dest_account": str(tx["dest_account"]),
                "dest_ifsc": str(tx["dest_ifsc"]).strip().upper(),
                "amount_inr": float(tx["amount_inr"]),
            }
        )
    parsed.sort(key=lambda x: x["timestamp"])

    anchor = parsed[-1]["timestamp"]
    in_window = [t for t in parsed if (anchor - t["timestamp"]).total_seconds() <= window_seconds]

    tx_count = len(in_window)
    unique_ifscs = {t["dest_ifsc"] for t in in_window}
    cumulative_inr = sum(t["amount_inr"] for t in in_window)
    span_sec = max(
        0.0,
        (in_window[-1]["timestamp"] - in_window[0]["timestamp"]).total_seconds(),
    ) if tx_count > 1 else 0.0

    score = 0
    if tx_count >= 3:
        score += 35
    if len(unique_ifscs) >= 3:
        score += 35
    if tx_count >= 3 and span_sec <= 300:
        score += 30
    score = min(100, score)

    by_dest: dict[str, dict[str, Any]] = {}
    for t in in_window:
        entry = by_dest.setdefault(
            t["dest_account"],
            {
                "dest_account": t["dest_account"],
                "dest_ifsc": t["dest_ifsc"],
                "total_received_inr": 0.0,
                "hop_count": 0,
            },
        )
        entry["total_received_inr"] += t["amount_inr"]
        entry["hop_count"] += 1

    freeze_queue = sorted(
        by_dest.values(),
        key=lambda x: (-x["total_received_inr"], -x["hop_count"], x["dest_account"]),
    )

    return {
        "source_account": source_account,
        "smurfing_detected": score >= 70,
        "risk_score": score,
        "tx_count": tx_count,
        "unique_ifsc_count": len(unique_ifscs),
        "cumulative_inr": round(cumulative_inr, 2),
        "span_seconds": span_sec,
        "freeze_priority_queue": freeze_queue,
    }
