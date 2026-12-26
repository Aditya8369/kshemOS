from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

NODAL_BANK_DIRECTORY = {
    "SBIN": {
        "bank_name": "State Bank of India",
        "nodal_desk": "SBI Cyber Fraud Nodal Cell",
        "email": "nodal.officer@sbi.co.in",
        "sla_hours": 4,
    },
    "ICIC": {
        "bank_name": "ICICI Bank Limited",
        "nodal_desk": "ICICI Bank Nodal Grievance & LEA Desk",
        "email": "nodal.lea@icicibank.com",
        "sla_hours": 2,
    },
    "HDFC": {
        "bank_name": "HDFC Bank Limited",
        "nodal_desk": "HDFC Bank Cyber Cell & Lien Desk",
        "email": "nodalofficer.lea@hdfcbank.com",
        "sla_hours": 2,
    },
    "UTIB": {
        "bank_name": "Axis Bank Limited",
        "nodal_desk": "Axis Bank Principal Nodal Desk",
        "email": "nodal.officer@axisbank.com",
        "sla_hours": 3,
    },
    "KKBK": {
        "bank_name": "Kotak Mahindra Bank",
        "nodal_desk": "Kotak Bank LEA & Fraud Hold Desk",
        "email": "nodal.officer@kotak.com",
        "sla_hours": 3,
    },
    "PUNB": {
        "bank_name": "Punjab National Bank",
        "nodal_desk": "PNB Cyber Crime Nodal Office",
        "email": "nodal.cyber@pnb.co.in",
        "sla_hours": 4,
    },
    "BARB": {
        "bank_name": "Bank of Baroda",
        "nodal_desk": "Bank of Baroda Principal Nodal Desk",
        "email": "nodal.officer@bankofbaroda.com",
        "sla_hours": 4,
    },
    "CNRB": {
        "bank_name": "Canara Bank",
        "nodal_desk": "Canara Bank Nodal Lien Cell",
        "email": "nodal.officer@canarabank.com",
        "sla_hours": 4,
    },
    "UBIN": {
        "bank_name": "Union Bank of India",
        "nodal_desk": "Union Bank Fraud & LEA Cell",
        "email": "nodal.officer@unionbankofindia.bank",
        "sla_hours": 4,
    },
    "YESB": {
        "bank_name": "Yes Bank Limited",
        "nodal_desk": "Yes Bank Nodal & Cyber Cell Desk",
        "email": "nodal.officer@yesbank.in",
        "sla_hours": 2,
    },
    "INDB": {
        "bank_name": "IndusInd Bank Limited",
        "nodal_desk": "IndusInd LEA Compliance Desk",
        "email": "nodal.officer@indusind.com",
        "sla_hours": 3,
    },
    "PYTM": {
        "bank_name": "Paytm Payments Bank",
        "nodal_desk": "Paytm Payments Bank Nodal & Cyber Desk",
        "email": "nodal.lea@paytmbank.com",
        "sla_hours": 2,
    },
    "AIRP": {
        "bank_name": "Airtel Payments Bank",
        "nodal_desk": "Airtel Payments Bank Nodal Office",
        "email": "nodal.officer@airtelbank.com",
        "sla_hours": 2,
    },
}

DEFAULT_STATUTORY_CITATIONS = [
    "Section 106, Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 (legacy Sec 102 CrPC) — Power of police officer to seize/freeze property alleged to be stolen or found under circumstances creating suspicion of commission of an offence.",
    "Section 94, BNSS, 2023 (legacy Sec 91 CrPC) — Summons to produce document, KYC, account opening form, IP logs, and linked debit trail.",
    "Section 318(4), Bharatiya Nyaya Sanhita (BNS), 2023 & Section 66D, Information Technology Act, 2000 — Cheating by personation using computer resource.",
]


