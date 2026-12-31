from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
UTR_PATTERNS = {
    "UPI": re.compile(r"^\d{12}$"),
    "IMPS": re.compile(r"^\d{12}$"),
    "NEFT": re.compile(r"^[A-Z0-9]{16,22}$", re.I),
    "RTGS": re.compile(r"^[A-Z0-9]{16,22}$", re.I),
}

BANK_PREFIX_DIRECTORY = {
    "SBIN": "State Bank of India",
    "ICIC": "ICICI Bank",
    "HDFC": "HDFC Bank",
    "UTIB": "Axis Bank",
    "KKBK": "Kotak Mahindra Bank",
    "PUNB": "Punjab National Bank",
    "BARB": "Bank of Baroda",
    "CNRB": "Canara Bank",
    "UBIN": "Union Bank of India",
    "IDIB": "Indian Bank",
    "YESB": "Yes Bank",
    "INDB": "IndusInd Bank",
    "FDRL": "Federal Bank",
    "PYTM": "Paytm Payments Bank",
    "AIRP": "Airtel Payments Bank",
}


def validate_ifsc(ifsc: str) -> dict:
    cleaned = (ifsc or "").strip().upper()
    is_valid = bool(IFSC_PATTERN.match(cleaned))
    bank_code = cleaned[:4] if len(cleaned) >= 4 else ""
    bank_name = BANK_PREFIX_DIRECTORY.get(
        bank_code, f"{bank_code} Bank" if bank_code else "Unknown Bank"
    )
    return {
        "ifsc": cleaned,
        "is_valid": is_valid,
        "bank_code": bank_code,
        "bank_name": bank_name,
        "error": None if is_valid else "IFSC must be 11 chars: 4-letter bank code, '0', and 6 alphanumeric branch chars.",
    }


def validate_utr(utr: str, channel: str = "UPI") -> dict:
    cleaned = (utr or "").strip().upper()
    ch = (channel or "UPI").strip().upper()
    pattern = UTR_PATTERNS.get(ch, re.compile(r"^[A-Z0-9]{10,22}$", re.I))
    is_valid = bool(pattern.match(cleaned))
    hint = (
        "12-digit RRN/UTR required for UPI/IMPS."
        if ch in {"UPI", "IMPS"}
        else "16–22 character alphanumeric UTR required for NEFT/RTGS."
    )
    return {
        "utr": cleaned,
        "channel": ch,
        "is_valid": is_valid,
        "error": None if is_valid else hint,
    }


def _estimate_lien_window(elapsed_minutes: float, amount: float, channel: str) -> dict:
    ch = (channel or "UPI").strip().upper()
    if elapsed_minutes <= 60:
        tier = "GOLDEN_HOUR_P1"
        recovery_likelihood = "High (Active Layer-1 Hold Window)"
        sla_target_minutes = 15
    elif elapsed_minutes <= 240:
        tier = "CRITICAL_LAYER2_P2"
        recovery_likelihood = "Moderate (Multi-Hop Freeze Required)"
        sla_target_minutes = 30
    elif elapsed_minutes <= 1440:
        tier = "SAME_DAY_P3"
        recovery_likelihood = "Guarded (Downstream Beneficiary Trace)"
        sla_target_minutes = 60
    else:
        tier = "POST_24H_INVESTIGATION"
        recovery_likelihood = "Low Immediate Shadow Balance (KYC & Trail Freeze)"
        sla_target_minutes = 120

    if ch in {"UPI", "IMPS"} and elapsed_minutes <= 90:
        rail_note = "Instant rail: immediate CFCFRMS ticket dispatch critical before ATM/P2P cash-out."
    elif ch == "RTGS" and amount >= 200000:
        rail_note = "High-value RTGS: flag beneficiary branch nodal desk simultaneously."
    else:
        rail_note = "Standard inter-bank lien queue via 1930 CFCFRMS."

    return {
        "priority_tier": tier,
        "elapsed_minutes": round(elapsed_minutes, 1),
        "recovery_outlook": recovery_likelihood,
        "target_freeze_sla_min": sla_target_minutes,
        "rail_advisory": rail_note,
    }


