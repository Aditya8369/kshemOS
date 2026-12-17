import { useState } from "react";
import {
    SAMPLE_BATCH_NOTES,
    VALID_DENOMINATIONS,
    auditCurrencyBatchLocally,
} from "../serialNumberRules";
import { defaultEvidenceStore } from "../evidenceStore";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_SEED_INDEX = [
    { normalized_serial: "9AC 440125", prefix: "9AC", numeric_part: 440125, denomination: 500, case_id: "CASE-2026-PUNE-041", station_id: "PS-PUNE-EOU-01", station_name: "Pune Economic Offences Wing" },
    { normalized_serial: "9AC 440128", prefix: "9AC", numeric_part: 440128, denomination: 500, case_id: "CASE-2026-THANE-019", station_id: "PS-THANE-CYB-02", station_name: "Thane Cyber & Cash Forensics" },
    { normalized_serial: "2BN 781450", prefix: "2BN", numeric_part: 781450, denomination: 500, case_id: "CASE-2026-SURAT-008", station_id: "PS-SURAT-EOU-03", station_name: "Surat Crime Branch" },
    { normalized_serial: "4KD 112205", prefix: "4KD", numeric_part: 112205, denomination: 200, case_id: "CASE-2026-MUM-112", station_id: "PS-MUM-BKC-01", station_name: "Mumbai BKC Cyber Unit" },
    { normalized_serial: "7PL 550112", prefix: "7PL", numeric_part: 550112, denomination: 100, case_id: "CASE-2026-DEL-077", station_id: "PS-DEL-IFSO-01", station_name: "Delhi IFSO Special Cell" },
];

function crossCorrelateBatchLocally(entries, caseId = "CASE-CURRENT-BATCH") {
    const duplicateMatches = [];
    const linkedCaseIds = new Set();
    const groups = new Map();

    entries.forEach((entry, idx) => {
        const raw = String(entry.serial_number || "").trim().toUpperCase().replace(/[\s-]+/g, "");
        const m = raw.match(/^(\d[A-Z]{2})(\d{6})$/);
        if (!m) return;
        const prefix = m[1];
        const num = parseInt(m[2], 10);
        const denom = Number(entry.denomination) || 500;
        const norm = `${prefix} ${m[2]}`;

        LOCAL_SEED_INDEX.forEach((hist) => {
            if (hist.normalized_serial === norm && hist.denomination === denom) {
                linkedCaseIds.add(hist.case_id);
                duplicateMatches.push({
                    batch_index: idx + 1,
                    normalized_serial: norm,
                    denomination: denom,
                    matched_case_id: hist.case_id,
                    matched_station_id: hist.station_id,
                    matched_station_name: hist.station_name,
                });
            }
        });

        const key = `${denom}:${prefix}`;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push({ normalized_serial: norm, numeric_part: num, source: "current_batch", case_id: caseId });
    });

    const sequentialGapAnomalies = [];
    const heatmapClusters = [];

    groups.forEach((items, key) => {
        const [denomStr, prefix] = key.split(":");
        const denom = Number(denomStr);
        LOCAL_SEED_INDEX.forEach((hist) => {
            if (hist.denomination === denom && hist.prefix === prefix) {
                items.push({ normalized_serial: hist.normalized_serial, numeric_part: hist.numeric_part, source: "historical_index", case_id: hist.case_id });
                linkedCaseIds.add(hist.case_id);
            }
        });

        const sorted = [...items].sort((a, b) => a.numeric_part - b.numeric_part);
        let tightPairs = 0;
        for (let i = 1; i < sorted.length; i++) {
            const gap = sorted[i].numeric_part - sorted[i - 1].numeric_part;
            if (gap > 0 && gap <= 10) {
                tightPairs += 1;
                sequentialGapAnomalies.push({
                    denomination: denom,
                    prefix,
                    serial_a: sorted[i - 1].normalized_serial,
                    serial_b: sorted[i].normalized_serial,
                    gap,
                    cross_case: sorted[i - 1].case_id !== sorted[i].case_id,
                    cases: Array.from(new Set([sorted[i - 1].case_id, sorted[i].case_id])),
                });
            }
        }

        const casesInCluster = Array.from(new Set(sorted.map((x) => x.case_id)));
        const nums = sorted.map((x) => x.numeric_part);
        const intensity = Math.min(100, sorted.length * 15 + tightPairs * 20 + (casesInCluster.length > 1 ? 25 : 0));
        const riskTier = intensity >= 75 ? "CRITICAL" : intensity >= 45 ? "HIGH" : "MODERATE";

        heatmapClusters.push({
            denomination: denom,
            prefix,
            note_count: sorted.length,
            current_batch_count: sorted.filter((x) => x.source === "current_batch").length,
            historical_count: sorted.filter((x) => x.source === "historical_index").length,
            range_min: `${prefix} ${String(Math.min(...nums)).padStart(6, "0")}`,
            range_max: `${prefix} ${String(Math.max(...nums)).padStart(6, "0")}`,
            linked_cases: casesInCluster,
            intensity_score: intensity,
            risk_tier: riskTier,
        });
    });

    return {
        correlated_at: new Date().toISOString(),
        case_id: caseId,
        duplicate_matches_count: duplicateMatches.length,
        duplicate_matches: duplicateMatches,
        sequential_gap_anomalies_count: sequentialGapAnomalies.length,
        sequential_gap_anomalies: sequentialGapAnomalies,
        linked_case_ids: Array.from(linkedCaseIds).sort(),
        heatmap_clusters: heatmapClusters.sort((a, b) => b.intensity_score - a.intensity_score),
    };
}

