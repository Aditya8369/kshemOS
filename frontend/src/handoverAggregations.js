export const SLA_THRESHOLDS_MINUTES = {
    critical: 30,
    high: 120,
    medium: 360,
    low: 1440,
};

export const REGIONAL_STAFFING_ROSTER = {
    Pune: { on_duty_officers: 3, incoming_officers: 4, max_cases_per_officer: 2 },
    Mumbai: { on_duty_officers: 5, incoming_officers: 6, max_cases_per_officer: 2 },
    Bengaluru: { on_duty_officers: 3, incoming_officers: 4, max_cases_per_officer: 2 },
    "Delhi NCR": { on_duty_officers: 4, incoming_officers: 5, max_cases_per_officer: 2 },
    Hyderabad: { on_duty_officers: 2, incoming_officers: 3, max_cases_per_officer: 2 },
    Jaipur: { on_duty_officers: 1, incoming_officers: 2, max_cases_per_officer: 2 },
};

export const INITIAL_SHIFT_INCIDENTS = [
    {
        incident_id: "INC-4082",
        title: "CBI Digital Arrest Coercion — RTGS Hold",
        region: "Pune",
        severity: "critical",
        typology: "digital_arrest",
        age_minutes: 26,
        acknowledged: false,
        assigned_officer: "Unassigned",
        disputed_inr: 245000,
        next_action:
            "Dispatch ICICI lien notice FRZ-20261204-A19C02 and confirm 1930 ticket.",
    },
    {
        incident_id: "INC-4085",
        title: "Fake Customs Parcel Seizure — Multi-Hop Mule",
        region: "Pune",
        severity: "critical",
        typology: "customs_parcel",
        age_minutes: 34,
        acknowledged: false,
        assigned_officer: "PI S. Deshmukh",
        disputed_inr: 410000,
        next_action:
            "Escalate SLA breach to Nodal Desk; freeze Layer-2 HDFC beneficiary.",
    },
    {
        incident_id: "INC-4087",
        title: "AnyDesk KYC Screen-Share Takeover",
        region: "Pune",
        severity: "high",
        typology: "kyc_sim_block",
        age_minutes: 95,
        acknowledged: true,
        assigned_officer: "PSI R. Kulkarni",
        disputed_inr: 118000,
        next_action: "Obtain bank debit trail and block beneficiary VPA.",
    },
    {
        incident_id: "INC-4090",
        title: "Supreme Court Escrow Extortion Call",
        region: "Mumbai",
        severity: "critical",
        typology: "digital_arrest",
        age_minutes: 19,
        acknowledged: true,
        assigned_officer: "PI A. Nair",
        disputed_inr: 520000,
        next_action: "Verify Axis Bank shadow lien acknowledgement.",
    },
    {
        incident_id: "INC-4091",
        title: "UPI Collect Refund PIN Lure",
        region: "Jaipur",
        severity: "critical",
        typology: "upi_collect_lure",
        age_minutes: 28,
        acknowledged: false,
        assigned_officer: "Unassigned",
        disputed_inr: 62000,
        next_action:
            "Immediate first-hour 1930 hold on Paytm Payments Bank destination.",
    },
    {
        incident_id: "INC-4093",
        title: "Fake RTO Challan APK Sideload",
        region: "Jaipur",
        severity: "high",
        typology: "kyc_sim_block",
        age_minutes: 112,
        acknowledged: false,
        assigned_officer: "ASI M. Rathore",
        disputed_inr: 48000,
        next_action: "Submit malicious APK URL to I4C/Chakshu and trace UPI outflow.",
    },
    {
        incident_id: "INC-4094",
        title: "Part-Time Telegram Task Investment Ring",
        region: "Bengaluru",
        severity: "high",
        typology: "investment_task",
        age_minutes: 82,
        acknowledged: true,
        assigned_officer: "PI K. Rao",
        disputed_inr: 340000,
        next_action:
            "Correlate beneficiary IFSCs with RING-ALPHA-01 mule graph.",
    },
    {
        incident_id: "INC-4096",
        title: "TRAI SIM Disconnection IVR Spoof",
        region: "Delhi NCR",
        severity: "medium",
        typology: "kyc_sim_block",
        age_minutes: 140,
        acknowledged: true,
        assigned_officer: "SI V. Sharma",
        disputed_inr: 88000,
        next_action: "Log DLT header spoof report and send citizen advisory.",
    },
    {
        incident_id: "INC-4098",
        title: "FedEx Taiwan Parcel Impersonation",
        region: "Hyderabad",
        severity: "high",
        typology: "customs_parcel",
        age_minutes: 128,
        acknowledged: false,
        assigned_officer: "Unassigned",
        disputed_inr: 205000,
        next_action: "Assign incoming duty officer and issue bank freeze notice.",
    },
];

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function evaluateIncidentSla(inc) {
    const sev = String(inc.severity || "medium").toLowerCase();
    const targetMin = SLA_THRESHOLDS_MINUTES[sev] || 360;
    const ageMin = Number(inc.age_minutes || 0);
    const remainingMin = targetMin - ageMin;

    let slaStatus = "within_sla";
    if (remainingMin < 0) {
        slaStatus = "breached";
    } else if (remainingMin <= Math.max(10, Math.floor(targetMin * 0.25))) {
        slaStatus = "imminent_breach";
    }

    return {
        ...inc,
        severity: sev,
        sla_target_minutes: targetMin,
        sla_remaining_minutes: remainingMin,
        sla_status: slaStatus,
    };
}

