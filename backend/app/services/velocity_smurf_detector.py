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


def _parse_tx_timestamp(tx: dict[str, Any]) -> datetime | None:
    raw = tx.get("timestamp_iso") or tx.get("timestamp")
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw
    return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))


def _parse_tx_amount(tx: dict[str, Any]) -> float:
    val = tx.get("amount_inr")
    if val is None:
        val = tx.get("amount", 0.0)
    return float(val or 0.0)


def detect_micro_deposit_smurfing(
    *,
    account_id: str,
    inflows: list[dict[str, Any]],
    outflows: list[dict[str, Any]],
    micro_threshold_inr: float = 50000.0,
    window_seconds: int = 900,
    min_micro_deposits: int = 5,
    sweep_ratio_threshold: float = 0.7,
) -> dict[str, Any]:
    """Detect 5+ micro-deposits (< ₹50,000) within 15m followed by a large outward sweep."""
    micro_inflows = []
    for tx in inflows:
        ts = _parse_tx_timestamp(tx)
        amt = _parse_tx_amount(tx)
        if ts is not None and 0 < amt < micro_threshold_inr:
            micro_inflows.append((ts, amt))
    micro_inflows.sort(key=lambda item: item[0])

    best_count = 0
    best_sum = 0.0
    best_start: datetime | None = None
    best_end: datetime | None = None

    left = 0
    running_sum = 0.0
    for right, (r_ts, r_amt) in enumerate(micro_inflows):
        running_sum += r_amt
        while (r_ts - micro_inflows[left][0]).total_seconds() > window_seconds:
            running_sum -= micro_inflows[left][1]
            left += 1
        win_count = right - left + 1
        if win_count > best_count or (win_count == best_count and running_sum > best_sum):
            best_count = win_count
            best_sum = running_sum
            best_start = micro_inflows[left][0]
            best_end = r_ts

    parsed_outflows = []
    for tx in outflows:
        ts = _parse_tx_timestamp(tx)
        amt = _parse_tx_amount(tx)
        if ts is not None and amt > 0:
            parsed_outflows.append((ts, amt))

    max_outflow = 0.0
    if best_start is not None:
        candidate_outs = [amt for ts, amt in parsed_outflows if ts >= best_start]
        if candidate_outs:
            max_outflow = max(candidate_outs)

    sweep_ratio = round(max_outflow / best_sum, 4) if best_sum > 0 else 0.0
    smurfing_burst_detected = (
        best_count >= min_micro_deposits and sweep_ratio >= sweep_ratio_threshold
    )

    return {
        "account_id": account_id,
        "smurfing_burst_detected": smurfing_burst_detected,
        "inflow_count_15m": best_count,
        "micro_inflow_total_inr": round(best_sum, 2),
        "max_outflow_inr": round(max_outflow, 2),
        "sweep_ratio": sweep_ratio,
        "window_seconds": window_seconds,
        "burst_window_start": best_start.isoformat() if best_start else None,
        "burst_window_end": best_end.isoformat() if best_end else None,
    }
