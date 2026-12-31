"""Strict schema validator and deterministic hash-stamped NCRP / I4C complaint packet compiler."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from html import escape
import json
from typing import Any


class PacketValidationError(ValueError):
    """Raised when mandatory NCRP / I4C complaint packet fields fail validation."""

    def __init__(self, errors: list[dict[str, str]]) -> None:
        super().__init__(f"Complaint packet validation failed ({len(errors)} error(s))")
        self.errors = errors


def compile_validated_ncrp_packet(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate mandatory NCRP/I4C fields and emit a deterministic hash-stamped JSON + HTML packet."""
    data = payload if isinstance(payload, dict) else {}
    errors: list[dict[str, str]] = []

    def _req_str(field: str, min_len: int = 1) -> str:
        val = str(data.get(field) or "").strip()
        if len(val) < min_len:
            errors.append({"field": field, "message": f"'{field}' is required (min length {min_len})"})
        return val

    complainant_name = _req_str("complainant_name", 2)
    utr_number = _req_str("utr_number", 6)
    bank_or_vpa = _req_str("bank_or_vpa", 3)
    narrative = _req_str("narrative", 10)
    incident_timestamp = _req_str("incident_timestamp", 10)

    if incident_timestamp:
        try:
            dt = datetime.fromisoformat(incident_timestamp.replace("Z", "+00:00"))
            canonical_ts = (
                dt.replace(tzinfo=timezone.utc).isoformat()
                if dt.tzinfo is None
                else dt.astimezone(timezone.utc).isoformat()
            )
        except ValueError:
            errors.append({"field": "incident_timestamp", "message": "Must be a valid ISO-8601 timestamp"})
            canonical_ts = ""
    else:
        canonical_ts = ""

    raw_amount = data.get("amount_inr")
    try:
        amount_inr = round(float(raw_amount), 2)
        if amount_inr <= 0:
            raise ValueError("must be > 0")
    except (TypeError, ValueError):
        errors.append({"field": "amount_inr", "message": "'amount_inr' must be a positive number"})
        amount_inr = 0.0

    evidence_refs = data.get("evidence_refs") or []
    if not isinstance(evidence_refs, list):
        errors.append({"field": "evidence_refs", "message": "'evidence_refs' must be a list"})
        evidence_refs = []
    clean_refs = sorted({str(r).strip() for r in evidence_refs if str(r).strip()})

    if errors:
        raise PacketValidationError(errors)

    packet_core = {
        "schema_version": "ncrp-i4c-packet-v1",
        "complainant_name": complainant_name,
        "incident_timestamp": canonical_ts,
        "utr_number": utr_number.upper(),
        "amount_inr": amount_inr,
        "bank_or_vpa": bank_or_vpa,
        "narrative": narrative,
        "evidence_refs": clean_refs,
    }
    canonical_json = json.dumps(packet_core, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    packet_sha256 = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    printable_html = (
        f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
        f"<title>NCRP Complaint Packet</title></head><body>"
        f"<h1>NCRP / I4C Complaint Packet</h1>"
        f"<p><strong>Complainant:</strong> {escape(complainant_name)}</p>"
        f"<p><strong>Timestamp (UTC):</strong> {escape(canonical_ts)}</p>"
        f"<p><strong>UTR:</strong> {escape(packet_core['utr_number'])}</p>"
        f"<p><strong>Amount (INR):</strong> {amount_inr:.2f}</p>"
        f"<p><strong>Bank / VPA:</strong> {escape(bank_or_vpa)}</p>"
        f"<p><strong>Narrative:</strong> {escape(narrative)}</p>"
        f"<p><strong>Packet SHA-256:</strong> <code>{packet_sha256}</code></p>"
        f"</body></html>"
    )

    return {
        "packet": {**packet_core, "packet_sha256": packet_sha256},
        "printable_html": printable_html,
    }
