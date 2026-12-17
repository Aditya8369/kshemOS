from datetime import datetime, timezone
from html import escape
from uuid import uuid4

SLA_THRESHOLDS_MINUTES = {
    "critical": 30,
    "high": 120,
    "medium": 360,
    "low": 1440,
}

REGIONAL_STAFFING_ROSTER = {
    "Pune": {"on_duty_officers": 3, "incoming_officers": 4, "max_cases_per_officer": 2},
    "Mumbai": {"on_duty_officers": 5, "incoming_officers": 6, "max_cases_per_officer": 2},
    "Bengaluru": {"on_duty_officers": 3, "incoming_officers": 4, "max_cases_per_officer": 2},
    "Delhi NCR": {"on_duty_officers": 4, "incoming_officers": 5, "max_cases_per_officer": 2},
    "Hyderabad": {"on_duty_officers": 2, "incoming_officers": 3, "max_cases_per_officer": 2},
    "Jaipur": {"on_duty_officers": 1, "incoming_officers": 2, "max_cases_per_officer": 2},
}

_OPEN_SHIFT_INCIDENTS = [
    {
        "incident_id": "INC-4082",
        "title": "CBI Digital Arrest Coercion — RTGS Hold",
        "region": "Pune",
        "severity": "critical",
        "typology": "digital_arrest",
        "age_minutes": 26,
        "acknowledged": False,
        "assigned_officer": "Unassigned",
        "disputed_inr": 245000.0,
        "next_action": "Dispatch ICICI lien notice FRZ-20261204-A19C02 and confirm 1930 ticket.",
    },
    {
        "incident_id": "INC-4085",
        "title": "Fake Customs Parcel Seizure — Multi-Hop Mule",
        "region": "Pune",
        "severity": "critical",
        "typology": "customs_parcel",
        "age_minutes": 34,
        "acknowledged": False,
        "assigned_officer": "PI S. Deshmukh",
        "disputed_inr": 410000.0,
        "next_action": "Escalate SLA breach to Nodal Desk; freeze Layer-2 HDFC beneficiary.",
    },
    {
        "incident_id": "INC-4087",
        "title": "AnyDesk KYC Screen-Share Takeover",
        "region": "Pune",
        "severity": "high",
        "typology": "kyc_sim_block",
        "age_minutes": 95,
        "acknowledged": True,
        "assigned_officer": "PSI R. Kulkarni",
        "disputed_inr": 118000.0,
        "next_action": "Obtain bank debit trail and block beneficiary VPA.",
    },
    {
        "incident_id": "INC-4090",
        "title": "Supreme Court Escrow Extortion Call",
        "region": "Mumbai",
        "severity": "critical",
        "typology": "digital_arrest",
        "age_minutes": 19,
        "acknowledged": True,
        "assigned_officer": "PI A. Nair",
        "disputed_inr": 520000.0,
        "next_action": "Verify Axis Bank shadow lien acknowledgement.",
    },
    {
        "incident_id": "INC-4091",
        "title": "UPI Collect Refund PIN Lure",
        "region": "Jaipur",
        "severity": "critical",
        "typology": "upi_collect_lure",
        "age_minutes": 28,
        "acknowledged": False,
        "assigned_officer": "Unassigned",
        "disputed_inr": 62000.0,
        "next_action": "Immediate first-hour 1930 hold on Paytm Payments Bank destination.",
    },
    {
        "incident_id": "INC-4093",
        "title": "Fake RTO Challan APK Sideload",
        "region": "Jaipur",
        "severity": "high",
        "typology": "kyc_sim_block",
        "age_minutes": 112,
        "acknowledged": False,
        "assigned_officer": "ASI M. Rathore",
        "disputed_inr": 48000.0,
        "next_action": "Submit malicious APK URL to I4C/Chakshu and trace UPI outflow.",
    },
    {
        "incident_id": "INC-4094",
        "title": "Part-Time Telegram Task Investment Ring",
        "region": "Bengaluru",
        "severity": "high",
        "typology": "investment_task",
        "age_minutes": 82,
        "acknowledged": True,
        "assigned_officer": "PI K. Rao",
        "disputed_inr": 340000.0,
        "next_action": "Correlate beneficiary IFSCs with RING-ALPHA-01 mule graph.",
    },
    {
        "incident_id": "INC-4096",
        "title": "TRAI SIM Disconnection IVR Spoof",
        "region": "Delhi NCR",
        "severity": "medium",
        "typology": "kyc_sim_block",
        "age_minutes": 140,
        "acknowledged": True,
        "assigned_officer": "SI V. Sharma",
        "disputed_inr": 88000.0,
        "next_action": "Log DLT header spoof report and send citizen advisory.",
    },
    {
        "incident_id": "INC-4098",
        "title": "FedEx Taiwan Parcel Impersonation",
        "region": "Hyderabad",
        "severity": "high",
        "typology": "customs_parcel",
        "age_minutes": 128,
        "acknowledged": False,
        "assigned_officer": "Unassigned",
        "disputed_inr": 205000.0,
        "next_action": "Assign incoming duty officer and issue bank freeze notice.",
    },
]