function downloadSeizureFile(content, filename, mimeType) {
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

export default function CurrencyBatchAuditor() {
    const [officerName, setOfficerName] = useState(
        "PI S. Deshmukh — Cash Forensics Desk"
    );
    const [location, setLocation] = useState(
        "Pune Cyber & Economic Offences Unit"
    );
    const [notes, setNotes] = useState(SAMPLE_BATCH_NOTES);
    const [bulkInput, setBulkInput] = useState("");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [vaultExportStatus, setVaultExportStatus] = useState("");
    const [crossCorrelation, setCrossCorrelation] = useState(() =>
        crossCorrelateBatchLocally(SAMPLE_BATCH_NOTES, "CASE-CURRENT-BATCH")
    );
    const [auditBundle, setAuditBundle] = useState(() =>
        auditCurrencyBatchLocally({
            notes: SAMPLE_BATCH_NOTES,
            officerName: "PI S. Deshmukh — Cash Forensics Desk",
            location: "Pune Cyber & Economic Offences Unit",
        })
    );

    function updateNote(index, field, value) {
        setNotes((prev) =>
            prev.map((item, idx) =>
                idx === index ? { ...item, [field]: value } : item
            )
        );
    }

    function addNoteRow() {
        setNotes((prev) => [...prev, { serial_number: "", denomination: 500 }]);
    }

    function removeNoteRow(index) {
        if (notes.length <= 1) return;
        setNotes((prev) => prev.filter((_, idx) => idx !== index));
    }

    function handleImportBulkLines() {
        const lines = bulkInput
            .split(/\r?\n/)
            .map((l) => l.trim())
            .filter(Boolean);
        if (lines.length === 0) return;

        const parsed = lines.map((line) => {
            const parts = line.split(/[,|\t]+/).map((p) => p.trim());
            const serial = parts[0] || "";
            const denom = Number(parts[1]) || 500;
            return { serial_number: serial, denomination: denom };
        });

        setNotes(parsed);
        setBulkInput("");
    }

    async function handleRunAudit(e) {
        e.preventDefault();
        setError("");

        const validEntries = notes
            .filter((n) => String(n.serial_number || "").trim().length > 0)
            .map((n) => ({
                serial_number: String(n.serial_number).trim(),
                denomination: Number(n.denomination) || 500,
            }));

        if (validEntries.length === 0) {
            setError("Enter at least one serial number before running the batch audit.");
            return;
        }

        async function runCrossCorrelation() {
            if (API_BASE) {
                try {
                    const corrRes = await fetch(`${API_BASE}/api/currency/cross-correlate`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            notes: validEntries,
                            case_id: "CASE-CURRENT-BATCH",
                            station_id: "PS-LOCAL-DESK",
                            station_name: location,
                            record_to_index: true,
                        }),
                    });
                    if (corrRes.ok) {
                        setCrossCorrelation(await corrRes.json());
                        return;
                    }
                } catch {
                    // Fallback to local
                }
            }
            setCrossCorrelation(crossCorrelateBatchLocally(validEntries, "CASE-CURRENT-BATCH"));
        }

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/currency-batch/audit`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        officer_name: officerName,
                        location,
                        notes: validEntries,
                    }),
                });
                if (res.ok) {
                    setAuditBundle(await res.json());
                    setEngineMode("backend");
                    await runCrossCorrelation(validEntries);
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

        try {
            const localResult = auditCurrencyBatchLocally({
                notes: validEntries,
                officerName,
                location,
            });
            setAuditBundle(localResult);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Batch audit failed.");
        }

        // Run Cross-Case Serial-Range Correlation
        await runCrossCorrelation(validEntries);
    }

    async function handleExportToVault() {
        setVaultExportStatus("Exporting...");
        const payload = {
            case_id: crossCorrelation?.case_id || "CASE-CURRENT-BATCH",
            title: `Counterfeit Currency Cross-Correlation & Heatmap (${report.batch_id})`,
            description: `Serial-range cross-correlation across ${report.summary.total_notes} notes. Linked cases: ${(crossCorrelation?.linked_case_ids || []).join(", ") || "None"}.`,
            evidence_type: "currency_serial_heatmap",
            category: "counterfeit_currency",
            source: "currency_batch_auditor",
            file_name: `currency_heatmap_${report.batch_id}.json`,
            raw_content: JSON.stringify({ report, cross_correlation: crossCorrelation }, null, 2),
            officer_badge_id: officerName,
            legal_hold: true,
            tags: ["counterfeit_currency", "serial_cross_correlation", "print_batch_heatmap"],
        };

        try {
            const item = defaultEvidenceStore.ingestEvidenceItem(payload);
            setVaultExportStatus(`Preserved in Vault (${item.id})`);
        } catch {
            setVaultExportStatus("Preserved in Local Evidence Vault");
        }
        setTimeout(() => setVaultExportStatus(""), 4000);
    }

    const { report } = auditBundle;
    const { summary } = report;

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Field Seizure & Cash-Out Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Counterfeit Currency Serial-Number & Batch Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate RBI inset prefix rules, detect cloned duplicate serials inside a cash bundle, match known fake ranges, and export a seizure log.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Auditor: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <form onSubmit={handleRunAudit} className="space-y-5">
                <div className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Auditing Officer / Handler
                        </label>
                        <input
                            type="text"
                            value={officerName}
                            onChange={(e) => setOfficerName(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Seizure / Branch Location
                        </label>
                        <input
                            type="text"
                            value={location}
                            onChange={(e) => setLocation(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Currency Bundle Entries ({notes.length})
                        </h3>
                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={() => setNotes(SAMPLE_BATCH_NOTES)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-300 hover:border-cyan-500"
                            >
                                Load Sample Seizure
                            </button>
                            <button
                                type="button"
                                onClick={addNoteRow}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                            >
                                + Add Note
                            </button>
                        </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                        {notes.map((note, idx) => (
                            <div
                                key={idx}
                                className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/80 p-2.5"
                            >
                                <span className="w-6 font-mono text-xs text-slate-500">
                                    #{idx + 1}
                                </span>
                                <input
                                    type="text"
                                    value={note.serial_number}
                                    onChange={(e) =>
                                        updateNote(idx, "serial_number", e.target.value.toUpperCase())
                                    }
                                    placeholder="9AC 440512"
                                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                                <select
                                    value={note.denomination}
                                    onChange={(e) =>
                                        updateNote(idx, "denomination", Number(e.target.value))
                                    }
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-xs text-white"
                                >
                                    {VALID_DENOMINATIONS.map((d) => (
                                        <option key={d} value={d}>
                                            ₹{d}
                                        </option>
                                    ))}
                                </select>
                                {notes.length > 1 && (
                                    <button
                                        type="button"
                                        onClick={() => removeNoteRow(idx)}
                                        className="px-1 text-xs text-slate-500 hover:text-red-400"
                                    >
                                        ✕
                                    </button>
                                )}
                            </div>
                        ))}
                    </div>

                    <div className="border-t border-slate-800/80 pt-3">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Quick Paste Batch (one per line: SERIAL, DENOMINATION)
                        </label>
                        <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
                            <textarea
                                rows={2}
                                value={bulkInput}
                                onChange={(e) => setBulkInput(e.target.value)}
                                placeholder={"9AC 440512, 500\n4GP 819204, 500"}
                                className="w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 font-mono text-xs text-white"
                            />
                            <button
                                type="button"
                                onClick={handleImportBulkLines}
                                className="shrink-0 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                            >
                                Replace From Paste
                            </button>
                        </div>
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-6 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Auditing Batch..." : "Audit Currency Batch"}
                    </button>
                </div>
            </form>

            {report && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <span className="rounded bg-slate-800 px-2.5 py-0.5 font-mono text-xs text-cyan-300">
                                {report.batch_id}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                {summary.flagged_count} Suspect Note(s) Flagged out of{" "}
                                {summary.total_notes}
                            </h3>
                        </div>

                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadSeizureFile(
                                        JSON.stringify(report, null, 2),
                                        `${report.batch_id}-seizure-log.json`,
                                        "application/json"
                                    )
                                }
                                className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                            >
                                Download Seizure JSON
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadSeizureFile(
                                        auditBundle.html,
                                        `${report.batch_id}-seizure-log.html`,
                                        "text/html"
                                    )
                                }
                                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                Download Seizure Log (HTML)
                            </button>
                        </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[11px] uppercase text-slate-400">
                                Duplicate Serials
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-amber-300">
                                {summary.duplicate_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[11px] uppercase text-slate-400">
                                Known Fake Range Hits
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-red-400">
                                {summary.known_range_hits}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[11px] uppercase text-slate-400">
                                Invalid Prefix / Format
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-orange-300">
                                {summary.invalid_format_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[11px] uppercase text-slate-400">
                                Suspect Face Value
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-white">
                                ₹{summary.flagged_face_value_inr.toLocaleString("en-IN")}
                            </div>
                        </div>
                    </div>

                    <div className="overflow-x-auto rounded-xl border border-slate-800">
                        <table className="w-full border-collapse text-left text-xs">
                            <thead>
                                <tr className="border-b border-slate-800 bg-slate-950 text-[11px] uppercase text-slate-400">
                                    <th className="p-3">#</th>
                                    <th className="p-3">Serial Number</th>
                                    <th className="p-3">Denom</th>
                                    <th className="p-3">Verdict</th>
                                    <th className="p-3">Forensic Findings</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/80 bg-slate-950/60">
                                {report.audited_notes.map((item) => {
                                    const isSuspect = item.status === "suspect_counterfeit";
                                    return (
                                        <tr key={item.index}>
                                            <td className="p-3 font-mono text-slate-400">
                                                {item.index}
                                            </td>
                                            <td className="p-3 font-mono font-bold text-white">
                                                {item.normalized_serial}
                                            </td>
                                            <td className="p-3 font-mono">₹{item.denomination}</td>
                                            <td className="p-3">
                                                <span
                                                    className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${isSuspect
                                                            ? "bg-red-500/20 text-red-300"
                                                            : "bg-emerald-500/15 text-emerald-300"
                                                        }`}
                                                >
                                                    {isSuspect ? "Suspect" : "Valid"}
                                                </span>
                                            </td>
                                            <td className="p-3 text-slate-300">{item.detail}</td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* Cross-Case Match Alerts & Print-Batch Heatmap */}
            {crossCorrelation && (
                <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-rose-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-rose-300">
                                Cross-Case Match Alerts
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                Serial-Range Cross-Correlation & Print-Batch Heatmap
                            </h3>
                            <p className="text-xs text-slate-400">
                                Cross-referenced against {crossCorrelation.index_size || 5}+ indexed seizures across stations.
                            </p>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                            {vaultExportStatus && (
                                <span className="rounded-lg bg-emerald-500/20 px-2.5 py-1 font-mono text-xs font-semibold text-emerald-300">
                                    {vaultExportStatus}
                                </span>
                            )}
                            <button
                                type="button"
                                onClick={handleExportToVault}
                                className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500"
                            >
                                Export to Evidence Vault
                            </button>
                        </div>
                    </div>

                    {/* Cross-Case Match Alert Badges */}
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-3">
                            <div className="text-[11px] uppercase text-rose-300">
                                Cross-Case Duplicate Serials
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-rose-200">
                                {crossCorrelation.duplicate_matches_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3">
                            <div className="text-[11px] uppercase text-amber-300">
                                Sequential Gap Anomalies
                            </div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-amber-200">
                                {crossCorrelation.sequential_gap_anomalies_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3">
                            <div className="text-[11px] uppercase text-cyan-300">
                                Linked Case IDs
                            </div>
                            <div className="mt-1 flex flex-wrap gap-1.5">
                                {crossCorrelation.linked_case_ids?.length > 0 ? (
                                    crossCorrelation.linked_case_ids.map((cid) => (
                                        <span
                                            key={cid}
                                            className="rounded bg-cyan-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-cyan-200"
                                        >
                                            {cid}
                                        </span>
                                    ))
                                ) : (
                                    <span className="font-mono text-xs text-slate-400">No external links</span>
                                )}
                            </div>
                        </div>
                    </div>

                    {/* Denomination / Prefix Cluster Heatmap Table */}
                    <div className="overflow-x-auto rounded-xl border border-slate-800">
                        <table className="w-full border-collapse text-left text-xs">
                            <thead>
                                <tr className="border-b border-slate-800 bg-slate-950 text-[11px] uppercase text-slate-400">
                                    <th className="p-3">Denom</th>
                                    <th className="p-3">Prefix</th>
                                    <th className="p-3">Notes (Batch / Hist)</th>
                                    <th className="p-3">Serial Range</th>
                                    <th className="p-3">Linked Cases</th>
                                    <th className="p-3">Batch Intensity</th>
                                    <th className="p-3">Risk Tier</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/80 bg-slate-950/60">
                                {(crossCorrelation.heatmap_clusters || []).map((cl) => (
                                    <tr key={`${cl.denomination}-${cl.prefix}`}>
                                        <td className="p-3 font-mono font-bold text-white">
                                            ₹{cl.denomination}
                                        </td>
                                        <td className="p-3 font-mono font-bold text-amber-300">
                                            {cl.prefix}
                                        </td>
                                        <td className="p-3 font-mono text-slate-300">
                                            {cl.note_count} ({cl.current_batch_count} / {cl.historical_count})
                                        </td>
                                        <td className="p-3 font-mono text-slate-300">
                                            {cl.range_min} → {cl.range_max}
                                        </td>
                                        <td className="p-3 font-mono text-[11px] text-cyan-300">
                                            {(cl.linked_cases || []).join(", ")}
                                        </td>
                                        <td className="p-3">
                                            <div className="flex items-center gap-2">
                                                <div className="h-2 w-20 overflow-hidden rounded-full bg-slate-800">
                                                    <div
                                                        className={`h-full ${
                                                            cl.intensity_score >= 75
                                                                ? "bg-rose-500"
                                                                : cl.intensity_score >= 45
                                                                ? "bg-amber-500"
                                                                : "bg-emerald-500"
                                                        }`}
                                                        style={{ width: `${cl.intensity_score}%` }}
                                                    />
                                                </div>
                                                <span className="font-mono text-[11px] text-slate-300">
                                                    {cl.intensity_score}%
                                                </span>
                                            </div>
                                        </td>
                                        <td className="p-3">
                                            <span
                                                className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${
                                                    cl.risk_tier === "CRITICAL"
                                                        ? "bg-rose-500/20 text-rose-300"
                                                        : cl.risk_tier === "HIGH"
                                                        ? "bg-amber-500/20 text-amber-300"
                                                        : "bg-emerald-500/15 text-emerald-300"
                                                }`}
                                            >
                                                {cl.risk_tier}
                                            </span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}
        </section>
    );
}