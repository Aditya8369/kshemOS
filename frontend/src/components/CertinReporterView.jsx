import { useEffect, useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const INCIDENT_TYPES = [
    "Identity theft, spoofing, and phishing attacks",
    "Fraudulent financial/UPI/AePS/V-KYC transaction compromise",
    "Compromise of critical systems/information",
    "Unauthorised access of IT systems/data",
    "Malicious code attacks (ransomware, trojan, worm, spyware)",
    "Data breach / Data leak",
    "Attacks on Cloud / API / IoT / Payment Systems",
    "Denial of Service (DoS) / Distributed Denial of Service (DDoS)",
];

function downloadFile(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function formatCountdown(detectedIso, nowMs) {
    const detectedMs = detectedIso ? new Date(detectedIso).getTime() : nowMs;
    const deadlineMs = detectedMs + 6 * 3600 * 1000;
    const diffSec = Math.floor((deadlineMs - nowMs) / 1000);
    const overdue = diffSec < 0;
    const abs = Math.abs(diffSec);
    const h = String(Math.floor(abs / 3600)).padStart(2, "0");
    const m = String(Math.floor((abs % 3600) / 60)).padStart(2, "0");
    const s = String(abs % 60).padStart(2, "0");
    return {
        overdue,
        band: overdue ? "overdue" : diffSec <= 3600 ? "critical" : diffSec <= 7200 ? "warning" : "on_track",
        label: overdue ? `OVERDUE by ${h}h ${m}m ${s}s` : `${h}h ${m}m ${s}s remaining`,
        deadlineUtc: new Date(deadlineMs).toISOString(),
    };
}

function buildLocalDraft(form) {
    const now = new Date();
    const sla = formatCountdown(form.detected_at_iso, now.getTime());
    const iocList = String(form.iocsText || "")
        .split(/[\n,]+/)
        .map((x) => x.trim())
        .filter(Boolean);
    const reportId = `CERTIN-LOCAL-${now.toISOString().slice(0, 10).replace(/-/g, "")}-${Math.random()
        .toString(16)
        .slice(2, 6)
        .toUpperCase()}`;

    const plainLines = [
        `CERT-In CYBER INCIDENT REPORT — REF: ${reportId}`,
        `SUBMIT TO: incident@cert-in.org.in | Helpline: 1800-11-4949`,
        `6-HOUR SLA: ${sla.label} (Deadline UTC: ${sla.deadlineUtc})`,
        `ORGANIZATION: ${form.organization_name} (${form.sector})`,
        `REPORTER: ${form.reporter_name || "Security Officer"} | ${form.reporter_email} | ${form.reporter_phone}`,
        `INCIDENT TYPE: ${form.incident_type} (${form.severity.toUpperCase()})`,
        `AFFECTED SYSTEMS: ${form.affected_systems || "Pending inventory"}`,
        `SUMMARY: ${form.incident_summary || "Pending summary"}`,
        `IOCs (${iocList.length}): ${iocList.join(", ") || "None attached"}`,
        `REMEDIATION: ${form.remediation_actions || "Containment in progress"}`,
    ];
    const plainText = plainLines.join("\n");

    return {
        report_id: reportId,
        sla: { ...sla, display_label: sla.label, deadline_utc: sla.deadlineUtc },
        plain_text: plainText,
        html: `<pre>${plainText}</pre>`,
    };
}

export default function CertinReporterView() {
    const defaultDetected = new Date(Date.now() - 45 * 60 * 1000).toISOString().slice(0, 16);
    const [form, setForm] = useState({
        organization_name: "Deccan Payments FinTech Pvt Ltd",
        sector: "BFSI / Fintech",
        reporter_name: "CISO / SOC Duty Officer",
        reporter_designation: "CISO",
        reporter_email: "soc@deccanpayments.in",
        reporter_phone: "+91-9822000000",
        detected_at_iso: defaultDetected,
        incident_type: INCIDENT_TYPES[1],
        severity: "high",
        affected_systems: "UPI Checkout API, Mobile App Auth Gateway",
        incident_summary:
            "Detected automated credential-stuffing and spoofed UPI collect links targeting retail customers via a lookalike domain.",
        iocsText: "185.220.101.42\nfake-deccanpay.xyz\nrefund.desk@okicici",
        remediation_actions:
            "Blocked offending IP range at WAF, invalidated suspicious sessions, submitted domain takedown, and alerted partner banks.",
        logs_preserved_180_days: true,
        ntp_synced: true,
        rbi_or_sebi_notified: false,
    });

    const [nowMs, setNowMs] = useState(Date.now());
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [draft, setDraft] = useState(null);

    useEffect(() => {
        const id = setInterval(() => setNowMs(Date.now()), 1000);
        return () => clearInterval(id);
    }, []);

    const liveSla = formatCountdown(form.detected_at_iso, nowMs);

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handleGenerate(e) {
        e.preventDefault();
        setError("");

        const payload = {
            ...form,
            iocs: String(form.iocsText || "")
                .split(/[\n,]+/)
                .map((x) => x.trim())
                .filter(Boolean),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/certin/draft-report`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setDraft(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
                const errJson = await res.json().catch(() => ({}));
                if (res.status === 400 && errJson.detail) {
                    setError(errJson.detail);
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setDraft(buildLocalDraft(form));
        setEngineMode("local");
    }

    const slaBadgeStyle =
        liveSla.band === "overdue" || liveSla.band === "critical"
            ? "border-red-500/50 bg-red-950/40 text-red-300"
            : liveSla.band === "warning"
                ? "border-amber-500/50 bg-amber-950/30 text-amber-300"
                : "border-emerald-500/40 bg-emerald-950/25 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        CERT-In 6-Hour Compliance Workflow
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        CERT-In Incident Report Builder
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Map incident telemetry, IOCs, and affected systems into a structured 6-hour CERT-In reporting draft with live SLA countdown.
                    </p>
                </div>
                <div className={`rounded-xl border px-3.5 py-2 font-mono text-xs font-extrabold ${slaBadgeStyle}`}>
                    6-Hr SLA: {liveSla.label}
                </div>
            </div>

            <form
                onSubmit={handleGenerate}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Organization Name
                        </label>
                        <input
                            type="text"
                            value={form.organization_name}
                            onChange={(e) => updateField("organization_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Sector
                        </label>
                        <input
                            type="text"
                            value={form.sector}
                            onChange={(e) => updateField("sector", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Detection Timestamp (Local/UTC)
                        </label>
                        <input
                            type="datetime-local"
                            value={form.detected_at_iso}
                            onChange={(e) => updateField("detected_at_iso", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            CERT-In Incident Category
                        </label>
                        <select
                            value={form.incident_type}
                            onChange={(e) => updateField("incident_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            {INCIDENT_TYPES.map((t) => (
                                <option key={t} value={t}>
                                    {t}
                                </option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Severity
                        </label>
                        <select
                            value={form.severity}
                            onChange={(e) => updateField("severity", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="critical">Critical</option>
                            <option value="high">High</option>
                            <option value="medium">Medium</option>
                            <option value="low">Low</option>
                        </select>
                    </div>
                    <div className="sm:col-span-3">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Affected Systems / Assets
                        </label>
                        <input
                            type="text"
                            value={form.affected_systems}
                            onChange={(e) => updateField("affected_systems", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Incident Summary
                        </label>
                        <textarea
                            rows={3}
                            value={form.incident_summary}
                            onChange={(e) => updateField("incident_summary", e.target.value)}
                            className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            IOCs (IPs, Domains, VPAs, Hashes — one per line)
                        </label>
                        <textarea
                            rows={3}
                            value={form.iocsText}
                            onChange={(e) => updateField("iocsText", e.target.value)}
                            className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Containment & Remediation Actions
                    </label>
                    <textarea
                        rows={2}
                        value={form.remediation_actions}
                        onChange={(e) => updateField("remediation_actions", e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                    />
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={form.logs_preserved_180_days}
                            onChange={(e) => updateField("logs_preserved_180_days", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        180-Day ICT Logs Preserved
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={form.ntp_synced}
                            onChange={(e) => updateField("ntp_synced", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        NTP Synced (NIC / NPL)
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={form.rbi_or_sebi_notified}
                            onChange={(e) => updateField("rbi_or_sebi_notified", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        RBI / SEBI Notified
                    </label>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex items-center justify-between">
                    <span className="text-xs text-slate-400">
                        Renderer: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                    </span>
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Generating Draft..." : "Generate 6-Hour CERT-In Draft"}
                    </button>
                </div>
            </form>

            {draft && (
                <div className="space-y-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/15 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                                {draft.report_id}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                CERT-In Incident Report Draft Ready
                            </h3>
                        </div>
                        <div className="flex gap-2">
                            <button
                                type="button"
                                onClick={() => downloadFile(draft.plain_text, `${draft.report_id}.txt`, "text/plain")}
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3.5 py-2 text-xs font-bold text-white"
                            >
                                Download .TXT
                            </button>
                            <button
                                type="button"
                                onClick={() => downloadFile(draft.html, `${draft.report_id}.html`, "text/html")}
                                className="rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950"
                            >
                                Download HTML
                            </button>
                        </div>
                    </div>
                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {draft.plain_text}
                    </pre>
                </div>
            )}
        </section>
    );
}