from datetime import datetime, timedelta, timezone
from html import escape
from uuid import uuid4

RBI_CIRCULAR_REF = (
    "RBI/2017-18/15 DBR.No.Leg.BC.78/09.07.005/2017-18 dated July 6, 2017 "
    "(Customer Protection – Limiting Liability of Customers in Unauthorised Electronic Banking Transactions)"
)

PORTALS = {
    "rbi_cms": "https://cms.rbi.org.in",
    "ncrp": "https://cybercrime.gov.in",
    "helpline": "1930",
}

EVIDENCE_CHECKLIST = [
    "Attach the bank SMS/email debit alert showing the exact timestamp, UTR/RRN, and amount.",
    "Include a copy/screenshot of the 1930 / NCRP acknowledgement number or Police e-FIR.",
    "Attach a copy of the official bank dispute ticket ID and email acknowledgement (keep timestamps).",
    "For cyber-insurance claims, include the FIR/NCRP acknowledgement, bank rejection/closure letter (if any), and policy number.",
    "If the bank does not resolve within 30 days (or rejects despite reporting within 3 working days), escalate on RBI CMS (cms.rbi.org.in).",
]


def _parse_dt(raw_ts: str | None) -> datetime:
    if not (raw_ts or "").strip():
        return datetime.now(timezone.utc)
    cleaned = raw_ts.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _add_working_days(start_dt: datetime, days: int) -> datetime:
    current = start_dt
    added = 0
    while added < days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def _classify_rbi_liability(
    txn_dt: datetime,
    report_dt: datetime,
    shared_credentials_or_otp: bool = False,
) -> dict:
    deadline_3wd = _add_working_days(txn_dt, 3)
    deadline_7wd = _add_working_days(txn_dt, 7)

    if shared_credentials_or_otp:
        return {
            "category": "negligence_review_required",
            "window_label": "Customer-shared OTP / credentials noted",
            "max_customer_liability_inr": None,
            "shadow_reversal_days": 10,
            "note": (
                "Where loss occurs due to customer negligence (e.g., sharing OTP/PIN), the customer generally bears "
                "loss until reporting to the bank; any loss occurring after reporting is typically borne by the bank. "
                "Request provisional review and 1930 lien reversal."
            ),
            "deadline_3wd_utc": deadline_3wd.isoformat(),
            "deadline_7wd_utc": deadline_7wd.isoformat(),
        }

    if report_dt <= deadline_3wd:
        return {
            "category": "zero_liability",
            "window_label": "Reported within 3 working days (Zero Liability window)",
            "max_customer_liability_inr": 0,
            "shadow_reversal_days": 10,
            "note": (
                "Under the RBI 2017 circular, third-party breaches reported within 3 working days generally qualify "
                "for Zero Customer Liability, with shadow credit expected within 10 working days of notification."
            ),
            "deadline_3wd_utc": deadline_3wd.isoformat(),
            "deadline_7wd_utc": deadline_7wd.isoformat(),
        }

    if report_dt <= deadline_7wd:
        return {
            "category": "limited_liability_4_to_7_days",
            "window_label": "Reported within 4–7 working days (Limited Liability window)",
            "max_customer_liability_inr": 25000,
            "shadow_reversal_days": 10,
            "note": (
                "Under the RBI 2017 circular, reporting within 4–7 working days typically caps customer liability "
                "at the transaction value or INR 5,000–25,000 depending on account/card type."
            ),
            "deadline_3wd_utc": deadline_3wd.isoformat(),
            "deadline_7wd_utc": deadline_7wd.isoformat(),
        }

    return {
        "category": "beyond_7_working_days",
        "window_label": "Reported beyond 7 working days",
        "max_customer_liability_inr": None,
        "shadow_reversal_days": 10,
        "note": (
            "Liability beyond 7 working days is generally determined in accordance with the bank's Board-approved policy. "
            "Continue pursuing chargeback and RBI Ombudsman escalation if facts warrant."
        ),
        "deadline_3wd_utc": deadline_3wd.isoformat(),
        "deadline_7wd_utc": deadline_7wd.isoformat(),
    }


