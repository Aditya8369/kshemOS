import csv
from datetime import datetime
import io

DEFAULT_STRUCTURING_THRESHOLD_INR = 50000.0
DEFAULT_DWELL_MINUTES = 15.0


def _parse_iso_or_common_ts(raw_ts: str) -> datetime | None:
    cleaned = (raw_ts or "").strip()
    if not cleaned:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(cleaned.replace("Z", ""), fmt)
        except ValueError:
            continue
    return None


def _parse_csv_rows(csv_text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO((csv_text or "").strip()))
    rows = []
    for raw_row in reader:
        norm = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw_row.items()}
        account_id = norm.get("account_id") or norm.get("account") or norm.get("acc_no") or "UNKNOWN-ACC"
        counterparty = norm.get("counterparty") or norm.get("beneficiary") or norm.get("party") or "UNKNOWN-PARTY"
        direction = (norm.get("direction") or norm.get("type") or "IN").strip().upper()
        if direction in {"CR", "CREDIT", "INFLOW", "DEPOSIT"}:
            direction = "IN"
        elif direction in {"DR", "DEBIT", "OUTFLOW", "WITHDRAWAL"}:
            direction = "OUT"

        raw_amt = (norm.get("amount") or norm.get("amount_inr") or "0").replace(",", "")
        try:
            amount = abs(float(raw_amt))
        except ValueError:
            amount = 0.0

        ts = _parse_iso_or_common_ts(norm.get("timestamp") or norm.get("date") or norm.get("txn_time") or "")
        if amount > 0:
            rows.append(
                {
                    "timestamp": ts,
                    "timestamp_str": ts.isoformat() if ts else (norm.get("timestamp") or "N/A"),
                    "account_id": account_id.upper(),
                    "counterparty": counterparty,
                    "direction": direction,
                    "amount": round(amount, 2),
                    "rail": (norm.get("rail") or norm.get("mode") or "UPI").upper(),
                    "utr": norm.get("utr") or norm.get("ref") or "",
                }
            )
    return rows


