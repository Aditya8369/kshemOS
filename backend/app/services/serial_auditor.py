from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

SERIAL_PATTERN = re.compile(r"^(\d[A-Z]{2})\s*(\d{6})$")

VALID_DENOMINATIONS = {10, 20, 50, 100, 200, 500}

DISALLOWED_PREFIX_LETTERS = {"I", "O", "X", "Y", "Z"}

KNOWN_COUNTERFEIT_SERIES = [
    {
        "series_id": "CF-500-9AC",
        "denomination": 500,
        "prefix": "9AC",
        "range_start": 440100,
        "range_end": 440999,
        "advisory": "High-frequency counterfeit 500-rupee batch reported in western Maharashtra & Gujarat seizures.",
    },
    {
        "series_id": "CF-500-2BN",
        "denomination": 500,
        "prefix": "2BN",
        "range_start": 781000,
        "range_end": 782500,
        "advisory": "Cloned 2BN series lacking latent floral numeral & micro-lettering alignment.",
    },
    {
        "series_id": "CF-200-4KD",
        "denomination": 200,
        "prefix": "4KD",
        "range_start": 112000,
        "range_end": 112450,
        "advisory": "Known counterfeit 200-rupee serial block flagged in transit cash seizures.",
    },
    {
        "series_id": "CF-100-7PL",
        "denomination": 100,
        "prefix": "7PL",
        "range_start": 550000,
        "range_end": 550300,
        "advisory": "Synthetic 7PL series with non-fluorescent security thread.",
    },
]


def _normalize_serial(raw_serial: str) -> str:
    cleaned = re.sub(r"[\s\-]+", "", (raw_serial or "").strip().upper())
    match = SERIAL_PATTERN.match(cleaned)
    if not match:
        return cleaned
    return f"{match.group(1)} {match.group(2)}"


