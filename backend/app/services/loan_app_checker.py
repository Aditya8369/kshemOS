from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

RBI_COR_PATTERN = re.compile(r"\b[A-Z]\.?-?\d{2}\.\d{5}\b")

VERIFIED_REGULATED_LENDERS = {
    "bajaj finserv": {"legal_name": "Bajaj Finance Limited", "type": "NBFC-ICC", "portal": "https://www.bajajfinserv.in"},
    "bajaj finance": {"legal_name": "Bajaj Finance Limited", "type": "NBFC-ICC", "portal": "https://www.bajajfinserv.in"},
    "kreditbee": {"legal_name": "Krazybee Services Pvt Ltd", "type": "NBFC", "portal": "https://www.kreditbee.in"},
    "navi": {"legal_name": "Navi Finserv Limited", "type": "NBFC", "portal": "https://www.navi.com"},
    "moneytap": {"legal_name": "Tapstart Capital / Partner NBFCs", "type": "LSP", "portal": "https://www.moneytap.com"},
    "cashe": {"legal_name": "Bhanix Finance and Investment Ltd", "type": "NBFC", "portal": "https://www.cashe.co.in"},
    "paytm": {"legal_name": "Paytm Lending (Partner NBFCs)", "type": "LSP", "portal": "https://paytm.com"},
    "tata capital": {"legal_name": "Tata Capital Limited", "type": "NBFC", "portal": "https://www.tatacapital.com"},
    "hdfc": {"legal_name": "HDFC Bank Limited", "type": "Scheduled Commercial Bank", "portal": "https://www.hdfcbank.com"},
    "icici": {"legal_name": "ICICI Bank Limited", "type": "Scheduled Commercial Bank", "portal": "https://www.icicibank.com"},
    "sbi": {"legal_name": "State Bank of India", "type": "Public Sector Bank", "portal": "https://www.sbi.co.in"},
    "axis": {"legal_name": "Axis Bank Limited", "type": "Scheduled Commercial Bank", "portal": "https://www.axisbank.com"},
}

OFFENCE_PROVISION_RULES = [
    {
        "code": "MORPHED_OBSCENE_EXTORTION",
        "severity": "critical",
        "weight": 40,
        "title": "Threat to Share Morphed / Obscene Images",
        "statutes": ["IT Act Sec 66E (Privacy Violation)", "IT Act Sec 67 / 67A (Obscene Material)", "BNS Sec 308 (Extortion)"],
        "keywords": ["morph", "nude", "edit photo", "obscene", "viral photo", "expose photo", "gallery access", "send to contacts"],
    },
    {
        "code": "CONTACT_LIST_SHAMING",
        "severity": "critical",
        "weight": 35,
        "title": "Unauthorized Contact-List Scraping & Public Shaming",
        "statutes": ["IT Act Sec 43A / 66 (Unauthorized Data Access)", "BNS Sec 356 (Defamation)", "RBI Digital Lending Directions (Sep 2022)"],
        "keywords": ["all contacts", "whatsapp group", "call your family", "message your boss", "defame", "shame", "parents number", "contact list"],
    },
    {
        "code": "CRIMINAL_INTIMIDATION_THREAT",
        "severity": "high",
        "weight": 28,
        "title": "Criminal Intimidation & Physical / Legal Threat",
        "statutes": ["BNS Sec 351 (Criminal Intimidation)", "IPC Sec 506 (Legacy Ref)", "RBI Fair Practices Code"],
        "keywords": ["come to your house", "break legs", "kill", "police warrant", "arrest today", "fake fir", "send goons", "destroy your life"],
    },
    {
        "code": "PREDATORY_INTEREST_AND_TENURE",
        "severity": "high",
        "weight": 24,
        "title": "Predatory 7-Day Tenure / Hidden Processing Deduction",
        "statutes": ["RBI Digital Lending Guidelines (Mandatory KFS)", "BNS Sec 318 (Cheating)"],
        "keywords": ["7 day loan", "7-day", "repay in 7 days", "deducted 40%", "processing fee 30%", "late fee 500 per hour", "100% penalty"],
    },
    {
        "code": "COERCIVE_UPI_RECOVERY",
        "severity": "high",
        "weight": 22,
        "title": "Personal UPI / Non-Escrow Repayment Demand",
        "statutes": ["RBI Digital Lending Directions (Direct Bank-to-RE Repayment)"],
        "keywords": ["pay to personal upi", "send screenshot on whatsapp", "paytm personal", "no receipt", "clear immediately or else"],
    },
]