def resolve_bank_nodal_info(ifsc: str) -> dict:
    cleaned = (ifsc or "").strip().upper()
    prefix = cleaned[:4] if len(cleaned) >= 4 else ""
    valid_ifsc = bool(IFSC_PATTERN.match(cleaned))
    meta = NODAL_BANK_DIRECTORY.get(prefix)
    if meta:
        return {
            "ifsc": cleaned,
            "is_valid_ifsc": valid_ifsc,
            "bank_prefix": prefix,
            **meta,
        }
    return {
        "ifsc": cleaned,
        "is_valid_ifsc": valid_ifsc,
        "bank_prefix": prefix or "UNKN",
        "bank_name": f"{prefix} Bank (Unlisted Prefix)" if prefix else "Unknown Beneficiary Bank",
        "nodal_desk": "Principal Nodal Officer / LEA Escalation Desk",
        "email": "nodal.officer@bank-domain-verify.in",
        "sla_hours": 4,
    }


def _render_plain_text_notice(notice: dict) -> str:
    lines = [
        f"URGENT: DEBIT-FREEZE & KYC PRESERVATION NOTICE — REF: {notice['notice_id']}",
        f"DATE (UTC): {notice['generated_at']}",
        f"NCRP / 1930 ACKNOWLEDGEMENT: {notice['ncrp_ack_number']}",
        f"STATION / UNIT: {notice['police_station']} ({notice['district']}, {notice['state']})",
        f"INVESTIGATING OFFICER: {notice['investigating_officer']} ({notice['officer_contact']})",
        "",
        "TO:",
        f"  {notice['primary_bank']['nodal_desk']}",
        f"  {notice['primary_bank']['bank_name']} (IFSC Prefix: {notice['primary_bank']['bank_prefix']})",
        f"  Email: {notice['primary_bank']['email']}",
        "",
        f"SUBJECT: Immediate Lien / Debit Freeze on Beneficiary Account(s) — INR {notice['summary']['total_disputed_inr']:,.2f} ({notice['scam_category']})",
        "",
        "1. STATUTORY AUTHORITY",
    ]
    for citation in notice["statutory_citations"]:
        lines.append(f"   - {citation}")

    lines.extend(["", "2. DISPUTED TRANSFER HOPS TO FREEZE"])
    for hop in notice["transfers"]:
        lines.append(
            f"   #{hop['hop_order']} | UTR: {hop['utr']} | Rail: {hop['channel']} | "
            f"INR {hop['amount']:,.2f} | A/C: {hop['beneficiary_account']} | "
            f"IFSC: {hop['beneficiary_ifsc']} ({hop['bank_name']})"
        )

    lines.extend(
        [
            "",
            "3. REQUIRED ACTION FROM BANK NODAL DESK",
            "   (a) Place immediate debit-freeze / lien on the above beneficiary account(s) up to the disputed amount.",
            "   (b) Preserve and furnish complete KYC, AOF, linked mobile/email, and downstream Layer-2/3 transfer trail.",
            f"   (c) Acknowledge lien reference within {notice['primary_bank']['sla_hours']} hours to {notice['officer_contact']}.",
        ]
    )
    return "\n".join(lines)


