import { useEffect, useState } from "react";
import { getOfficerAuthHeaders } from "../api";
import {
    INITIAL_SHIFT_INCIDENTS,
    compileShiftHandoverLocally,
} from "../handoverAggregations";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function downloadSheet(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
}

export default function ShiftHandoverBoard() {
    const [shiftLabel, setShiftLabel] = useState(
        "Evening -> Night Watch (20:00 IST)"
    );
    const [outgoingOfficer, setOutgoingOfficer] = useState("PI S. Deshmukh");
    const [incomingOfficer, setIncomingOfficer] = useState("PI R. Gokhale");
    const [localIncidents, setLocalIncidents] = useState(INITIAL_SHIFT_INCIDENTS);
    const [engineMode, setEngineMode] = useState("local");
    const [aiBrief, setAiBrief] = useState(null);
    const [briefLoading, setBriefLoading] = useState(false);
    const [copiedBrief, setCopiedBrief] = useState(false);

    async function handleAutoGenerateBrief() {
        setBriefLoading(true);
        if (API_BASE) {
            try {
                const res = await fetch(
                    `${API_BASE}/api/officer/shift-handover/brief?shift_window=${encodeURIComponent(shiftLabel)}`
                );
                if (res.ok) {
                    setAiBrief(await res.json());
                    setBriefLoading(false);
                    return;
                }
            } catch {
                // Offline fallback
            }
        }
        const md = `# OFFICER SHIFT HANDOVER BRIEF\n- **Shift Window:** \`${shiftLabel}\`\n- **Outgoing:** ${outgoingOfficer}\n- **Incoming:** ${incomingOfficer}\n- **Open Incidents:** ${localIncidents.length}\n`;
        setAiBrief({
            shift_window: shiftLabel,
            counts: { open_incidents: localIncidents.length, pending_outbox_jobs: 2, overdue_takedowns: 1 },
            brief_markdown: md,
        });
        setBriefLoading(false);
    }
    const [bundle, setBundle] = useState(() =>
        compileShiftHandoverLocally({
            incidents: INITIAL_SHIFT_INCIDENTS,
            shiftLabel: "Evening -> Night Watch (20:00 IST)",
            outgoingOfficer: "PI S. Deshmukh",
            incomingOfficer: "PI R. Gokhale",
        })
    );

    useEffect(() => {
        let active = true;
        async function loadBriefing() {
            if (API_BASE) {
                try {
                    const res = await fetch(`${API_BASE}/api/handover/briefing`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json", ...getOfficerAuthHeaders() },
                        body: JSON.stringify({
                            shift_label: shiftLabel,
                            outgoing_officer: outgoingOfficer,
                            incoming_officer: incomingOfficer,
                        }),
                    });
                    if (res.ok) {
                        const payload = await res.json();
                        if (!active) return;
                        setBundle(payload);
                        setEngineMode("backend");
                        return;
                    }
                } catch {
                    // Fall back to local handover aggregator
                }
            }
            if (!active) return;
            setBundle(
                compileShiftHandoverLocally({
                    incidents: localIncidents,
                    shiftLabel,
                    outgoingOfficer,
                    incomingOfficer,
                })
            );
            setEngineMode("local");
        }
        loadBriefing();
        return () => {
            active = false;
        };
    }, [shiftLabel, outgoingOfficer, incomingOfficer, localIncidents]);

    async function handleAcknowledge(incidentId) {
        if (API_BASE && engineMode === "backend") {
            try {
                const res = await fetch(
                    `${API_BASE}/api/handover/incidents/${encodeURIComponent(
                        incidentId
                    )}/acknowledge`,
                    {
                        method: "POST",
                        headers: { "Content-Type": "application/json", ...getOfficerAuthHeaders() },
                        body: JSON.stringify({ officer_name: incomingOfficer }),
                    }
                );
                if (res.ok) {
                    const refreshed = await fetch(`${API_BASE}/api/handover/briefing`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json", ...getOfficerAuthHeaders() },
                        body: JSON.stringify({
                            shift_label: shiftLabel,
                            outgoing_officer: outgoingOfficer,
                            incoming_officer: incomingOfficer,
                        }),
                    });
                    if (refreshed.ok) {
                        setBundle(await refreshed.json());
                        return;
                    }
                }
            } catch {
                // Fall back to local state acknowledgement
            }
        }

        setLocalIncidents((prev) =>
            prev.map((item) =>
                item.incident_id === incidentId
                    ? {
                        ...item,
                        acknowledged: true,
                        assigned_officer:
                            item.assigned_officer === "Unassigned"
                                ? incomingOfficer
                                : item.assigned_officer,
                    }
                    : item
            )
        );
    }

    const { digest } = bundle;
    const { summary } = digest;

    return (
        <section className="mx-auto max-w-6xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Command Center Continuity • SLA Governance
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Officer Shift Handover & SLA Breach Digest Board
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Track breached or imminent SLAs (30m critical, 2h high), acknowledge escalated cases, resolve regional staffing deficits, and export the shift briefing sheet.
                    </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                        Feed: {engineMode === "backend" ? "FastAPI Live" : "Local Roster"}
                    </span>
                    <button
                        type="button"
                        onClick={() =>
                            downloadSheet(
                                JSON.stringify(digest, null, 2),
                                `${digest.digest_id}.json`,
                                "application/json"
                            )
                        }
                        className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                    >
                        Export JSON
                    </button>
                    <button
                        type="button"
                        onClick={() =>
                            downloadSheet(
                                bundle.html,
                                `${digest.digest_id}.html`,
                                "text/html"
                            )
                        }
                        className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                    >
                        Export Briefing Sheet (HTML)
                    </button>
                </div>
            </div>

            <div className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Shift Transition Window
                    </label>
                    <input
                        type="text"
                        value={shiftLabel}
                        onChange={(e) => setShiftLabel(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    />
                </div>
                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Outgoing Duty Lead
                    </label>
                    <input
                        type="text"
                        value={outgoingOfficer}
                        onChange={(e) => setOutgoingOfficer(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    />
                </div>
                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Incoming Duty Lead
                    </label>
                    <input
                        type="text"
                        value={incomingOfficer}
                        onChange={(e) => setIncomingOfficer(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    />
                </div>
            </div>

            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        SLA Breached / Imminent
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-red-400">
                        {summary.sla_breached_count} / {summary.sla_imminent_count}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Unacknowledged Escalations
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-amber-300">
                        {summary.unacknowledged_count}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Understaffed Regions
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-cyan-300">
                        {summary.staffing_gap_regions}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Active Disputed Volume
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-white">
                        ₹{(summary.total_disputed_inr / 100000).toFixed(2)}L
                    </div>
                </div>
            </div>

            <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                    Regional Staffing & Caseload Density
                </h3>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {digest.regional_staffing.map((reg) => {
                        const isGap = reg.staffing_status === "understaffed_gap";
                        return (
                            <div
                                key={reg.region}
                                className={`rounded-xl border p-3.5 text-xs ${isGap
                                        ? "border-red-500/50 bg-red-950/20"
                                        : "border-slate-800 bg-slate-950/80"
                                    }`}
                            >
                                <div className="flex items-center justify-between">
                                    <span className="text-sm font-bold text-white">
                                        {reg.region}
                                    </span>
                                    <span
                                        className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${isGap
                                                ? "bg-red-500/20 text-red-300"
                                                : "bg-emerald-500/15 text-emerald-300"
                                            }`}
                                    >
                                        {reg.cases_per_officer} cases/officer
                                    </span>
                                </div>
                                <div className="mt-1 text-slate-400">
                                    Open: {reg.open_incidents} ({reg.critical_incidents} critical) •
                                    Roster: {reg.on_duty_officers} → {reg.incoming_officers}
                                </div>
                                <p className="mt-1.5 text-slate-200">{reg.recommendation}</p>
                            </div>
                        );
                    })}
                </div>
            </div>

            <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                    Prioritized Shift Handover Queue ({digest.prioritized_incidents.length})
                </h3>
                <div className="space-y-2.5">
                    {digest.prioritized_incidents.map((inc) => {
                        const isBreached = inc.sla_status === "breached";
                        const isImminent = inc.sla_status === "imminent_breach";

                        return (
                            <div
                                key={inc.incident_id}
                                className={`flex flex-wrap items-center justify-between gap-4 rounded-xl border p-4 text-xs ${isBreached
                                        ? "border-red-500/50 bg-red-950/20"
                                        : isImminent
                                            ? "border-amber-500/40 bg-amber-950/15"
                                            : "border-slate-800 bg-slate-950/80"
                                    }`}
                            >
                                <div className="space-y-1">
                                    <div className="flex flex-wrap items-center gap-2">
                                        <span className="font-mono font-bold text-cyan-300">
                                            {inc.incident_id}
                                        </span>
                                        <span className="font-bold text-white">{inc.title}</span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {inc.region} • {inc.severity}
                                        </span>
                                        <span
                                            className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${isBreached
                                                    ? "bg-red-500/20 text-red-300"
                                                    : isImminent
                                                        ? "bg-amber-500/20 text-amber-300"
                                                        : "bg-emerald-500/15 text-emerald-300"
                                                }`}
                                        >
                                            {inc.sla_status.replace(/_/g, " ")} ({inc.age_minutes}m /{" "}
                                            {inc.sla_target_minutes}m)
                                        </span>
                                    </div>
                                    <div className="text-slate-300">
                                        Assignee: <strong>{inc.assigned_officer}</strong> • Disputed:{" "}
                                        <strong>₹{inc.disputed_inr.toLocaleString("en-IN")}</strong>{" "}
                                        — <span className="text-slate-400">{inc.next_action}</span>
                                    </div>
                                </div>

                                <div>
                                    {inc.acknowledged ? (
                                        <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 font-mono text-[11px] font-semibold text-emerald-300">
                                            Acknowledged
                                        </span>
                                    ) : (
                                        <button
                                            type="button"
                                            onClick={() => handleAcknowledge(inc.incident_id)}
                                            className="rounded-lg bg-amber-400 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-300"
                                        >
                                            Acknowledge Escalation
                                        </button>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>
            </div>

            {/* AI Shift Handover Brief & Unresolved SLA Digest */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                        <span className="rounded bg-cyan-500/20 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase text-cyan-300">
                            Unresolved SLA Digest
                        </span>
                        <h3 className="mt-1 text-base font-bold text-white">
                            Officer Shift Handover AI Brief
                        </h3>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                        <button
                            type="button"
                            onClick={handleAutoGenerateBrief}
                            disabled={briefLoading}
                            className="rounded-lg bg-cyan-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
                        >
                            {briefLoading ? "Generating Brief..." : "Auto-Generate Shift Brief"}
                        </button>
                        {aiBrief && (
                            <>
                                <button
                                    type="button"
                                    onClick={() => {
                                        navigator.clipboard?.writeText(aiBrief.brief_markdown || "");
                                        setCopiedBrief(true);
                                        setTimeout(() => setCopiedBrief(false), 2000);
                                    }}
                                    className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                                >
                                    {copiedBrief ? "✓ Copied" : "Copy Brief"}
                                </button>
                                <button
                                    type="button"
                                    onClick={() =>
                                        downloadSheet(
                                            aiBrief.brief_markdown || "",
                                            "Shift_Handover_Brief.md",
                                            "text/markdown;charset=utf-8"
                                        )
                                    }
                                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                                >
                                    Export (.md)
                                </button>
                            </>
                        )}
                    </div>
                </div>

                {aiBrief && (
                    <pre className="max-h-60 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {aiBrief.brief_markdown}
                    </pre>
                )}
            </div>
        </section>
    );
}