def _render_seizure_log_html(report: dict) -> str:
    rows_html = "".join(
        f"<tr>"
        f"<td>{item['index']}</td>"
        f"<td><code>{escape(item['normalized_serial'])}</code></td>"
        f"<td>INR {item['denomination']}</td>"
        f"<td><strong>{escape(item['status'].upper())}</strong></td>"
        f"<td>{escape(', '.join(item['flags']) or 'None')}</td>"
        f"<td>{escape(item['detail'])}</td>"
        f"</tr>"
        for item in report["audited_notes"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Currency Batch Seizure & Audit Log — {escape(report['batch_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 980px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .tag {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px 18px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="head">
    <span class="tag">COUNTERFEIT CURRENCY BATCH SEIZURE LOG</span>
    <h1>Indian Currency Serial-Number & Denomination Audit Report</h1>
    <div><strong>Batch ID:</strong> <code>{escape(report['batch_id'])}</code> • <strong>Audited (UTC):</strong> <code>{escape(report['audited_at'])}</code></div>
  </div>
  <div class="grid">
    <div><strong>Officer / Handler:</strong> {escape(report['officer_name'])}</div>
    <div><strong>Seizure / Branch Location:</strong> {escape(report['location'])}</div>
    <div><strong>Total Notes Audited:</strong> {report['summary']['total_notes']}</div>
    <div><strong>Flagged / Suspect Notes:</strong> {report['summary']['flagged_count']}</div>
    <div><strong>Duplicate Serials Found:</strong> {report['summary']['duplicate_count']}</div>
    <div><strong>Suspect Face Value:</strong> INR {report['summary']['flagged_face_value_inr']:,.2f}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Serial Number</th>
        <th>Denomination</th>
        <th>Verdict</th>
        <th>Anomaly Codes</th>
        <th>Forensic Notes</th>
      </tr>
    </thead>
    <tbody>{rows_html}</tbody>
  </table>
</body>
</html>"""


def audit_currency_batch(
    notes: list[dict],
    officer_name: str = "Duty Officer — Cash Forensics Desk",
    location: str = "Pune Cyber & Economic Offences Unit",
) -> dict:
    if not notes:
        raise ValueError("Provide at least one currency note entry to audit.")

    seen_counts: dict[str, int] = {}
    prepared = []

    for idx, raw_item in enumerate(notes, start=1):
        denom = int(raw_item.get("denomination", 500))
        norm_serial = _normalize_serial(raw_item.get("serial_number", ""))
        key = f"{denom}:{norm_serial}"
        seen_counts[key] = seen_counts.get(key, 0) + 1
        prepared.append((idx, denom, norm_serial, key))

    audited_notes = []
    flagged_count = 0
    duplicate_count = 0
    invalid_format_count = 0
    known_range_hits = 0
    total_face_value = 0.0
    flagged_face_value = 0.0

    for idx, denom, norm_serial, key in prepared:
        flags = []
        details = []

        if denom in VALID_DENOMINATIONS:
            total_face_value += denom
        else:
            flags.append("INVALID_DENOMINATION")
            details.append(f"INR {denom} is not an active Mahatma Gandhi (New) series denomination.")

        compact = norm_serial.replace(" ", "")
        match = SERIAL_PATTERN.match(compact)

        if not match:
            invalid_format_count += 1
            flags.append("MALFORMED_SERIAL_FORMAT")
            details.append(
                "Expected RBI format: 1 inset digit + 2 uppercase letters + 6 digits (e.g., 4AB 123456)."
            )
        else:
            prefix, digits_str = match.group(1), match.group(2)
            serial_num = int(digits_str)
            letters = prefix[1:]

            if any(ch in DISALLOWED_PREFIX_LETTERS for ch in letters):
                invalid_format_count += 1
                flags.append("NON_STANDARD_PREFIX_LETTER")
                details.append(
                    f"Prefix '{prefix}' contains restricted/ambiguous RBI inset letters (I, O, X, Y, Z)."
                )

            if serial_num == 0:
                invalid_format_count += 1
                flags.append("ZERO_SERIAL_NUMBER")
                details.append("All-zero serial number (000000) is invalid for circulation notes.")

            for entry in KNOWN_COUNTERFEIT_SERIES:
                if (
                    entry["denomination"] == denom
                    and entry["prefix"] == prefix
                    and entry["range_start"] <= serial_num <= entry["range_end"]
                ):
                    known_range_hits += 1
                    flags.append(f"KNOWN_FAKE_RANGE:{entry['series_id']}")
                    details.append(entry["advisory"])

        if seen_counts.get(key, 0) > 1:
            duplicate_count += 1
            flags.append("DUPLICATE_BATCH_SERIAL")
            details.append(
                f"Serial '{norm_serial}' (INR {denom}) appears {seen_counts[key]} times in the same batch — strong cloning indicator."
            )

        is_flagged = len(flags) > 0
        if is_flagged:
            flagged_count += 1
            if denom in VALID_DENOMINATIONS:
                flagged_face_value += denom

        audited_notes.append(
            {
                "index": idx,
                "normalized_serial": norm_serial or "EMPTY",
                "denomination": denom,
                "status": "suspect_counterfeit" if is_flagged else "valid_format",
                "flags": flags,
                "detail": " ".join(details)
                if details
                else "Valid RBI prefix structure; unique serial within batch.",
            }
        )

    now = datetime.now(timezone.utc)
    batch_id = f"CUR-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    report = {
        "batch_id": batch_id,
        "audited_at": now.isoformat(),
        "officer_name": (officer_name or "Duty Officer").strip(),
        "location": (location or "Field Seizure Desk").strip(),
        "summary": {
            "total_notes": len(audited_notes),
            "valid_count": len(audited_notes) - flagged_count,
            "flagged_count": flagged_count,
            "duplicate_count": duplicate_count,
            "invalid_format_count": invalid_format_count,
            "known_range_hits": known_range_hits,
            "total_face_value_inr": round(total_face_value, 2),
            "flagged_face_value_inr": round(flagged_face_value, 2),
        },
        "audited_notes": audited_notes,
    }

    return {
        "report": report,
        "html": _render_seizure_log_html(report),
    }


# ---------------------------------------------------------------------------
# Cross-Case Serial-Range Index & Print-Batch Heatmap Correlation
# ---------------------------------------------------------------------------

SERIAL_SCAN_INDEX: list[dict] = [
    {
        "normalized_serial": "9AC 440125",
        "prefix": "9AC",
        "numeric_part": 440125,
        "denomination": 500,
        "case_id": "CASE-2026-PUNE-041",
        "station_id": "PS-PUNE-EOU-01",
        "station_name": "Pune Economic Offences Wing",
        "scanned_at": "2026-12-01T11:20:00Z",
    },
    {
        "normalized_serial": "9AC 440128",
        "prefix": "9AC",
        "numeric_part": 440128,
        "denomination": 500,
        "case_id": "CASE-2026-THANE-019",
        "station_id": "PS-THANE-CYB-02",
        "station_name": "Thane Cyber & Cash Forensics",
        "scanned_at": "2026-12-03T15:45:00Z",
    },
    {
        "normalized_serial": "2BN 781450",
        "prefix": "2BN",
        "numeric_part": 781450,
        "denomination": 500,
        "case_id": "CASE-2026-SURAT-008",
        "station_id": "PS-SURAT-EOU-03",
        "station_name": "Surat Crime Branch",
        "scanned_at": "2026-12-05T09:10:00Z",
    },
    {
        "normalized_serial": "4KD 112205",
        "prefix": "4KD",
        "numeric_part": 112205,
        "denomination": 200,
        "case_id": "CASE-2026-MUM-112",
        "station_id": "PS-MUM-BKC-01",
        "station_name": "Mumbai BKC Cyber Unit",
        "scanned_at": "2026-12-07T18:30:00Z",
    },
    {
        "normalized_serial": "7PL 550112",
        "prefix": "7PL",
        "numeric_part": 550112,
        "denomination": 100,
        "case_id": "CASE-2026-DEL-077",
        "station_id": "PS-DEL-IFSO-01",
        "station_name": "Delhi IFSO Special Cell",
        "scanned_at": "2026-12-09T14:05:00Z",
    },
]


def cross_correlate_serial_batch(
    notes: list[dict],
    case_id: str = "CASE-CURRENT-BATCH",
    station_id: str = "PS-LOCAL-DESK",
    station_name: str = "Local Field Seizure Desk",
    record_to_index: bool = True,
) -> dict:
    """
    Cross-correlate a batch of scanned currency notes against previously scanned
    serial numbers, prefixes, denominations, and station IDs.
    Returns duplicate matches, sequential gap anomalies, linked case IDs, and
    a denomination/prefix print-batch heatmap.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    duplicate_matches: list[dict] = []
    linked_case_ids: set[str] = set()
    prefix_groups: dict[tuple[int, str], list[dict]] = {}

    for idx, entry in enumerate(notes, start=1):
        raw_serial = str(entry.get("serial_number", "")).strip()
        denom = int(entry.get("denomination") or 500)
        norm = _normalize_serial(raw_serial)
        match = SERIAL_PATTERN.match(norm.replace(" ", ""))
        if not match:
            continue

        prefix, num_str = match.groups()
        num_val = int(num_str)

        # 1. Check against historical index for exact serial duplicates
        for hist in SERIAL_SCAN_INDEX:
            if hist["normalized_serial"] == norm and hist["denomination"] == denom:
                if hist["case_id"] != case_id:
                    linked_case_ids.add(hist["case_id"])
                duplicate_matches.append({
                    "batch_index": idx,
                    "normalized_serial": norm,
                    "denomination": denom,
                    "matched_case_id": hist["case_id"],
                    "matched_station_id": hist["station_id"],
                    "matched_station_name": hist["station_name"],
                    "previously_scanned_at": hist["scanned_at"],
                })

        # Group by (denomination, prefix) for sequential gap & heatmap analysis
        key = (denom, prefix)
        prefix_groups.setdefault(key, []).append({
            "normalized_serial": norm,
            "numeric_part": num_val,
            "source": "current_batch",
            "case_id": case_id,
            "station_id": station_id,
        })

    # Include historical entries for the same (denom, prefix) to detect cross-case sequential gaps
    for (denom, prefix), group_items in prefix_groups.items():
        for hist in SERIAL_SCAN_INDEX:
            if hist["denomination"] == denom and hist["prefix"] == prefix:
                group_items.append({
                    "normalized_serial": hist["normalized_serial"],
                    "numeric_part": hist["numeric_part"],
                    "source": "historical_index",
                    "case_id": hist["case_id"],
                    "station_id": hist["station_id"],
                })
                if hist["case_id"] != case_id:
                    linked_case_ids.add(hist["case_id"])

    # 2. Detect sequential gap anomalies & build denomination/prefix cluster heatmap
    sequential_gap_anomalies: list[dict] = []
    heatmap_clusters: list[dict] = []

    for (denom, prefix), items in sorted(prefix_groups.items(), key=lambda x: (-len(x[1]), x[0][0], x[0][1])):
        sorted_items = sorted(items, key=lambda x: x["numeric_part"])
        nums = [x["numeric_part"] for x in sorted_items]
        cases_in_cluster = sorted({x["case_id"] for x in sorted_items})
        stations_in_cluster = sorted({x["station_id"] for x in sorted_items})

        # Check consecutive gaps <= 10 (tight print-batch clustering) or identical numeric parts
        tight_pairs = 0
        for i in range(1, len(sorted_items)):
            gap = sorted_items[i]["numeric_part"] - sorted_items[i - 1]["numeric_part"]
            if 0 < gap <= 10:
                tight_pairs += 1
                sequential_gap_anomalies.append({
                    "denomination": denom,
                    "prefix": prefix,
                    "serial_a": sorted_items[i - 1]["normalized_serial"],
                    "serial_b": sorted_items[i]["normalized_serial"],
                    "gap": gap,
                    "cross_case": sorted_items[i - 1]["case_id"] != sorted_items[i]["case_id"],
                    "cases": sorted({sorted_items[i - 1]["case_id"], sorted_items[i]["case_id"]}),
                    "detail": f"Tight sequential proximity (gap={gap}) in {denom}-INR {prefix} series.",
                })

        # Check known counterfeit range overlap
        known_hit = any(
            ks["denomination"] == denom
            and ks["prefix"] == prefix
            and any(ks["range_start"] <= n <= ks["range_end"] for n in nums)
            for ks in KNOWN_COUNTERFEIT_SERIES
        )

        # Compute cluster risk intensity (0 - 100)
        intensity = min(
            100,
            (len(sorted_items) * 15)
            + (tight_pairs * 20)
            + (25 if len(cases_in_cluster) > 1 else 0)
            + (30 if known_hit else 0),
        )
        risk_tier = "CRITICAL" if intensity >= 75 else "HIGH" if intensity >= 45 else "MODERATE"

        heatmap_clusters.append({
            "denomination": denom,
            "prefix": prefix,
            "note_count": len(sorted_items),
            "current_batch_count": sum(1 for x in sorted_items if x["source"] == "current_batch"),
            "historical_count": sum(1 for x in sorted_items if x["source"] == "historical_index"),
            "range_min": f"{prefix} {min(nums):06d}",
            "range_max": f"{prefix} {max(nums):06d}",
            "linked_cases": cases_in_cluster,
            "station_ids": stations_in_cluster,
            "known_counterfeit_series_hit": known_hit,
            "intensity_score": intensity,
            "risk_tier": risk_tier,
        })

    # 3. Optionally record current batch into SERIAL_SCAN_INDEX
    if record_to_index:
        existing_keys = {(h["normalized_serial"], h["denomination"], h["case_id"]) for h in SERIAL_SCAN_INDEX}
        for entry in notes:
            raw_serial = str(entry.get("serial_number", "")).strip()
            denom = int(entry.get("denomination") or 500)
            norm = _normalize_serial(raw_serial)
            match = SERIAL_PATTERN.match(norm.replace(" ", ""))
            if not match:
                continue
            prefix, num_str = match.groups()
            key = (norm, denom, case_id)
            if key not in existing_keys:
                SERIAL_SCAN_INDEX.append({
                    "normalized_serial": norm,
                    "prefix": prefix,
                    "numeric_part": int(num_str),
                    "denomination": denom,
                    "case_id": case_id,
                    "station_id": station_id,
                    "station_name": station_name,
                    "scanned_at": now_iso,
                })
                existing_keys.add(key)

    return {
        "correlated_at": now_iso,
        "case_id": case_id,
        "station_id": station_id,
        "total_notes_checked": len(notes),
        "duplicate_matches_count": len(duplicate_matches),
        "duplicate_matches": duplicate_matches,
        "sequential_gap_anomalies_count": len(sequential_gap_anomalies),
        "sequential_gap_anomalies": sequential_gap_anomalies,
        "linked_case_ids": sorted(linked_case_ids),
        "heatmap_clusters": heatmap_clusters,
        "index_size": len(SERIAL_SCAN_INDEX),
    }