def _render_escalation_html(report: dict) -> str:
    offence_rows = "".join(
        f"<tr>"
        f"<td><strong>{escape(f['title'])}</strong></td>"
        f"<td>{escape(f['severity'].upper())}</td>"
        f"<td>{escape(', '.join(f['statutes']))}</td>"
        f"<td>{escape(', '.join(f['matched_keywords']))}</td>"
        f"</tr>"
        for f in report["offence_findings"]
    ) or "<tr><td colspan='4'>No explicit harassment phrases matched.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>RBI Sachet / 1930 Loan Harassment Escalation Brief — {escape(report['brief_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .tag {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 10px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="head">
    <span class="tag">RBI SACHET / NCRP 1930 ESCALATION BRIEF</span>
    <h1>Illegal Digital Lending & Recovery Harassment Dossier</h1>
    <div><strong>Brief ID:</strong> <code>{escape(report['brief_id'])}</code> • <strong>Compiled (UTC):</strong> <code>{escape(report['compiled_at'])}</code></div>
  </div>
  <div class="grid">
    <div><strong>Claimed App / Lender:</strong> {escape(report['app_or_lender_name'])}</div>
    <div><strong>RBI Registry Status:</strong> <strong>{escape(report['lender_status'].replace('_', ' ').upper())}</strong></div>
    <div><strong>Risk Score:</strong> <strong>{report['risk_score']}/100 ({escape(report['risk_band'].upper())})</strong></div>
    <div><strong>Disputed / Demanded Amount:</strong> INR {report['disputed_amount_inr']:,.2f}</div>
    <div><strong>Harassment Contact / UPI:</strong> <code>{escape(report['recovery_contact'])}</code></div>
    <div><strong>Matched Statutory Clauses:</strong> {len(report['applicable_statutes'])}</div>
  </div>
  <h2>Submitted Evidence Excerpt</h2>
  <p>{escape(report['message_text'])}</p>
  <h2>Mapped IT Act / BNS / RBI Violations</h2>
  <table>
    <thead>
      <tr>
        <th>Violation</th>
        <th>Severity</th>
        <th>Statutory Provisions</th>
        <th>Matched Evidence Terms</th>
      </tr>
    </thead>
    <tbody>{offence_rows}</tbody>
  </table>
  <h2>Filing Channels</h2>
  <ul>
    <li><strong>RBI Sachet Portal:</strong> https://sachet.rbi.org.in (Unlicensed / illegal lending apps)</li>
    <li><strong>National Cyber Crime Portal:</strong> https://cybercrime.gov.in or dial <strong>1930</strong></li>
    <li><strong>RBI CMS (If regulated NBFC):</strong> https://cms.rbi.org.in</li>
  </ul>
</body>
</html>"""


def audit_loan_harassment(
    app_or_lender_name: str,
    message_text: str,
    recovery_contact: str = "",
    claimed_rbi_cor: str = "",
    disputed_amount_inr: float = 0.0,
) -> dict:
    clean_name = (app_or_lender_name or "").strip()
    clean_msg = (message_text or "").strip()
    if not clean_name and not clean_msg:
        raise ValueError("Provide a loan app/lender name or recovery message text to audit.")

    lower_name = clean_name.lower()
    lower_msg = clean_msg.lower()

    matched_lender = None
    for key, meta in VERIFIED_REGULATED_LENDERS.items():
        if key in lower_name:
            matched_lender = meta
            break

    has_valid_cor_format = bool(RBI_COR_PATTERN.match((claimed_rbi_cor or "").strip().upper()))

    risk_score = 0
    if matched_lender:
        lender_status = "known_regulated_pattern"
        lender_note = (
            f"Matches '{matched_lender['legal_name']}' ({matched_lender['type']}). "
            "If abusive messages persist, verify app authenticity and file on RBI CMS."
        )
    elif has_valid_cor_format:
        lender_status = "cor_format_unverified"
        risk_score += 18
        lender_note = (
            "CoR number matches format syntax only. Cross-check against the official RBI NBFC register before paying."
        )
    else:
        lender_status = "unverified_likely_unlicensed"
        risk_score += 28
        lender_note = (
            "Name does not match known RBI-regulated lenders and no valid CoR was supplied. "
            "High probability of an unlicensed/cloned loan app."
        )

    offence_findings = []
    applicable_statutes: set[str] = set()

    for rule in OFFENCE_PROVISION_RULES:
        hits = sorted({kw for kw in rule["keywords"] if kw in lower_msg})
        if hits:
            risk_score += rule["weight"]
            for st in rule["statutes"]:
                applicable_statutes.add(st)
            offence_findings.append(
                {
                    "code": rule["code"],
                    "severity": rule["severity"],
                    "title": rule["title"],
                    "statutes": rule["statutes"],
                    "matched_keywords": hits,
                }
            )

    clamped_score = min(100, risk_score)
    if clamped_score >= 70:
        risk_band = "critical"
        recommendation = (
            "Do NOT pay extortion demands or uninstall the app before saving screenshots, APK info, and UPI IDs. "
            "File immediately on 1930 / cybercrime.gov.in and RBI Sachet."
        )
    elif clamped_score >= 40:
        risk_band = "high"
        recommendation = (
            "Strong indicators of illegal recovery harassment. Revoke app permissions (Contacts, Storage, SMS) "
            "and escalate via RBI Sachet."
        )
    elif clamped_score >= 20:
        risk_band = "medium"
        recommendation = (
            "Verify the lender's NBFC registration and demand a Key Fact Statement (KFS) before making any payment."
        )
    else:
        risk_band = "low"
        recommendation = (
            "No overt criminal harassment cues matched. Keep loan agreements and repayment receipts documented."
        )

    now = datetime.now(timezone.utc)
    brief_id = f"SACHET-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    report = {
        "brief_id": brief_id,
        "compiled_at": now.isoformat(),
        "app_or_lender_name": clean_name or "Unspecified Loan App",
        "lender_status": lender_status,
        "lender_note": lender_note,
        "regulated_match": matched_lender,
        "claimed_rbi_cor": (claimed_rbi_cor or "").strip().upper() or None,
        "recovery_contact": (recovery_contact or "Unknown Caller / WhatsApp").strip(),
        "disputed_amount_inr": round(max(0.0, float(disputed_amount_inr)), 2),
        "message_text": clean_msg,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "recommendation": recommendation,
        "applicable_statutes": sorted(applicable_statutes),
        "offence_findings": offence_findings,
    }

    return {
        "report": report,
        "html": _render_escalation_html(report),
    }