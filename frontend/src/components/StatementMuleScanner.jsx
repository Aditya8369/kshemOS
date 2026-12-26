import { useState } from "react";
import {
    SAMPLE_STATEMENT_CSV,
    scanStatementCsvLocally,
} from "../statementCsvParser";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function StatementMuleScanner() {
    const [csvText, setCsvText] = useState(SAMPLE_STATEMENT_CSV);
    const [dwellMinutes, setDwellMinutes] = useState(15);
    const [structThreshold, setStructThreshold] = useState(50000);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [report, setReport] = useState(() =>
        scanStatementCsvLocally({
            csvText: SAMPLE_STATEMENT_CSV,
            dwellThresholdMinutes: 15,
            structuringThresholdInr: 50000,
        })
    );

    async function handleCsvUpload(e) {
        const file = e.target.files?.[0];
        if (!file) return;
        setCsvText(await file.text());
        setError("");
    }

    async function handleScan(e) {
        e.preventDefault();
        setError("");

        const payload = {
            csv_text: csvText,
            dwell_threshold_minutes: Number(dwellMinutes) || 15,
            structuring_threshold_inr: Number(structThreshold) || 50000,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/statement-scanner/scan`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setReport(await res.json());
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
            setReport(
                scanStatementCsvLocally({
                    csvText: payload.csv_text,
                    dwellThresholdMinutes: payload.dwell_threshold_minutes,
                    structuringThresholdInr: payload.structuring_threshold_inr,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "CSV scan failed.");
        }
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Bank Trail & Structuring Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Bank Statement CSV Mule-Pattern Scanner
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Compute inflow/outflow dwell times, detect structuring just below reporting thresholds, highlight fan-in/fan-out spikes, and rank suspect accounts.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Scanner: {engineMode === "backend" ? "FastAPI Live" : "Local CSV"}
                </span>
            </div>

            <form
                onSubmit={handleScan}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Rapid Dwell Window (Minutes)
                        </label>
                        <input
                            type="number"
                            min={1}
                            max={180}
                            value={dwellMinutes}
                            onChange={(e) => setDwellMinutes(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Structuring Threshold (INR)
                        </label>
                        <input
                            type="number"
                            min={5000}
                            step={1000}
                            value={structThreshold}
                            onChange={(e) => setStructThreshold(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="flex items-end">
                        <label className="w-full cursor-pointer rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-center text-xs font-semibold text-cyan-300 hover:border-cyan-500">
                            Upload Statement CSV
                            <input type="file" accept=".csv,.txt" onChange={handleCsvUpload} className="hidden" />
                        </label>
                    </div>
                </div>

                <textarea
                    rows={6}
                    value={csvText}
                    onChange={(e) => setCsvText(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-100"
                />

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Scanning CSV..." : "Scan Statement for Mule Patterns"}
                    </button>
                </div>
            </form>

            {report && (
                <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Transactions Scanned</div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-white">
                                {report.total_transactions}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Unique Accounts</div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-cyan-300">
                                {report.unique_accounts}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Suspect Accounts (≥ 40)</div>
                            <div className="mt-1 font-mono text-xl font-extrabold text-red-400">
                                {report.suspect_accounts_count}
                            </div>
                        </div>
                    </div>

                    <div className="space-y-3">
                        {report.ranked_accounts.map((acc) => (
                            <div
                                key={acc.account_id}
                                className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs"
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <div className="flex items-center gap-2">
                                        <span className="font-mono text-sm font-bold text-white">
                                            {acc.account_id}
                                        </span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            In: ₹{acc.total_inflow_inr.toLocaleString("en-IN")} • Out: ₹{acc.total_outflow_inr.toLocaleString("en-IN")}
                                        </span>
                                    </div>
                                    <span className="rounded-full bg-red-500/20 px-3 py-0.5 font-mono font-bold uppercase text-red-300">
                                        Risk {acc.risk_score}/100 ({acc.risk_band})
                                    </span>
                                </div>

                                {acc.flags.length > 0 && (
                                    <ul className="space-y-1.5 pt-1">
                                        {acc.flags.map((f) => (
                                            <li key={f.code} className="text-slate-300">
                                                <strong className="text-amber-300">{f.title}:</strong> {f.detail}
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </section>
    );
}