"""Deterministic bank statement CSV parser & rapid-passthrough mule-pattern anomaly scorer."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
from typing import Any

MAX_CSV_ROWS = 5_000

_TS_ALIASES = ("timestamp", "date", "txn_date", "transaction_date", "datetime")
_DEBIT_ALIASES = ("debit", "withdrawal", "dr_amount", "debit_inr")
_CREDIT_ALIASES = ("credit", "deposit", "cr_amount", "credit_inr")
_AMOUNT_ALIASES = ("amount", "amount_inr", "txn_amount")
_TYPE_ALIASES = ("type", "dr_cr", "direction")
_DESC_ALIASES = ("description", "narration", "counterparty", "remarks")

_DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y",
)


class StatementParseError(ValueError):
    """Raised when bank statement CSV parsing fails with line-numbered diagnostics."""

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        super().__init__(f"Invalid bank statement CSV ({len(errors)} error(s))")
        self.errors = errors


def _pick_header(headers_map: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in headers_map:
            return headers_map[alias]
    return None


def _parse_timestamp(raw: str) -> datetime:
    text = (raw or "").strip()
    if not text:
        raise ValueError("Missing timestamp")
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized timestamp format: '{text}'")


def _parse_amount(raw: str) -> float:
    cleaned = (raw or "").strip().replace(",", "")
    if not cleaned:
        return 0.0
    value = float(cleaned)
    if value < 0:
        raise ValueError(f"Negative amount not allowed: {value}")
    return value


def parse_canonical_statement_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse bank statement CSV into canonical UTC-timestamped transactions with line-numbered errors."""
    if not csv_text or not csv_text.strip():
        raise StatementParseError([{"line": 1, "field": "csv", "message": "CSV content is empty"}])

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise StatementParseError([{"line": 1, "field": "header", "message": "Missing CSV header row"}])

    headers_map = {h.strip().lower(): h for h in reader.fieldnames if h and h.strip()}
    ts_col = _pick_header(headers_map, _TS_ALIASES)
    debit_col = _pick_header(headers_map, _DEBIT_ALIASES)
    credit_col = _pick_header(headers_map, _CREDIT_ALIASES)
    amount_col = _pick_header(headers_map, _AMOUNT_ALIASES)
    type_col = _pick_header(headers_map, _TYPE_ALIASES)
    desc_col = _pick_header(headers_map, _DESC_ALIASES)

    if not ts_col:
        raise StatementParseError(
            [{"line": 1, "field": "timestamp", "message": "Missing timestamp/date column"}]
        )
    if not ((debit_col and credit_col) or amount_col):
        raise StatementParseError(
            [{"line": 1, "field": "amount", "message": "Missing debit/credit or amount column"}]
        )

    errors: list[dict[str, Any]] = []
    transactions: list[dict[str, Any]] = []

    for line_no, row in enumerate(reader, start=2):
        if len(transactions) >= MAX_CSV_ROWS:
            errors.append(
                {"line": line_no, "field": "csv", "message": f"Exceeded maximum {MAX_CSV_ROWS} rows"}
            )
            break
        try:
            ts = _parse_timestamp(row.get(ts_col, ""))
        except ValueError as exc:
            errors.append({"line": line_no, "field": ts_col, "message": str(exc)})
            continue

        try:
            if debit_col and credit_col:
                debit = _parse_amount(row.get(debit_col, ""))
                credit = _parse_amount(row.get(credit_col, ""))
                if credit > 0 and debit == 0:
                    direction, amount = "credit", credit
                elif debit > 0 and credit == 0:
                    direction, amount = "debit", debit
                elif credit == 0 and debit == 0:
                    continue
                else:
                    raise ValueError("Row cannot contain both positive debit and positive credit")
            else:
                amount = _parse_amount(row.get(amount_col or "", ""))
                if amount == 0:
                    continue
                raw_type = (row.get(type_col, "") if type_col else "").strip().lower()
                if raw_type in {"cr", "credit", "in", "inflow", "deposit"}:
                    direction = "credit"
                elif raw_type in {"dr", "debit", "out", "outflow", "withdrawal"}:
                    direction = "debit"
                else:
                    raise ValueError(f"Missing or invalid transaction type '{raw_type}'")
        except ValueError as exc:
            errors.append({"line": line_no, "field": "amount", "message": str(exc)})
            continue

        transactions.append(
            {
                "row_index": line_no,
                "timestamp": ts,
                "timestamp_iso": ts.isoformat(),
                "direction": direction,
                "amount_inr": round(amount, 2),
                "description": (row.get(desc_col, "") if desc_col else "").strip(),
            }
        )

    if errors:
        raise StatementParseError(errors)

    transactions.sort(key=lambda t: (t["timestamp"], t["row_index"]))
    return transactions