def _render_html_notice(notice: dict) -> str:
    hop_rows = "".join(
        f"<tr>"
        f"<td>{h['hop_order']}</td>"
        f"<td><code>{escape(h['utr'])}</code></td>"
        f"<td>{escape(h['channel'])}</td>"
        f"<td><code>{escape(h['beneficiary_account'])}</code></td>"
        f"<td><code>{escape(h['beneficiary_ifsc'])}</code><br/><small>{escape(h['bank_name'])}</small></td>"
        f"<td>INR {h['amount']:,.2f}</td>"
        f"</tr>"
        for h in notice["transfers"]
    )
    statute_items = "".join(
        f"<li>{escape(c)}</li>" for c in notice["statutory_citations"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bank Nodal Debit-Freeze Notice — {escape(notice['notice_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.5; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 10px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">URGENT LAW ENFORCEMENT NOTICE • DEBIT FREEZE / LIEN</span>
    <h1>Bank Nodal Officer Escalation Notice</h1>
    <div><strong>Notice Ref:</strong> <code>{escape(notice['notice_id'])}</code> • <strong>NCRP / 1930 Ack:</strong> <code>{escape(notice['ncrp_ack_number'])}</code></div>
  </div>
  <div class="grid">
    <div><strong>To Nodal Desk:</strong> {escape(notice['primary_bank']['nodal_desk'])}</div>
    <div><strong>Bank:</strong> {escape(notice['primary_bank']['bank_name'])}</div>
    <div><strong>Email:</strong> <code>{escape(notice['primary_bank']['email'])}</code></div>
    <div><strong>Target SLA:</strong> {notice['primary_bank']['sla_hours']} Hours</div>
    <div><strong>Issuing Station:</strong> {escape(notice['police_station'])}, {escape(notice['district'])}</div>
    <div><strong>Investigating Officer:</strong> {escape(notice['investigating_officer'])} ({escape(notice['officer_contact'])})</div>
  </div>
  <h2>1. Statutory Citations</h2>
  <ul>{statute_items}</ul>
  <h2>2. Disputed Transfer Hops ({notice['summary']['transfer_count']}) — Total: INR {notice['summary']['total_disputed_inr']:,.2f}</h2>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>UTR / RRN</th>
        <th>Rail</th>
        <th>Beneficiary A/C</th>
        <th>IFSC / Bank</th>
        <th>Amount</th>
      </tr>
    </thead>
    <tbody>{hop_rows}</tbody>
  </table>
</body>
</html>"""


def build_nodal_freeze_notice(
    ncrp_ack_number: str,
    police_station: str,
    district: str = "Pune",
    state: str = "Maharashtra",
    investigating_officer: str = "PI Cyber Cell",
    officer_contact: str = "cybercell.pune@mahapolice.gov.in",
    scam_category: str = "Cyber Financial Fraud",
    transfers: list[dict] | None = None,
) -> dict:
    if not transfers:
        raise ValueError("At least one transfer hop is required to generate a freeze notice.")

    enriched_transfers = []
    for idx, tx in enumerate(transfers, start=1):
        amount = float(tx.get("amount", 0))
        if amount <= 0:
            continue
        bank_info = resolve_bank_nodal_info(tx.get("beneficiary_ifsc", ""))
        enriched_transfers.append(
            {
                "hop_order": idx,
                "utr": (tx.get("utr") or "").strip().upper(),
                "channel": (tx.get("channel") or "UPI").strip().upper(),
                "beneficiary_account": (tx.get("beneficiary_account") or "").strip(),
                "beneficiary_ifsc": bank_info["ifsc"],
                "bank_prefix": bank_info["bank_prefix"],
                "bank_name": bank_info["bank_name"],
                "nodal_email": bank_info["email"],
                "amount": round(amount, 2),
            }
        )

    if not enriched_transfers:
        raise ValueError("Provide valid transfer hops with amount greater than zero.")

    primary_bank = resolve_bank_nodal_info(enriched_transfers[0]["beneficiary_ifsc"])
    total_inr = round(sum(t["amount"] for t in enriched_transfers), 2)
    now = datetime.now(timezone.utc)
    notice_id = f"FRZ-BNSS-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    notice = {
        "notice_id": notice_id,
        "generated_at": now.isoformat(),
        "ncrp_ack_number": (ncrp_ack_number or "PENDING-1930").strip(),
        "police_station": (police_station or "Cyber Crime Police Station").strip(),
        "district": (district or "Pune").strip(),
        "state": (state or "Maharashtra").strip(),
        "investigating_officer": (investigating_officer or "Investigating Officer").strip(),
        "officer_contact": (officer_contact or "").strip(),
        "scam_category": (scam_category or "Cyber Financial Fraud").strip(),
        "primary_bank": primary_bank,
        "statutory_citations": DEFAULT_STATUTORY_CITATIONS,
        "summary": {
            "transfer_count": len(enriched_transfers),
            "total_disputed_inr": total_inr,
            "unique_banks": sorted({t["bank_name"] for t in enriched_transfers}),
        },
        "transfers": enriched_transfers,
    }

    return {
        "notice": notice,
        "plain_text": _render_plain_text_notice(notice),
        "html": _render_html_notice(notice),
    }