def acknowledge_incident_escalation(incident_id: str, officer_name: str) -> dict:
    clean_id = (incident_id or "").strip().upper()
    clean_officer = (officer_name or "Duty Officer").strip()
    for item in _OPEN_SHIFT_INCIDENTS:
        if item["incident_id"] == clean_id:
            item["acknowledged"] = True
            if item["assigned_officer"] == "Unassigned":
                item["assigned_officer"] = clean_officer
            return dict(item)
    raise ValueError(f"Incident '{clean_id}' not found in active shift queue.")


def _evaluate_incident_sla(inc: dict) -> dict:
    sev = (inc.get("severity") or "medium").strip().lower()
    target_min = SLA_THRESHOLDS_MINUTES.get(sev, 360)
    age_min = int(inc.get("age_minutes", 0))
    remaining_min = target_min - age_min

    if remaining_min < 0:
        sla_status = "breached"
    elif remaining_min <= max(10, int(target_min * 0.25)):
        sla_status = "imminent_breach"
    else:
        sla_status = "within_sla"

    return {
        **inc,
        "severity": sev,
        "sla_target_minutes": target_min,
        "sla_remaining_minutes": remaining_min,
        "sla_status": sla_status,
    }


def _render_handover_html(digest: dict) -> str:
    inc_rows = "".join(
        f"<tr>"
        f"<td><code>{escape(i['incident_id'])}</code></td>"
        f"<td><strong>{escape(i['severity'].upper())}</strong></td>"
        f"<td>{escape(i['region'])}</td>"
        f"<td>{escape(i['title'])}<br/><small>Next: {escape(i['next_action'])}</small></td>"
        f"<td>{i['age_minutes']}m / {i['sla_target_minutes']}m ({escape(i['sla_status'].replace('_', ' ').upper())})</td>"
        f"<td>{'YES' if i['acknowledged'] else '<strong>NO (UNACK)</strong>'}</td>"
        f"<td>{escape(i['assigned_officer'])}</td>"
        f"<td>INR {i['disputed_inr']:,.2f}</td>"
        f"</tr>"
        for i in digest["prioritized_incidents"]
    )

    staff_rows = "".join(
        f"<tr>"
        f"<td>{escape(s['region'])}</td>"
        f"<td>{s['open_incidents']} ({s['critical_incidents']} critical)</td>"
        f"<td>{s['on_duty_officers']} → {s['incoming_officers']}</td>"
        f"<td>{s['cases_per_officer']}</td>"
        f"<td><strong>{escape(s['staffing_status'].upper())}</strong></td>"
        f"<td>{escape(s['recommendation'])}</td>"
        f"</tr>"
        for s in digest["regional_staffing"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Shift Handover Briefing — {escape(digest['digest_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 1020px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px 18px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 20px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 22px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">CYBER CELL COMMAND CENTER • SHIFT TRANSITION BRIEF</span>
    <h1>Officer Shift Handover & SLA Breach Digest</h1>
    <div><strong>Digest ID:</strong> <code>{escape(digest['digest_id'])}</code> • <strong>Shift Window:</strong> {escape(digest['shift_label'])} • <strong>Generated (UTC):</strong> <code>{escape(digest['generated_at'])}</code></div>
  </div>

  <div class="grid">
    <div><strong>Outgoing Lead:</strong> {escape(digest['outgoing_officer'])}</div>
    <div><strong>Incoming Lead:</strong> {escape(digest['incoming_officer'])}</div>
    <div><strong>Open Incidents:</strong> {digest['summary']['total_open_incidents']}</div>
    <div><strong>SLA Breached / Imminent:</strong> {digest['summary']['sla_breached_count']} breached, {digest['summary']['sla_imminent_count']} imminent</div>
    <div><strong>Unacknowledged Escalations:</strong> {digest['summary']['unacknowledged_count']}</div>
    <div><strong>Total Active Disputed Loss:</strong> INR {digest['summary']['total_disputed_inr']:,.2f}</div>
  </div>

  <h2>1. Regional Staffing & Caseload Gaps</h2>
  <table>
    <thead>
      <tr>
        <th>Region</th>
        <th>Open Load</th>
        <th>Officers (Out → In)</th>
        <th>Cases / Officer</th>
        <th>Status</th>
        <th>Action</th>
      </tr>
    </thead>
    <tbody>{staff_rows}</tbody>
  </table>

  <h2>2. Prioritized Open Incidents & SLA Queue</h2>
  <table>
    <thead>
      <tr>
        <th>ID</th>
        <th>Severity</th>
        <th>Region</th>
        <th>Incident & Immediate Next Step</th>
        <th>SLA Age / Target</th>
        <th>Ack</th>
        <th>Assignee</th>
        <th>Disputed</th>
      </tr>
    </thead>
    <tbody>{inc_rows}</tbody>
  </table>
</body>
</html>"""


def compile_shift_handover_digest(
    shift_label: str = "Evening -> Night Watch (20:00 IST)",
    outgoing_officer: str = "PI S. Deshmukh",
    incoming_officer: str = "PI R. Gokhale",
    incidents_override: list[dict] | None = None,
) -> dict:
    source_incidents = (
        incidents_override if incidents_override is not None else _OPEN_SHIFT_INCIDENTS
    )
    evaluated = [_evaluate_incident_sla(item) for item in source_incidents]

    status_rank = {"breached": 0, "imminent_breach": 1, "within_sla": 2}
    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}

    evaluated.sort(
        key=lambda x: (
            status_rank.get(x["sla_status"], 3),
            0 if not x["acknowledged"] else 1,
            sev_rank.get(x["severity"], 4),
            x["sla_remaining_minutes"],
        )
    )

    unacknowledged = [i for i in evaluated if not i["acknowledged"]]
    breached = [i for i in evaluated if i["sla_status"] == "breached"]
    imminent = [i for i in evaluated if i["sla_status"] == "imminent_breach"]

    by_severity = {
        sev: sum(1 for i in evaluated if i["severity"] == sev)
        for sev in ("critical", "high", "medium", "low")
    }

    regional_staffing = []
    for region, roster in REGIONAL_STAFFING_ROSTER.items():
        reg_cases = [i for i in evaluated if i["region"] == region]
        crit_count = sum(1 for i in reg_cases if i["severity"] == "critical")
        on_duty = max(1, int(roster["on_duty_officers"]))
        incoming = max(1, int(roster["incoming_officers"]))
        max_cap = int(roster["max_cases_per_officer"])
        load_ratio = round(len(reg_cases) / on_duty, 2)
        needed_officers = max(
            0, (len(reg_cases) + max_cap - 1) // max_cap - incoming
        )

        if needed_officers > 0 or load_ratio > max_cap:
            status = "understaffed_gap"
            rec = f"Reassign +{max(1, needed_officers)} desk officer(s) to {region} for incoming shift."
        elif load_ratio >= max_cap * 0.8:
            status = "high_utilization"
            rec = f"Maintain full {incoming}-officer roster in {region}; monitor critical queue."
        else:
            status = "balanced"
            rec = f"Coverage adequate ({incoming} incoming officers)."

        regional_staffing.append(
            {
                "region": region,
                "open_incidents": len(reg_cases),
                "critical_incidents": crit_count,
                "on_duty_officers": on_duty,
                "incoming_officers": incoming,
                "cases_per_officer": load_ratio,
                "officer_deficit": needed_officers,
                "staffing_status": status,
                "recommendation": rec,
            }
        )

    regional_staffing.sort(
        key=lambda r: (
            0 if r["staffing_status"] == "understaffed_gap" else 1,
            -r["cases_per_officer"],
        )
    )

    now = datetime.now(timezone.utc)
    digest_id = f"SHF-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    total_disputed = round(sum(float(i["disputed_inr"]) for i in evaluated), 2)

    digest = {
        "digest_id": digest_id,
        "generated_at": now.isoformat(),
        "shift_label": (shift_label or "Shift Transition").strip(),
        "outgoing_officer": (outgoing_officer or "Outgoing Duty Lead").strip(),
        "incoming_officer": (incoming_officer or "Incoming Duty Lead").strip(),
        "summary": {
            "total_open_incidents": len(evaluated),
            "by_severity": by_severity,
            "sla_breached_count": len(breached),
            "sla_imminent_count": len(imminent),
            "unacknowledged_count": len(unacknowledged),
            "staffing_gap_regions": sum(
                1
                for r in regional_staffing
                if r["staffing_status"] == "understaffed_gap"
            ),
            "total_disputed_inr": total_disputed,
        },
        "unacknowledged_escalations": unacknowledged,
        "regional_staffing": regional_staffing,
        "prioritized_incidents": evaluated,
    }

    return {
        "digest": digest,
        "html": _render_handover_html(digest),
    }