def _render_packet_html(packet: dict) -> str:
    rows_html = "".join(
        f"<tr>"
        f"<td>{tx['hop_order']}</td>"
        f"<td><code>{escape(tx['timestamp_utc'])}</code></td>"
        f"<td><code>{escape(tx['utr'])}</code> ({escape(tx['channel'])})</td>"
        f"<td>{escape(tx['remitter_bank'])} → {escape(tx['beneficiary_bank'])}<br/>"
        f"<small>A/C: <code>{escape(tx['beneficiary_account'])}</code> | IFSC: <code>{escape(tx['beneficiary_ifsc'])}</code></small></td>"
        f"<td>INR {tx['amount']:,.2f}</td>"
        f"<td><strong>{escape(tx['lien_window']['priority_tier'])}</strong><br/>"
        f"<small>{escape(tx['lien_window']['recovery_outlook'])}</small></td>"
        f"</tr>"
        for tx in packet["transfers"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>1930 / CFCFRMS Complaint Dossier — {escape(packet['packet_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .banner {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .tag {{ display: inline-block; background: #dbeafe; color: #1e40af; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 12px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="banner">
    <span class="tag">NCRP / 1930 CFCFRMS GOLDEN-HOUR DOSSIER</span>
    <h1>Citizen Cyber Financial Fraud Complaint Packet</h1>
    <div><strong>Packet ID:</strong> <code>{escape(packet['packet_id'])}</code> • <strong>Compiled (UTC):</strong> <code>{escape(packet['compiled_at'])}</code></div>
  </div>

  <div class="grid">
    <div><strong>Complainant Name:</strong> {escape(packet['complainant']['full_name'])}</div>
    <div><strong>Registered Mobile:</strong> <code>{escape(packet['complainant']['mobile'])}</code></div>
    <div><strong>State / District:</strong> {escape(packet['complainant']['state'])} / {escape(packet['complainant']['district'])}</div>
    <div><strong>Fraud Category:</strong> {escape(packet['incident']['scam_category'])}</div>
    <div><strong>Suspect Caller / Handle:</strong> <code>{escape(packet['incident']['suspect_contact'])}</code></div>
    <div><strong>Total Disputed Loss:</strong> <strong>INR {packet['summary']['total_disputed_inr']:,.2f}</strong></div>
    <div><strong>Earliest Transfer Age:</strong> {packet['summary']['min_elapsed_minutes']} mins</div>
    <div><strong>Overall Lien Priority:</strong> <strong>{escape(packet['summary']['overall_priority_tier'])}</strong></div>
  </div>

  <h2>Incident Narrative</h2>
  <p>{escape(packet['incident']['narrative'])}</p>

  <h2>Chronological Disputed Transfer Schedule ({packet['summary']['transfer_count']} Transfers)</h2>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Transfer Time (UTC)</th>
        <th>UTR / Rail</th>
        <th>Remitter → Beneficiary</th>
        <th>Amount</th>
        <th>Lien Priority Window</th>
      </tr>
    </thead>
    <tbody>
      {rows_html}
    </tbody>
  </table>

  <p style="margin-top: 20px; font-size: 12px; color: #475569;">
    Submit immediately via National Cyber Crime Helpline <strong>1930</strong> or <strong>https://cybercrime.gov.in</strong>. Keep original SMS/bank debit alerts intact.
  </p>
</body>
</html>"""


def compile_1930_complaint_packet(
    complainant_name: str,
    mobile: str,
    state: str = "Maharashtra",
    district: str = "Pune",
    scam_category: str = "Digital Arrest / Fake Authority Extortion",
    suspect_contact: str = "",
    narrative: str = "",
    transfers: list[dict] | None = None,
) -> dict:
    clean_name = (complainant_name or "").strip()
    clean_mobile = (mobile or "").strip()
    if not clean_name or not clean_mobile:
        raise ValueError("Complainant name and mobile number are required")

    if not transfers:
        raise ValueError("At least one disputed financial transfer is required")

    now = datetime.now(timezone.utc)
    compiled_transfers = []
    validation_errors = []

    for idx, raw_tx in enumerate(transfers, start=1):
        amount = float(raw_tx.get("amount", 0))
        if amount <= 0:
            validation_errors.append(f"Transfer #{idx}: amount must be greater than zero.")
            continue

        channel = (raw_tx.get("channel") or "UPI").strip().upper()
        utr_check = validate_utr(raw_tx.get("utr", ""), channel)
        ifsc_check = validate_ifsc(raw_tx.get("beneficiary_ifsc", ""))

        if not utr_check["is_valid"]:
            validation_errors.append(f"Transfer #{idx}: {utr_check['error']}")
        if not ifsc_check["is_valid"]:
            validation_errors.append(f"Transfer #{idx}: {ifsc_check['error']}")

        raw_ts = (raw_tx.get("timestamp_utc") or "").strip()
        try:
            parsed_ts = (
                datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                if raw_ts
                else now
            )
            if parsed_ts.tzinfo is None:
                parsed_ts = parsed_ts.replace(tzinfo=timezone.utc)
        except ValueError:
            parsed_ts = now

        elapsed_minutes = max(0.0, (now - parsed_ts).total_seconds() / 60.0)
        lien_window = _estimate_lien_window(elapsed_minutes, amount, channel)

        compiled_transfers.append(
            {
                "hop_order": idx,
                "timestamp_utc": parsed_ts.isoformat(),
                "utr": utr_check["utr"],
                "utr_valid": utr_check["is_valid"],
                "channel": channel,
                "amount": round(amount, 2),
                "remitter_bank": (raw_tx.get("remitter_bank") or "Complainant Bank").strip(),
                "beneficiary_account": (raw_tx.get("beneficiary_account") or "").strip() or "UNKNOWN-AC",
                "beneficiary_ifsc": ifsc_check["ifsc"],
                "ifsc_valid": ifsc_check["is_valid"],
                "beneficiary_bank": ifsc_check["bank_name"],
                "lien_window": lien_window,
            }
        )

    if validation_errors:
        raise ValueError(" | ".join(validation_errors))

    compiled_transfers.sort(key=lambda t: t["timestamp_utc"])
    for order, item in enumerate(compiled_transfers, start=1):
        item["hop_order"] = order

    total_inr = round(sum(t["amount"] for t in compiled_transfers), 2)
    min_elapsed = min(t["lien_window"]["elapsed_minutes"] for t in compiled_transfers)
    overall_tier = compiled_transfers[-1]["lien_window"]["priority_tier"]

    packet_id = f"NCRP-1930-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    packet = {
        "packet_id": packet_id,
        "portal_target": "1930 / CFCFRMS / cybercrime.gov.in",
        "compiled_at": now.isoformat(),
        "complainant": {
            "full_name": clean_name,
            "mobile": clean_mobile,
            "state": (state or "Maharashtra").strip(),
            "district": (district or "Pune").strip(),
        },
        "incident": {
            "scam_category": (scam_category or "Cyber Financial Fraud").strip(),
            "suspect_contact": (suspect_contact or "Unknown Caller / VPA").strip(),
            "narrative": (narrative or "").strip()
            or f"Coerced transfer of INR {total_inr:,.2f} reported under {scam_category}.",
        },
        "summary": {
            "transfer_count": len(compiled_transfers),
            "total_disputed_inr": total_inr,
            "min_elapsed_minutes": round(min_elapsed, 1),
            "overall_priority_tier": overall_tier,
            "beneficiary_banks": sorted(
                {t["beneficiary_bank"] for t in compiled_transfers}
            ),
        },
        "transfers": compiled_transfers,
    }

    return {
        "packet": packet,
        "html": _render_packet_html(packet),
    }


def compile_i4c_packet_with_evidence(
    complainant_name: str,
    mobile: str,
    state: str,
    district: str,
    scam_category: str,
    suspect_contact: str,
    narrative: str,
    transfers: list[dict],
    evidence_hashes: list[str] | None = None,
) -> dict:
    """
    Aggregate incident narrative, transaction UTRs, and linked evidence SHA-256
    hashes into a structured I4C / NCRB 1930 complaint schema with downloadable
    JSON and printable HTML/PDF.
    """
    base = compile_1930_complaint_packet(
        complainant_name=complainant_name,
        mobile=mobile,
        state=state,
        district=district,
        scam_category=scam_category,
        suspect_contact=suspect_contact,
        narrative=narrative,
        transfers=transfers,
    )
    packet = base["packet"]
    packet["i4c_schema_version"] = "I4C-NCRB-1930-v2.0"
    packet["linked_evidence_hashes"] = evidence_hashes or []
    packet["completeness_score_pct"] = 100 if (narrative and transfers and evidence_hashes) else 80 if (narrative and transfers) else 50
    return {
        "packet": packet,
        "html": base["html"],
    }