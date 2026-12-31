from datetime import datetime, timedelta, timezone
from html import escape
from uuid import uuid4

MANDATORY_REPORTING_WINDOW_HOURS = 6

CERTIN_INCIDENT_TYPES = [
    "Targeted scanning/probing of critical networks/systems",
    "Compromise of critical systems/information",
    "Unauthorised access of IT systems/data",
    "Defacement of website or intrusion into a website",
    "Malicious code attacks (ransomware, trojan, worm, spyware)",
    "Attack on servers/network devices (firewall, router, switch)",
    "Identity theft, spoofing, and phishing attacks",
    "Denial of Service (DoS) / Distributed Denial of Service (DDoS)",
    "Attacks on Cloud / API / IoT / Payment Systems",
    "Data breach / Data leak",
    "Fraudulent financial/UPI/AePS/V-KYC transaction compromise",
    "Attacks on applications (SQLi, XSS, SSRF, RCE)",
]

CERTIN_CONTACT_INFO = {
    "email": "incident@cert-in.org.in",
    "portal": "https://www.cert-in.org.in",
    "helpline": "1800-11-4949",
    "direction_ref": "CERT-In Cyber Security Directions dated 28 April 2022 (Section 70B(6), IT Act 2000)",
}


def _parse_iso_dt(raw_ts: str | None) -> datetime:
    if not (raw_ts or "").strip():
        return datetime.now(timezone.utc)
    cleaned = raw_ts.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _compute_sla_status(detected_dt: datetime, now_dt: datetime) -> dict:
    deadline_dt = detected_dt + timedelta(hours=MANDATORY_REPORTING_WINDOW_HOURS)
    remaining_seconds = int((deadline_dt - now_dt).total_seconds())
    is_overdue = remaining_seconds < 0

    abs_sec = abs(remaining_seconds)
    hours = abs_sec // 3600
    minutes = (abs_sec % 3600) // 60
    seconds = abs_sec % 60

    if is_overdue:
        sla_band = "overdue"
        label = f"OVERDUE by {hours:02d}h {minutes:02d}m {seconds:02d}s"
    elif remaining_seconds <= 3600:
        sla_band = "critical"
        label = f"{hours:02d}h {minutes:02d}m {seconds:02d}s remaining (< 1 hr)"
    elif remaining_seconds <= 7200:
        sla_band = "warning"
        label = f"{hours:02d}h {minutes:02d}m {seconds:02d}s remaining"
    else:
        sla_band = "on_track"
        label = f"{hours:02d}h {minutes:02d}m {seconds:02d}s remaining"

    return {
        "detected_at_utc": detected_dt.isoformat(),
        "deadline_utc": deadline_dt.isoformat(),
        "remaining_seconds": remaining_seconds,
        "is_overdue": is_overdue,
        "sla_band": sla_band,
        "display_label": label,
    }


def _normalize_iocs(raw_iocs: list[str] | str | None) -> list[str]:
    if not raw_iocs:
        return []
    if isinstance(raw_iocs, list):
        return sorted({str(x).strip() for x in raw_iocs if str(x).strip()})
    parts = [p.strip() for p in raw_iocs.replace(",", "\n").splitlines()]
    return sorted({p for p in parts if p})