export function renderHandoverHtml(digest) {
    const incRows = digest.prioritized_incidents
        .map(
            (i) =>
                `<tr>` +
                `<td><code>${escapeHtml(i.incident_id)}</code></td>` +
                `<td><strong>${escapeHtml(i.severity.toUpperCase())}</strong></td>` +
                `<td>${escapeHtml(i.region)}</td>` +
                `<td>${escapeHtml(i.title)}<br/><small>Next: ${escapeHtml(
                    i.next_action
                )}</small></td>` +
                `<td>${i.age_minutes}m / ${i.sla_target_minutes}m (${escapeHtml(
                    i.sla_status.replace(/_/g, " ").toUpperCase()
                )})</td>` +
                `<td>${i.acknowledged ? "YES" : "<strong>NO (UNACK)</strong>"}</td>` +
                `<td>${escapeHtml(i.assigned_officer)}</td>` +
                `<td>INR ${Number(i.disputed_inr).toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                })}</td>` +
                `</tr>`
        )
        .join("");

    const staffRows = digest.regional_staffing
        .map(
            (s) =>
                `<tr>` +
                `<td>${escapeHtml(s.region)}</td>` +
                `<td>${s.open_incidents} (${s.critical_incidents} critical)</td>` +
                `<td>${s.on_duty_officers} → ${s.incoming_officers}</td>` +
                `<td>${s.cases_per_officer}</td>` +
                `<td><strong>${escapeHtml(
                    s.staffing_status.toUpperCase()
                )}</strong></td>` +
                `<td>${escapeHtml(s.recommendation)}</td>` +
                `</tr>`
        )
        .join("");

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Shift Handover Briefing — ${escapeHtml(digest.digest_id)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 1020px; margin: 28px auto; padding: 24px; line-height: 1.45; }
  .head { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .badge { display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px 18px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 20px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 22px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
  code { font-family: ui-monospace, SFMono-Regular, monospace; }
</style>
</head>
<body>
  <div class="head">
    <span class="badge">CYBER CELL COMMAND CENTER • SHIFT TRANSITION BRIEF</span>
    <h1>Officer Shift Handover & SLA Breach Digest</h1>
    <div><strong>Digest ID:</strong> <code>${escapeHtml(
        digest.digest_id
    )}</code> • <strong>Shift Window:</strong> ${escapeHtml(
        digest.shift_label
    )} • <strong>Generated (UTC):</strong> <code>${escapeHtml(
        digest.generated_at
    )}</code></div>
  </div>
  <div class="grid">
    <div><strong>Outgoing Lead:</strong> ${escapeHtml(
        digest.outgoing_officer
    )}</div>
    <div><strong>Incoming Lead:</strong> ${escapeHtml(
        digest.incoming_officer
    )}</div>
    <div><strong>Open Incidents:</strong> ${digest.summary.total_open_incidents
        }</div>
    <div><strong>SLA Breached / Imminent:</strong> ${digest.summary.sla_breached_count
        } breached, ${digest.summary.sla_imminent_count} imminent</div>
    <div><strong>Unacknowledged Escalations:</strong> ${digest.summary.unacknowledged_count
        }</div>
    <div><strong>Total Active Disputed Loss:</strong> INR ${Number(
            digest.summary.total_disputed_inr
        ).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</div>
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
    <tbody>${staffRows}</tbody>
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
    <tbody>${incRows}</tbody>
  </table>
</body>
</html>`;
}

export function compileShiftHandoverLocally({
    incidents = INITIAL_SHIFT_INCIDENTS,
    shiftLabel = "Evening -> Night Watch (20:00 IST)",
    outgoingOfficer = "PI S. Deshmukh",
    incomingOfficer = "PI R. Gokhale",
} = {}) {
    const evaluated = incidents.map(evaluateIncidentSla);

    const statusRank = { breached: 0, imminent_breach: 1, within_sla: 2 };
    const sevRank = { critical: 0, high: 1, medium: 2, low: 3 };

    evaluated.sort((a, b) => {
        const sDiff =
            (statusRank[a.sla_status] ?? 3) - (statusRank[b.sla_status] ?? 3);
        if (sDiff !== 0) return sDiff;
        const ackDiff = (a.acknowledged ? 1 : 0) - (b.acknowledged ? 1 : 0);
        if (ackDiff !== 0) return ackDiff;
        const sevDiff = (sevRank[a.severity] ?? 4) - (sevRank[b.severity] ?? 4);
        if (sevDiff !== 0) return sevDiff;
        return a.sla_remaining_minutes - b.sla_remaining_minutes;
    });

    const unacknowledged = evaluated.filter((i) => !i.acknowledged);
    const breached = evaluated.filter((i) => i.sla_status === "breached");
    const imminent = evaluated.filter((i) => i.sla_status === "imminent_breach");

    const bySeverity = {
        critical: evaluated.filter((i) => i.severity === "critical").length,
        high: evaluated.filter((i) => i.severity === "high").length,
        medium: evaluated.filter((i) => i.severity === "medium").length,
        low: evaluated.filter((i) => i.severity === "low").length,
    };

    const regionalStaffing = Object.entries(REGIONAL_STAFFING_ROSTER).map(
        ([region, roster]) => {
            const regCases = evaluated.filter((i) => i.region === region);
            const critCount = regCases.filter(
                (i) => i.severity === "critical"
            ).length;
            const onDuty = Math.max(1, roster.on_duty_officers);
            const incoming = Math.max(1, roster.incoming_officers);
            const maxCap = roster.max_cases_per_officer;
            const loadRatio = Number((regCases.length / onDuty).toFixed(2));
            const neededOfficers = Math.max(
                0,
                Math.ceil(regCases.length / maxCap) - incoming
            );

            let staffingStatus = "balanced";
            let recommendation = `Coverage adequate (${incoming} incoming officers).`;

            if (neededOfficers > 0 || loadRatio > maxCap) {
                staffingStatus = "understaffed_gap";
                recommendation = `Reassign +${Math.max(
                    1,
                    neededOfficers
                )} desk officer(s) to ${region} for incoming shift.`;
            } else if (loadRatio >= maxCap * 0.8) {
                staffingStatus = "high_utilization";
                recommendation = `Maintain full ${incoming}-officer roster in ${region}; monitor critical queue.`;
            }

            return {
                region,
                open_incidents: regCases.length,
                critical_incidents: critCount,
                on_duty_officers: onDuty,
                incoming_officers: incoming,
                cases_per_officer: loadRatio,
                officer_deficit: neededOfficers,
                staffing_status: staffingStatus,
                recommendation,
            };
        }
    );

    regionalStaffing.sort((a, b) => {
        const gapDiff =
            (a.staffing_status === "understaffed_gap" ? 0 : 1) -
            (b.staffing_status === "understaffed_gap" ? 0 : 1);
        if (gapDiff !== 0) return gapDiff;
        return b.cases_per_officer - a.cases_per_officer;
    });

    const now = new Date();
    const dateStamp = now.toISOString().slice(0, 10).replace(/-/g, "");
    const digestId = `SHF-${dateStamp}-${Math.random()
        .toString(16)
        .slice(2, 8)
        .toUpperCase()}`;

    const digest = {
        digest_id: digestId,
        generated_at: now.toISOString(),
        shift_label: String(shiftLabel || "Shift Transition").trim(),
        outgoing_officer: String(outgoingOfficer || "Outgoing Duty Lead").trim(),
        incoming_officer: String(incomingOfficer || "Incoming Duty Lead").trim(),
        summary: {
            total_open_incidents: evaluated.length,
            by_severity: bySeverity,
            sla_breached_count: breached.length,
            sla_imminent_count: imminent.length,
            unacknowledged_count: unacknowledged.length,
            staffing_gap_regions: regionalStaffing.filter(
                (r) => r.staffing_status === "understaffed_gap"
            ).length,
            total_disputed_inr: evaluated.reduce(
                (sum, i) => sum + Number(i.disputed_inr || 0),
                0
            ),
        },
        unacknowledged_escalations: unacknowledged,
        regional_staffing: regionalStaffing,
        prioritized_incidents: evaluated,
    };

    return {
        digest,
        html: renderHandoverHtml(digest),
    };
}