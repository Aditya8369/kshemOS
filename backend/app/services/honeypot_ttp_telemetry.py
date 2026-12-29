"""Structured IOC/TTP extraction and engagement telemetry for honeypot transcripts.

Keeps observed transcript artifacts distinct from inferred tactic tags and never
invents syndicate attribution.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

UPI_VPA_RE = re.compile(r"\b([a-zA-Z0-9._-]{2,64}@(?:ybl|okicici|okhdfcbank|okaxis|oksbi|paytm|ibl|axl|upi|sbi|hdfc|icici))\b", re.I)
BANK_ACCOUNT_RE = re.compile(r"(?:a/c|acct|account(?:\s+no\.?|\s+number)?)\s*[:#-]?\s*(\d{9,18})\b", re.I)
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?([6-9]\d{9})(?!\d)")

AGENCY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("CBI", re.compile(r"\b(cbi|central bureau of investigation)\b", re.I)),
    ("ED", re.compile(r"\b(enforcement directorate|\bed officer\b)\b", re.I)),
    ("RBI", re.compile(r"\b(rbi|reserve bank of india)\b", re.I)),
    ("TRAI", re.compile(r"\b(trai|telecom regulatory)\b", re.I)),
    ("Customs", re.compile(r"\b(customs|narcotics|fedex parcel)\b", re.I)),
    ("Supreme Court", re.compile(r"\b(supreme court|high court|magistrate)\b", re.I)),
    ("Income Tax", re.compile(r"\b(income tax|it department)\b", re.I)),
    ("Cyber Cell", re.compile(r"\b(cyber cell|cyber crime branch|police station)\b", re.I)),
]

TACTIC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("authority_impersonation", re.compile(r"\b(cbi|rbi|trai|customs|warrant|officer|supreme court)\b", re.I)),
    ("digital_arrest_coercion", re.compile(r"\b(digital arrest|video call|do not disconnect|stay on camera)\b", re.I)),
    ("escrow_safe_account_lure", re.compile(r"\b(safe account|escrow|verification transfer|refundable deposit)\b", re.I)),
    ("urgency_isolation", re.compile(r"\b(immediately|within \d+ minutes|keep secret|tell no one)\b", re.I)),
]


def _parse_ts(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def extract_honeypot_ttp_telemetry(
    messages: list[dict[str, Any]],
    *,
    session_id: str,
    syndicate_id: str | None = None,
) -> dict[str, Any]:
    """Extract deduplicated IOCs, tactic cues, and engagement telemetry from a session transcript."""
    if not session_id or not session_id.strip():
        raise ValueError("session_id is required.")

    vpas: set[str] = set()
    bank_accounts: set[str] = set()
    callbacks: set[str] = set()
    agencies: set[str] = set()
    tactics: set[str] = set()
    timestamps: list[datetime] = []
    seen_msgs: set[tuple[str, str, str]] = set()
    unique_turns = 0
    duplicates_ignored = 0

    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        text = str(msg.get("text") or msg.get("message") or "").strip()
        if not text:
            continue
        speaker = str(msg.get("speaker") or msg.get("sender") or "unknown").strip()
        ts_raw = str(msg.get("timestamp") or "").strip()
        dedupe_key = (speaker.lower(), text, ts_raw)
        if dedupe_key in seen_msgs:
            duplicates_ignored += 1
            continue
        seen_msgs.add(dedupe_key)
        unique_turns += 1

        ts = _parse_ts(ts_raw)
        if ts is not None:
            timestamps.append(ts)

        for match in UPI_VPA_RE.findall(text):
            vpas.add(match.lower())
        for match in BANK_ACCOUNT_RE.findall(text):
            bank_accounts.add(match)
        for match in PHONE_RE.findall(text):
            callbacks.add(match)
        for agency_name, pat in AGENCY_PATTERNS:
            if pat.search(text):
                agencies.add(agency_name)
        for tactic_id, pat in TACTIC_PATTERNS:
            if pat.search(text):
                tactics.add(tactic_id)

    duration_seconds = 0.0
    if len(timestamps) >= 2:
        duration_seconds = round(max(0.0, (max(timestamps) - min(timestamps)).total_seconds()), 2)

    iocs = {
        "upi_vpas": sorted(vpas),
        "bank_accounts": sorted(bank_accounts),
        "callback_numbers": sorted(callbacks),
        "impersonated_agencies": sorted(agencies),
    }
    intelligence_yield = (
        len(iocs["upi_vpas"])
        + len(iocs["bank_accounts"])
        + len(iocs["callback_numbers"])
        + len(iocs["impersonated_agencies"])
    )

    return {
        "session_id": session_id.strip(),
        "syndicate_id": syndicate_id.strip() if syndicate_id else None,
        "telemetry": {
            "turn_count": unique_turns,
            "duplicates_ignored": duplicates_ignored,
            "duration_seconds": duration_seconds,
            "intelligence_yield": intelligence_yield,
        },
        "observed_iocs": iocs,
        "inferred_tactics": sorted(tactics),
        "assessment_note": (
            "Extracted IOCs reflect observed transcript tokens; inferred tactic tags are heuristic "
            "and do not establish verified syndicate attribution."
        ),
    }
