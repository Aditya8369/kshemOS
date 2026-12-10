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