def draft_certin_report(
    organization_name: str,
    sector: str = "BFSI / Fintech",
    reporter_name: str = "",
    reporter_designation: str = "CISO / Security Lead",
    reporter_email: str = "",
    reporter_phone: str = "",
    detected_at_iso: str = "",
    incident_type: str = "Identity theft, spoofing, and phishing attacks",
    severity: str = "high",
    affected_systems: str = "",
    incident_summary: str = "",
    iocs: list[str] | str | None = None,
    remediation_actions: str = "",
    logs_preserved_180_days: bool = True,
    ntp_synced: bool = True,
    rbi_or_sebi_notified: bool = False,
) -> dict:
    clean_org = (organization_name or "").strip()
    if not clean_org:
        raise ValueError("Organization name is required to generate a CERT-In incident report.")

    now_dt = datetime.now(timezone.utc)
    detected_dt = _parse_iso_dt(detected_at_iso)
    sla = _compute_sla_status(detected_dt, now_dt)
    ioc_list = _normalize_iocs(iocs)

    report_id = f"CERTIN-{now_dt.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    payload = {
        "report_id": report_id,
        "generated_at_utc": now_dt.isoformat(),
        "direction_reference": CERTIN_CONTACT_INFO["direction_ref"],
        "submission_target": {
            "email": CERTIN_CONTACT_INFO["email"],
            "portal": CERTIN_CONTACT_INFO["portal"],
            "helpline": CERTIN_CONTACT_INFO["helpline"],
        },
        "sla": sla,
        "organization": {
            "name": clean_org,
            "sector": (sector or "BFSI / Fintech").strip(),
            "reporter_name": (reporter_name or "Security Duty Officer").strip(),
            "reporter_designation": (reporter_designation or "CISO / Security Lead").strip(),
            "reporter_email": (reporter_email or "security@organization.example").strip(),
            "reporter_phone": (reporter_phone or "Add Official Contact Number").strip(),
        },
        "incident": {
            "type": (incident_type or CERTIN_INCIDENT_TYPES[0]).strip(),
            "severity": (severity or "high").strip().lower(),
            "affected_systems": (affected_systems or "Unspecified production assets").strip(),
            "summary": (incident_summary or "Pending detailed technical summary.").strip(),
            "iocs": ioc_list,
            "remediation_actions": (remediation_actions or "Containment and forensic triage in progress.").strip(),
        },
        "compliance_attestations": {
            "logs_preserved_180_days": bool(logs_preserved_180_days),
            "ntp_synced_nic_npl": bool(ntp_synced),
            "sectoral_regulator_notified": bool(rbi_or_sebi_notified),
        },
    }

    plain_lines = [
        f"CERT-In CYBER INCIDENT REPORT — REF: {report_id}",
        f"AUTHORITY: {CERTIN_CONTACT_INFO['direction_ref']}",
        f"SUBMIT TO: {CERTIN_CONTACT_INFO['email']} | Helpline: {CERTIN_CONTACT_INFO['helpline']}",
        f"6-HOUR SLA STATUS: {sla['display_label']} (Deadline UTC: {sla['deadline_utc']})",
        "",
        "1. REPORTING ENTITY & CONTACT",
        f"   Organization: {payload['organization']['name']} ({payload['organization']['sector']})",
        f"   Contact: {payload['organization']['reporter_name']} — {payload['organization']['reporter_designation']}",
        f"   Email / Phone: {payload['organization']['reporter_email']} | {payload['organization']['reporter_phone']}",
        "",
        "2. INCIDENT CLASSIFICATION & TIMELINE",
        f"   Incident Type: {payload['incident']['type']}",
        f"   Severity: {payload['incident']['severity'].upper()}",
        f"   Detected At (UTC): {sla['detected_at_utc']}",
        f"   Affected Systems / Assets: {payload['incident']['affected_systems']}",
        "",
        "3. INCIDENT SUMMARY",
        f"   {payload['incident']['summary']}",
        "",
        f"4. INDICATORS OF COMPROMISE (IOCs — {len(ioc_list)})",
        *([f"   - {item}" for item in ioc_list] or ["   - None attached yet (append in follow-up update)"]),
        "",
        "5. CONTAINMENT & REMEDIATION ACTIONS",
        f"   {payload['incident']['remediation_actions']}",
        "",
        "6. COMPLIANCE ATTESTATIONS",
        f"   - Rolling 180-Day ICT Logs Preserved: {'YES' if logs_preserved_180_days else 'PENDING'}",
        f"   - System Clocks Synced with NIC / NPL NTP: {'YES' if ntp_synced else 'PENDING'}",
        f"   - Sectoral Regulator (RBI/SEBI/MeitY) Notified: {'YES' if rbi_or_sebi_notified else 'NO / PENDING'}",
    ]

    ioc_rows = "".join(f"<li><code>{escape(item)}</code></li>" for item in ioc_list) or "<li>Pending extraction</li>"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>CERT-In 6-Hour Incident Report — {escape(report_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 3px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 800; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; font-size: 13px; margin-bottom: 14px; }}
  h2 {{ font-size: 15px; margin-top: 18px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; text-transform: uppercase; }}
  code {{ font-family: ui-monospace, monospace; background: #f1f5f9; padding: 1px 4px; border-radius: 3px; }}
  pre {{ white-space: pre-wrap; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; font-size: 12px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">CERT-In 6-HOUR MANDATORY INCIDENT REPORT • {escape(sla['display_label'])}</span>
    <h1>Cyber Security Incident Report ({escape(report_id)})</h1>
    <div style="font-size:12px;color:#475569;">{escape(CERTIN_CONTACT_INFO['direction_ref'])}</div>
  </div>
  <div class="grid">
    <div><strong>Organization:</strong> {escape(payload['organization']['name'])}</div>
    <div><strong>Sector:</strong> {escape(payload['organization']['sector'])}</div>
    <div><strong>Reporter:</strong> {escape(payload['organization']['reporter_name'])} ({escape(payload['organization']['reporter_designation'])})</div>
    <div><strong>Contact:</strong> {escape(payload['organization']['reporter_email'])} | {escape(payload['organization']['reporter_phone'])}</div>
    <div><strong>Incident Type:</strong> {escape(payload['incident']['type'])}</div>
    <div><strong>Severity:</strong> {escape(payload['incident']['severity'].upper())}</div>
    <div><strong>Detected (UTC):</strong> <code>{escape(sla['detected_at_utc'])}</code></div>
    <div><strong>6-Hr Deadline (UTC):</strong> <code>{escape(sla['deadline_utc'])}</code></div>
  </div>
  <h2>Affected Systems & Incident Summary</h2>
  <p><strong>Assets:</strong> {escape(payload['incident']['affected_systems'])}</p>
  <pre>{escape(payload['incident']['summary'])}</pre>
  <h2>Indicators of Compromise (IOCs)</h2>
  <ul>{ioc_rows}</ul>
  <h2>Containment & Remediation</h2>
  <pre>{escape(payload['incident']['remediation_actions'])}</pre>
  <h2>Compliance Attestations</h2>
  <ul>
    <li>Rolling 180-Day ICT Logs Preserved: <strong>{'YES' if logs_preserved_180_days else 'PENDING'}</strong></li>
    <li>NIC / NPL NTP Clock Sync: <strong>{'YES' if ntp_synced else 'PENDING'}</strong></li>
    <li>Sectoral Regulator Notified: <strong>{'YES' if rbi_or_sebi_notified else 'NO / PENDING'}</strong></li>
  </ul>
  <p style="font-size:12px;color:#475569;margin-top:20px;">Submit via email to <strong>{escape(CERTIN_CONTACT_INFO['email'])}</strong> or helpline <strong>{escape(CERTIN_CONTACT_INFO['helpline'])}</strong>.</p>
</body>
</html>"""

    payload["plain_text"] = "\n".join(plain_lines)
    payload["html"] = html
    return payload