def _normalize_utrs(raw_utrs: list[str] | str | None) -> list[str]:
    if not raw_utrs:
        return []
    if isinstance(raw_utrs, list):
        return sorted({str(x).strip().upper() for x in raw_utrs if str(x).strip()})
    parts = [p.strip().upper() for p in raw_utrs.replace(",", "\n").splitlines()]
    return sorted({p for p in parts if p})


def compile_chargeback_packet(
    account_holder_name: str,
    bank_name: str,
    account_or_card_last4: str = "",
    branch_or_nodal_email: str = "",
    customer_email: str = "",
    customer_phone: str = "",
    transaction_timestamp_iso: str = "",
    reported_timestamp_iso: str = "",
    disputed_amount_inr: float = 0.0,
    utr_references: list[str] | str | None = None,
    payment_channel: str = "UPI",
    ncrp_1930_ack: str = "",
    fir_number: str = "",
    cyber_insurance_provider: str = "",
    cyber_insurance_policy_no: str = "",
    shared_credentials_or_otp: bool = False,
    incident_description: str = "",
) -> dict:
    clean_name = (account_holder_name or "").strip()
    clean_bank = (bank_name or "").strip()
    if not clean_name or not clean_bank:
        raise ValueError("Account holder name and bank name are required.")

    txn_dt = _parse_dt(transaction_timestamp_iso)
    report_dt = _parse_dt(reported_timestamp_iso)
    liability = _classify_rbi_liability(txn_dt, report_dt, shared_credentials_or_otp)
    utrs = _normalize_utrs(utr_references)
    utr_str = ", ".join(utrs) if utrs else "To be attached from bank statement"

    now_dt = datetime.now(timezone.utc)
    packet_id = f"CBK-{now_dt.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    last4 = (account_or_card_last4 or "XXXX").strip()[-4:]

    bank_letter_lines = [
        f"FORMAL DISPUTE & ZERO-LIABILITY NOTIFICATION LETTER — REF: {packet_id}",
        f"DATE (UTC): {now_dt.isoformat()}",
        f"TO: The Branch Manager / Principal Nodal Officer, {clean_bank} ({branch_or_nodal_email or 'nodal.officer@bank.example'})",
        f"FROM: {clean_name} | Email: {customer_email or 'N/A'} | Phone: {customer_phone or 'N/A'}",
        f"SUBJECT: Unauthorised {payment_channel} Transaction Dispute (INR {disputed_amount_inr:,.2f}) — A/C/Card ending {last4}",
        "",
        "Dear Sir/Madam,",
        "",
        f"I hereby formally notify {clean_bank} of unauthorised electronic banking transaction(s) amounting to "
        f"INR {disputed_amount_inr:,.2f} on my account/card ending {last4} via {payment_channel}.",
        "",
        "1. TRANSACTION & REPORTING REFERENCES",
        f"   - Transaction Timestamp (UTC): {txn_dt.isoformat()}",
        f"   - Reporting Timestamp (UTC): {report_dt.isoformat()}",
        f"   - UTR / RRN Reference(s): {utr_str}",
        f"   - NCRP / 1930 Acknowledgement No.: {ncrp_1930_ack or 'Pending / Filed'}",
        f"   - Police FIR / Complaint No.: {fir_number or 'N/A / Pending'}",
        "",
        "2. RBI ZERO-LIABILITY & TIMELINE CLAIM",
        f"   - Circular Reference: {RBI_CIRCULAR_REF}",
        f"   - Assessment: {liability['window_label']}",
        f"   - Note: {liability['note']}",
        "",
        "3. INCIDENT SUMMARY",
        f"   {incident_description or 'Unauthorised debit occurred without my consent. I request immediate lien marking, beneficiary freeze, and provisional shadow reversal within 10 working days.'}",
        "",
        "4. REQUESTED ACTIONS",
        "   (a) Register this dispute immediately and share a written Dispute/Complaint Ticket ID.",
        "   (b) Process chargeback / beneficiary bank recall on the above UTR/RRN(s).",
        "   (c) Provide provisional shadow credit within 10 working days per RBI 2017 directions.",
        "",
        f"Sincerely,\n{clean_name}",
    ]

    ombudsman_lines = [
        f"RBI INTEGRATED OMBUDSMAN (CMS) ESCALATION DRAFT — REF: {packet_id}",
        f"PORTAL: {PORTALS['rbi_cms']}",
        f"BANK / REGULATED ENTITY: {clean_bank}",
        f"COMPLAINANT: {clean_name} | A/C/Card ending {last4}",
        f"DISPUTED AMOUNT: INR {disputed_amount_inr:,.2f} | UTR(s): {utr_str}",
        f"NCRP / 1930 ACK: {ncrp_1930_ack or 'Pending'} | FIR: {fir_number or 'N/A'}",
        "",
        "GROUNDS FOR ESCALATION:",
        f"Despite notifying {clean_bank} under {RBI_CIRCULAR_REF} ({liability['window_label']}), "
        "the dispute remains unresolved / unsatisfactorily rejected beyond the prescribed timeline. "
        "Kindly direct the bank to provide full reversal with applicable interest and written findings.",
    ]

    insurance_lines = [
        f"CYBER INSURANCE CLAIM PACKET COVER — REF: {packet_id}",
        f"INSURER: {cyber_insurance_provider or 'Unspecified Cyber Insurer'}",
        f"POLICY NUMBER: {cyber_insurance_policy_no or 'Add Policy Number'}",
        f"INSURED: {clean_name} | PHONE: {customer_phone or 'N/A'}",
        f"CLAIMED LOSS AMOUNT: INR {disputed_amount_inr:,.2f}",
        f"PAYMENT CHANNEL: {payment_channel} | UTR(s): {utr_str}",
        f"1930 / NCRP ACK: {ncrp_1930_ack or 'Pending'} | POLICE FIR: {fir_number or 'Pending'}",
        "",
        "ENCLOSURES CHECKLIST:",
        *[f"   [ ] {item}" for item in EVIDENCE_CHECKLIST],
    ]

    bank_letter_txt = "\n".join(bank_letter_lines)
    ombudsman_txt = "\n".join(ombudsman_lines)
    insurance_txt = "\n".join(insurance_lines)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Chargeback & Zero-Liability Packet — {escape(packet_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #e0f2fe; color: #075985; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  pre {{ white-space: pre-wrap; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; font-size: 12px; }}
  h2 {{ font-size: 15px; margin-top: 20px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">RBI 2017 ZERO-LIABILITY & CHARGEBACK PACKET</span>
    <h1>Bank Dispute, Ombudsman & Cyber-Insurance Dossier ({escape(packet_id)})</h1>
    <div><strong>Status:</strong> {escape(liability['window_label'])} • <strong>Amount:</strong> INR {disputed_amount_inr:,.2f}</div>
  </div>
  <h2>1. Bank Dispute / Zero-Liability Letter</h2>
  <pre>{escape(bank_letter_txt)}</pre>
  <h2>2. RBI Integrated Ombudsman (CMS) Escalation Draft</h2>
  <pre>{escape(ombudsman_txt)}</pre>
  <h2>3. Cyber Insurance Claim Cover</h2>
  <pre>{escape(insurance_txt)}</pre>
</body>
</html>"""

    return {
        "packet_id": packet_id,
        "generated_at": now_dt.isoformat(),
        "bank_name": clean_bank,
        "disputed_amount_inr": round(max(0.0, float(disputed_amount_inr or 0)), 2),
        "utr_references": utrs,
        "liability_assessment": liability,
        "portals": PORTALS,
        "checklist": EVIDENCE_CHECKLIST,
        "documents": {
            "bank_dispute_letter": bank_letter_txt,
            "rbi_ombudsman_draft": ombudsman_txt,
            "cyber_insurance_packet": insurance_txt,
            "html": html,
        },
    }