def analyze_statement_csv(
    csv_text: str,
    dwell_threshold_minutes: float = DEFAULT_DWELL_MINUTES,
    structuring_threshold_inr: float = DEFAULT_STRUCTURING_THRESHOLD_INR,
) -> dict:
    if not (csv_text or "").strip():
        raise ValueError("Provide CSV bank statement data to scan.")

    transactions = _parse_csv_rows(csv_text)
    if not transactions:
        raise ValueError(
            "No valid transactions parsed. Expected columns: timestamp, account_id, counterparty, direction, amount."
        )

    by_account: dict[str, list[dict]] = {}
    for tx in transactions:
        by_account.setdefault(tx["account_id"], []).append(tx)

    lower_struct = structuring_threshold_inr * 0.80
    ranked_accounts = []

    for acc_id, acc_txs in by_account.items():
        acc_txs.sort(key=lambda x: x["timestamp"] or datetime.min)
        inflows = [t for t in acc_txs if t["direction"] == "IN"]
        outflows = [t for t in acc_txs if t["direction"] == "OUT"]

        total_in = round(sum(t["amount"] for t in inflows), 2)
        total_out = round(sum(t["amount"] for t in outflows), 2)
        unique_senders = sorted({t["counterparty"] for t in inflows})
        unique_receivers = sorted({t["counterparty"] for t in outflows})

        rapid_passthroughs = []
        used_out_indices: set[int] = set()
        for inc in inflows:
            if not inc["timestamp"]:
                continue
            for out_idx, out in enumerate(outflows):
                if out_idx in used_out_indices or not out["timestamp"]:
                    continue
                delta_min = (out["timestamp"] - inc["timestamp"]).total_seconds() / 60.0
                if 0 <= delta_min <= dwell_threshold_minutes:
                    ratio = out["amount"] / inc["amount"] if inc["amount"] > 0 else 0.0
                    if 0.70 <= ratio <= 1.10:
                        used_out_indices.add(out_idx)
                        rapid_passthroughs.append(
                            {
                                "in_time": inc["timestamp_str"],
                                "out_time": out["timestamp_str"],
                                "dwell_minutes": round(delta_min, 1),
                                "in_amount": inc["amount"],
                                "out_amount": out["amount"],
                                "sender": inc["counterparty"],
                                "receiver": out["counterparty"],
                            }
                        )
                        break

        structuring_txs = [
            t
            for t in acc_txs
            if lower_struct <= t["amount"] < structuring_threshold_inr
        ]

        burst_night_txs = [
            t
            for t in acc_txs
            if t["timestamp"] and (t["timestamp"].hour >= 22 or t["timestamp"].hour < 5)
        ]

        risk_score = 0
        flags = []

        if rapid_passthroughs:
            risk_score += min(40, 20 + len(rapid_passthroughs) * 10)
            flags.append(
                {
                    "code": "RAPID_PASSTHROUGH_DWELL",
                    "severity": "critical",
                    "title": f"{len(rapid_passthroughs)} Rapid In/Out Passthrough(s) (≤ {dwell_threshold_minutes:g} min)",
                    "detail": f"Funds exited within minutes of arrival (fastest dwell: {min(p['dwell_minutes'] for p in rapid_passthroughs)} min).",
                }
            )

        if len(structuring_txs) >= 2:
            risk_score += min(30, 14 + len(structuring_txs) * 6)
            flags.append(
                {
                    "code": "STRUCTURING_BELOW_THRESHOLD",
                    "severity": "high",
                    "title": f"Structuring Just Below INR {structuring_threshold_inr:,.0f} ({len(structuring_txs)} Txns)",
                    "detail": f"Repeated transfers between INR {lower_struct:,.0f} and INR {structuring_threshold_inr:,.0f} suggest threshold evasion.",
                }
            )

        if len(unique_senders) >= 3 or len(unique_receivers) >= 3:
            risk_score += 22
            flags.append(
                {
                    "code": "COUNTERPARTY_FAN_SPIKE",
                    "severity": "high",
                    "title": f"Counterparty Fan-In ({len(unique_senders)}) / Fan-Out ({len(unique_receivers)}) Spike",
                    "detail": "High unique counterparty concentration indicates mule aggregation or layering.",
                }
            )

        if burst_night_txs:
            risk_score += 12
            flags.append(
                {
                    "code": "LATE_NIGHT_BURST_ACTIVITY",
                    "severity": "medium",
                    "title": f"{len(burst_night_txs)} Off-Hours / Late-Night Transaction(s)",
                    "detail": "Activity between 22:00 and 05:00 commonly aligns with automated cash-out drains.",
                }
            )

        clamped_score = min(100, risk_score)
        ranked_accounts.append(
            {
                "account_id": acc_id,
                "risk_score": clamped_score,
                "risk_band": "critical" if clamped_score >= 70 else "high" if clamped_score >= 40 else "medium" if clamped_score >= 20 else "low",
                "transaction_count": len(acc_txs),
                "total_inflow_inr": total_in,
                "total_outflow_inr": total_out,
                "unique_fan_in": len(unique_senders),
                "unique_fan_out": len(unique_receivers),
                "rapid_passthrough_count": len(rapid_passthroughs),
                "structuring_count": len(structuring_txs),
                "rapid_passthroughs": rapid_passthroughs,
                "flags": flags,
            }
        )

    ranked_accounts.sort(key=lambda a: a["risk_score"], reverse=True)
    return {
        "total_transactions": len(transactions),
        "unique_accounts": len(ranked_accounts),
        "dwell_threshold_minutes": dwell_threshold_minutes,
        "structuring_threshold_inr": structuring_threshold_inr,
        "suspect_accounts_count": sum(1 for a in ranked_accounts if a["risk_score"] >= 40),
        "ranked_accounts": ranked_accounts,
    }