import { useState } from "react";
import {
    SAMPLE_BATCH_NOTES,
    VALID_DENOMINATIONS,
    auditCurrencyBatchLocally,
} from "../serialNumberRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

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
        </section>
    );
}