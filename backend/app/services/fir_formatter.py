"""1930 NCRP & Cyber-Cell FIR complaint packet formatter."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

UTR_PATTERN = re.compile(r"^[A-Za-z0-9]{10,22}$")
VPA_PATTERN = re.compile(r"^[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+$")


@dataclass(frozen=True)
class ComplaintInput:
    complainant_name: str
    complainant_phone: str
    incident_category: str
    incident_timestamp: str
    amount_inr: float
    utr_number: str
    suspect_vpa_or_account: str
    suspect_phone: str
    summary: str


def validate_complaint_fields(data: ComplaintInput) -> list[str]:
    """Return a list of validation warnings/errors for NCRP 1930 readiness."""
    issues: list[str] = []
    if not data.complainant_name.strip():
        issues.append("Complainant name is required.")
    if data.amount_inr <= 0:
        issues.append("Disputed amount (INR) must be greater than zero.")
    if data.utr_number and not UTR_PATTERN.match(data.utr_number.strip()):
        issues.append("UTR / Transaction reference should be 10-22 alphanumeric characters.")
    if "@" in data.suspect_vpa_or_account and not VPA_PATTERN.match(
        data.suspect_vpa_or_account.strip()
    ):
        issues.append("Suspect UPI VPA format appears invalid.")
    return issues


def build_ncrp_packet(data: ComplaintInput) -> dict:
    """Build a structured 1930 NCRP & Cyber-Cell FIR complaint packet."""
    validation_issues = validate_complaint_fields(data)
    generated_at = datetime.now(timezone.utc).isoformat()

    narrative = (
        f"To The Officer-in-Charge, Cyber Crime Police Station / 1930 NCRP Nodal Desk.\n\n"
        f"Subject: Urgent Financial Cyber Fraud / {data.incident_category} Complaint\n\n"
        f"I, {data.complainant_name.strip()} (Contact: {data.complainant_phone.strip()}), "
        f"report a cyber fraud incident that occurred around {data.incident_timestamp.strip()}. "
        f"An amount of INR {data.amount_inr:,.2f} was fraudulently transferred "
        f"(UTR/Ref: {data.utr_number.strip() or 'N/A'}) to suspect identifier "
        f"{data.suspect_vpa_or_account.strip() or 'N/A'} "
        f"(Suspect Phone: {data.suspect_phone.strip() or 'N/A'}).\n\n"
        f"Incident Summary:\n{data.summary.strip()}\n\n"
        f"Requesting immediate lien/freeze action on the beneficiary trail under 1930 CFCFRMS."
    )

    return {
        "generated_at": generated_at,
        "ready_for_submission": len(validation_issues) == 0,
        "validation_issues": validation_issues,
        "ncrp_category": data.incident_category,
        "financial_details": {
            "amount_inr": round(data.amount_inr, 2),
            "utr_number": data.utr_number.strip(),
            "suspect_vpa_or_account": data.suspect_vpa_or_account.strip(),
            "suspect_phone": data.suspect_phone.strip(),
        },
        "narrative_text": narrative,
    }
