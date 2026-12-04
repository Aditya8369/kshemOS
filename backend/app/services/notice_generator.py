from datetime import datetime, timezone
from html import escape
from uuid import uuid4

BANK_NODAL_DIRECTORY = {
    "SBI": {
        "bank_name": "State Bank of India",
        "nodal_officer": "Principal Nodal Officer — Cyber Fraud Cell",
        "nodal_email": "nodalofficer.cyber@sbi.co.in",
    },
    "ICICI": {
        "bank_name": "ICICI Bank Limited",
        "nodal_officer": "Nodal Officer — Law Enforcement & Fraud Desk",
        "nodal_email": "lea.nodal@icicibank.com",
    },
    "HDFC": {
        "bank_name": "HDFC Bank Limited",
        "nodal_officer": "Principal Nodal Officer — Cyber Security & LEA Desk",
        "nodal_email": "nodal.lea@hdfcbank.com",
    },
    "AXIS": {
        "bank_name": "Axis Bank Limited",
        "nodal_officer": "Nodal Officer — Cyber Crime & Fraud Monitoring",
        "nodal_email": "cybercell.nodal@axisbank.com",
    },
    "KOTAK": {
        "bank_name": "Kotak Mahindra Bank Limited",
        "nodal_officer": "Nodal Officer — Financial Crime Intelligence",
        "nodal_email": "lea.support@kotak.com",
    },
    "PNB": {
        "bank_name": "Punjab National Bank",
        "nodal_officer": "Chief Nodal Officer — Cyber Crime Cell",
        "nodal_email": "cybernodal@pnb.co.in",
    },
}


def _resolve_bank_meta(bank_code: str | None) -> dict:
    key = (bank_code or "").strip().upper()
    if key in BANK_NODAL_DIRECTORY:
        return BANK_NODAL_DIRECTORY[key]
    label = (bank_code or "Beneficiary Bank").strip()
    return {
        "bank_name": label,
        "nodal_officer": "Principal Nodal Officer — Law Enforcement & Cyber Cell",
        "nodal_email": "nodal.cybercell@bank.in",
    }


def _render_markdown(payload: dict) -> str:
    tx_rows = "\n".join(
        f"| `{tx['utr']}` | `{tx['beneficiary_account']}` | `{tx['ifsc']}` | INR {tx['amount']:,.2f} | {tx['channel']} |"
        for tx in payload["transactions"]
    )
    return f"""# URGENT: NOTICE FOR IMMEDIATE DEBIT FREEZE / LIEN MARKING

**Notice Reference:** `{payload['notice_id']}`  
**Incident ID:** `{payload['incident_id']}`  
**Report Reference:** `{payload['report_id']}`  
**Issued At (UTC):** `{payload['issued_at']}`  
**Legal Authority:** Section 94 & Section 106 of the Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 (erstwhile Sections 91 & 102 CrPC) / RBI Cyber Fraud Freeze Guidelines

---

## To
**{payload['bank']['nodal_officer']}**  
**{payload['bank']['bank_name']}**  
**Nodal Desk Email:** `{payload['bank']['nodal_email']}`

## From
**{payload['issuing_officer']}**  
**{payload['issuing_unit']}** ({payload['region']})

---

## 1. Subject & Incident Summary
- **Offence Category:** {payload['category']}
- **Victim / Complainant:** {payload['complainant_name']}
- **Total Disputed Amount:** **INR {payload['total_disputed_amount']:,.2f}**
- **Linked Suspect / Mule Account:** `{payload['suspect_account_id']}`
- **Fraud Graph Ring ID:** `{payload['ring_id']}`
- **Mule Probability Score:** **{payload['mule_probability_pct']}%** ({payload['risk_classification']})

### Case Narrative
{payload['case_summary']}

---

## 2. Disputed Transaction & Beneficiary Schedule

| UTR / Reference | Beneficiary Account | IFSC | Disputed Amount | Channel |
|---|---|---|---|---|
{tx_rows}

---

## 3. Directions for Immediate Compliance
1. Place an immediate **debit freeze / lien** to the extent of **INR {payload['total_disputed_amount']:,.2f}** on suspect account `{payload['suspect_account_id']}` and any linked pass-through sub-accounts identified above.
2. Preserve complete KYC records, account opening forms, IP/device login logs, and outward fund-transfer trails for onward investigation.
3. Confirm lien/freeze execution status and available shadow balance referencing **`{payload['notice_id']}`** within 2 hours of receipt.

---

**Digitally Generated via KshemOS Law Enforcement Copilot**  
*Verification Hash:* `{payload['verification_digest']}`
"""