def score_rapid_passthrough_csv(
    csv_text: str,
    *,
    window_minutes: float = 15.0,
    passthrough_ratio_threshold: float = 0.80,
) -> dict[str, Any]:
    """Deterministically detect rapid inflow-followed-by-outflow mule-pattern anomalies."""
    if window_minutes <= 0:
        raise ValueError("window_minutes must be > 0")
    if not (0.0 < passthrough_ratio_threshold <= 1.0):
        raise ValueError("passthrough_ratio_threshold must be in (0.0, 1.0]")

    txns = parse_canonical_statement_csv(csv_text)
    flagged_events: list[dict[str, Any]] = []
    window_seconds = window_minutes * 60.0

    total_credits = sum(t["amount_inr"] for t in txns if t["direction"] == "credit")
    total_debits = sum(t["amount_inr"] for t in txns if t["direction"] == "debit")

    for i, inflow in enumerate(txns):
        if inflow["direction"] != "credit":
            continue
        matched_outflows: list[dict[str, Any]] = []
        outflow_sum = 0.0
        last_elapsed_min = 0.0

        for j in range(i + 1, len(txns)):
            cand = txns[j]
            elapsed_s = (cand["timestamp"] - inflow["timestamp"]).total_seconds()
            if elapsed_s > window_seconds:
                break
            if cand["direction"] != "debit":
                continue
            matched_outflows.append(cand)
            outflow_sum += cand["amount_inr"]
            last_elapsed_min = round(elapsed_s / 60.0, 2)

        ratio = round(outflow_sum / inflow["amount_inr"], 4) if inflow["amount_inr"] > 0 else 0.0
        if matched_outflows and ratio >= passthrough_ratio_threshold:
            flagged_events.append(
                {
                    "inflow_row_index": inflow["row_index"],
                    "inflow_amount_inr": inflow["amount_inr"],
                    "inflow_timestamp": inflow["timestamp_iso"],
                    "outflow_row_indices": [o["row_index"] for o in matched_outflows],
                    "outflow_total_inr": round(outflow_sum, 2),
                    "outflow_count": len(matched_outflows),
                    "passthrough_ratio": ratio,
                    "elapsed_minutes": last_elapsed_min,
                    "flags": (
                        ["RAPID_PASSTHROUGH", "MULTI_OUTFLOW_SPLIT"]
                        if len(matched_outflows) > 1
                        else ["RAPID_PASSTHROUGH"]
                    ),
                }
            )

    base_score = 0.0
    if flagged_events:
        max_ratio = max(e["passthrough_ratio"] for e in flagged_events)
        split_bonus = 20.0 if any(e["outflow_count"] > 1 for e in flagged_events) else 0.0
        count_bonus = min(25.0, len(flagged_events) * 12.5)
        base_score = min(100.0, 45.0 * min(1.2, max_ratio) + split_bonus + count_bonus)

    mule_risk_score = int(round(max(0.0, min(100.0, base_score))))
    risk_band = "critical" if mule_risk_score >= 75 else "high" if mule_risk_score >= 50 else "medium" if mule_risk_score >= 25 else "low"

    return {
        "transaction_count": len(txns),
        "total_credits_inr": round(total_credits, 2),
        "total_debits_inr": round(total_debits, 2),
        "window_minutes": window_minutes,
        "passthrough_ratio_threshold": passthrough_ratio_threshold,
        "flagged_count": len(flagged_events),
        "flagged_events": flagged_events,
        "mule_risk_score": mule_risk_score,
        "risk_band": risk_band,
        "note": "Heuristic anomaly indicator only; does not establish criminal activity.",
    }