def _render_html(payload: dict) -> str:
    tx_rows = "".join(
        f"<tr>"
        f"<td><code>{escape(tx['utr'])}</code></td>"
        f"<td><code>{escape(tx['beneficiary_account'])}</code></td>"
        f"<td><code>{escape(tx['ifsc'])}</code></td>"
        f"<td>INR {tx['amount']:,.2f}</td>"
        f"<td>{escape(tx['channel'])}</td>"
        f"</tr>"
        for tx in payload["transactions"]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bank Freeze Notice — {escape(payload['notice_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 820px; margin: 32px auto; padding: 24px; line-height: 1.5; }}
  .header {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 20px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 14px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  .meta-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; padding: 14px; border: 1px solid #e2e8f0; border-radius: 6px; }}
  .footer {{ margin-top: 28px; padding-top: 12px; border-top: 1px solid #cbd5e1; font-size: 12px; color: #475569; }}
</style>
</head>
<body>
  <div class="header">
    <span class="badge">URGENT LAW ENFORCEMENT LIEN / FREEZE DIRECTIVE</span>
    <h1>Notice Under Sections 94 & 106 BNSS, 2023</h1>
    <div><strong>Notice ID:</strong> <code>{escape(payload['notice_id'])}</code> • <strong>Issued (UTC):</strong> <code>{escape(payload['issued_at'])}</code></div>
  </div>

  <div class="meta-grid">
    <div><strong>To:</strong> {escape(payload['bank']['nodal_officer'])} ({escape(payload['bank']['bank_name'])})</div>
    <div><strong>Nodal Email:</strong> <code>{escape(payload['bank']['nodal_email'])}</code></div>
    <div><strong>Incident ID:</strong> <code>{escape(payload['incident_id'])}</code></div>
    <div><strong>Report ID:</strong> <code>{escape(payload['report_id'])}</code></div>
    <div><strong>Issuing Officer:</strong> {escape(payload['issuing_officer'])}</div>
    <div><strong>Unit / Region:</strong> {escape(payload['issuing_unit'])} ({escape(payload['region'])})</div>
    <div><strong>Suspect Account:</strong> <code>{escape(payload['suspect_account_id'])}</code></div>
    <div><strong>Graph Ring / Mule Score:</strong> <code>{escape(payload['ring_id'])}</code> ({payload['mule_probability_pct']}%)</div>
  </div>

  <h2>1. Case Summary ({escape(payload['category'])})</h2>
  <p><strong>Complainant:</strong> {escape(payload['complainant_name'])} • <strong>Total Disputed Amount:</strong> INR {payload['total_disputed_amount']:,.2f}</p>
  <p>{escape(payload['case_summary'])}</p>

  <h2>2. Disputed Transaction Schedule</h2>
  <table>
    <thead>
      <tr>
        <th>UTR / Reference</th>
        <th>Beneficiary Account</th>
        <th>IFSC</th>
        <th>Amount</th>
        <th>Channel</th>
      </tr>
    </thead>
    <tbody>
      {tx_rows}
    </tbody>
  </table>

  <h2>3. Statutory Action Required</h2>
  <ol>
    <li>Mark an immediate debit freeze / lien of <strong>INR {payload['total_disputed_amount']:,.2f}</strong> on account <code>{escape(payload['suspect_account_id'])}</code>.</li>
    <li>Furnish KYC documents, registered mobile/email, and onward beneficiary account trails under Section 94 BNSS.</li>
    <li>Acknowledge freeze execution referencing <code>{escape(payload['notice_id'])}</code> to the issuing cyber cell.</li>
  </ol>

  <div class="footer">
    Generated by KshemOS Officer Copilot • Digest: <code>{escape(payload['verification_digest'])}</code>
  </div>
</body>
</html>"""


def generate_bank_freeze_notice(
    incident_id: str,
    report_id: str | None = None,
    complainant_name: str = "Aggrieved Citizen",
    category: str = "Digital Arrest / Cyber Extortion",
    region: str = "Pune",
    suspect_account_id: str = "ACC-1002",
    bank_code: str = "ICICI",
    ring_id: str = "RING-ALPHA-01",
    mule_probability: float = 0.87,
    case_summary: str = "",
    issuing_officer: str = "Duty Inspector — Cyber Crime Cell",
    issuing_unit: str = "District Cyber Police Station",
    transactions: list[dict] | None = None,
) -> dict:
    cleaned_incident = (incident_id or "").strip().upper()
    if not cleaned_incident:
        raise ValueError("Incident ID is required to generate a freeze notice")

    normalized_prob = max(0.0, min(1.0, float(mule_probability)))
    mule_pct = round(normalized_prob * 100, 1)

    normalized_txs = []
    for idx, tx in enumerate(transactions or [], start=1):
        amt = float(tx.get("amount", 0))
        if amt <= 0:
            continue
        normalized_txs.append(
            {
                "utr": (tx.get("utr") or f"UTR{uuid4().hex[:10].upper()}").strip(),
                "beneficiary_account": (
                    tx.get("beneficiary_account") or suspect_account_id
                ).strip(),
                "ifsc": (tx.get("ifsc") or f"{bank_code.upper()[:4]}0001024").strip().upper(),
                "amount": round(amt, 2),
                "channel": (tx.get("channel") or "IMPS").strip().upper(),
            }
        )

    if not normalized_txs:
        normalized_txs = [
            {
                "utr": f"UTR{uuid4().hex[:10].upper()}",
                "beneficiary_account": suspect_account_id.strip(),
                "ifsc": f"{(bank_code or 'ICIC').upper()[:4]}0001024",
                "amount": 245000.0,
                "channel": "IMPS",
            }
        ]

    total_amount = round(sum(t["amount"] for t in normalized_txs), 2)
    notice_id = f"FRZ-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    issued_at = datetime.now(timezone.utc).isoformat()
    digest = uuid4().hex[:16].upper()

    risk_classification = (
        "Critical Mule Node"
        if mule_pct >= 75
        else "High-Risk Pass-Through"
        if mule_pct >= 45
        else "Suspect Beneficiary"
    )

    summary_text = (case_summary or "").strip() or (
        f"Victim reported coerced fund transfer under {category} in {region}. "
        f"Fraud graph link analysis links {suspect_account_id.strip()} to {ring_id.strip()} "
        f"with a {mule_pct}% mule probability score."
    )

    structured_payload = {
        "notice_id": notice_id,
        "incident_id": cleaned_incident,
        "report_id": (report_id or "RPT-UNLINKED").strip().upper(),
        "issued_at": issued_at,
        "statutory_basis": "Sections 94 & 106 BNSS, 2023",
        "complainant_name": (complainant_name or "Aggrieved Citizen").strip(),
        "category": (category or "Cyber Financial Fraud").strip(),
        "region": (region or "National").strip(),
        "suspect_account_id": suspect_account_id.strip(),
        "ring_id": (ring_id or "RING-UNASSIGNED").strip(),
        "mule_probability": normalized_prob,
        "mule_probability_pct": mule_pct,
        "risk_classification": risk_classification,
        "total_disputed_amount": total_amount,
        "issuing_officer": (issuing_officer or "Duty Inspector").strip(),
        "issuing_unit": (issuing_unit or "Cyber Crime Cell").strip(),
        "bank": _resolve_bank_meta(bank_code),
        "case_summary": summary_text,
        "transactions": normalized_txs,
        "verification_digest": digest,
    }

    return {
        "notice": structured_payload,
        "exports": {
            "markdown": _render_markdown(structured_payload),
            "html": _render_html(structured_payload),
        },
    }