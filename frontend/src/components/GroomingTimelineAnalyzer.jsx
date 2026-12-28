import { useState } from "react";
import {
    GROOMING_STAGE_DEFINITIONS,
    SAMPLE_GROOMING_TIMELINE,
    analyzeGroomingTimelineLocally,
} from "../groomingStageRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function GroomingTimelineAnalyzer() {
    const [entries, setEntries] = useState(SAMPLE_GROOMING_TIMELINE);
    const [totalDepositedInr, setTotalDepositedInr] = useState(125000);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        analyzeGroomingTimelineLocally({
            conversationEntries: SAMPLE_GROOMING_TIMELINE,
            totalDepositedInr: 125000,
        })
    );

    function updateEntry(index, field, value) {
        setEntries((prev) =>
            prev.map((item, idx) =>
                idx === index ? { ...item, [field]: value } : item
            )
        );
    }

    function addEntryRow() {
        const nextDay =
            entries.length > 0 ? Number(entries[entries.length - 1].day) + 3 : 1;
        setEntries((prev) => [
            ...prev,
            { day: nextDay, sender: "Contact", message: "" },
        ]);
    }

    function removeEntryRow(index) {
        if (entries.length <= 1) return;
        setEntries((prev) => prev.filter((_, idx) => idx !== index));
    }

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");

        const validEntries = entries
            .filter((item) => String(item.message || "").trim().length > 0)
            .map((item) => ({
                day: Number(item.day) || 1,
                sender: String(item.sender || "Contact").trim(),
                message: String(item.message).trim(),
            }));

        if (validEntries.length === 0) {
            setError("Add at least one conversation message to analyze.");
            return;
        }

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/grooming/analyze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        conversation_entries: validEntries,
                        total_deposited_inr: Number(totalDepositedInr) || 0,
                    }),
                });
                if (res.ok) {
                    setResult(await res.json());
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
            setResult(
                analyzeGroomingTimelineLocally({
                    conversationEntries: validEntries,
                    totalDepositedInr: Number(totalDepositedInr) || 0,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Timeline analysis failed.");
        }
    }

    const score = result?.escalation_risk_score ?? 0;
    const badgeClass =
        score >= 70
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 40
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        Long-Horizon Romance & Crypto Fraud Guard
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Pig-Butchering Grooming Timeline Analyzer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Track multi-week conversation progression across love-bombing pivots, wealth flexing, simulated small withdrawals, and frozen-account tax demands.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Analyzer: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <form onSubmit={handleAnalyze} className="space-y-4">
                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Chronological Chat Milestones ({entries.length})
                        </h3>
                        <div className="flex items-center gap-3">
                            <div className="flex items-center gap-2 text-xs text-slate-400">
                                <span>Deposited (INR):</span>
                                <input
                                    type="number"
                                    min={0}
                                    value={totalDepositedInr}
                                    onChange={(e) => setTotalDepositedInr(e.target.value)}
                                    className="w-28 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-xs text-white"
                                />
                            </div>
                            <button
                                type="button"
                                onClick={addEntryRow}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                            >
                                + Add Message
                            </button>
                        </div>
                    </div>

                    <div className="space-y-2.5">
                        {entries.map((item, idx) => (
                            <div
                                key={idx}
                                className="grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3 sm:grid-cols-12"
                            >
                                <input
                                    type="number"
                                    min={1}
                                    value={item.day}
                                    onChange={(e) => updateEntry(idx, "day", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-xs text-white sm:col-span-1"
                                    placeholder="Day"
                                />
                                <input
                                    type="text"
                                    value={item.sender}
                                    onChange={(e) => updateEntry(idx, "sender", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white sm:col-span-2"
                                    placeholder="Sender"
                                />
                                <input
                                    type="text"
                                    value={item.message}
                                    onChange={(e) => updateEntry(idx, "message", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white sm:col-span-8"
                                    placeholder="Paste message snippet from this day..."
                                />
                                <button
                                    type="button"
                                    onClick={() => removeEntryRow(idx)}
                                    disabled={entries.length <= 1}
                                    className="rounded-lg border border-slate-800 text-xs text-slate-400 hover:text-red-400 disabled:opacity-30 sm:col-span-1"
                                >
                                    ✕
                                </button>
                            </div>
                        ))}
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-6 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Analyzing Progression..." : "Analyze Grooming Escalation"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Cumulative Escalation Risk Score ({result.days_span}-Day Span)
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.escalation_risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                        <div className="text-right font-mono text-xs text-slate-300">
                            {result.stages_detected_count} / 4 Grooming Stages Hit
                        </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                        {GROOMING_STAGE_DEFINITIONS.map((def) => {
                            const hit = result.detected_stages.some(
                                (s) => s.stage_key === def.stage_key
                            );
                            return (
                                <div
                                    key={def.stage_key}
                                    className={`rounded-xl border p-3 text-xs font-bold ${hit
                                            ? "border-red-500/60 bg-red-950/35 text-red-200"
                                            : "border-slate-800 bg-slate-950/50 text-slate-500"
                                        }`}
                                >
                                    {def.label}
                                </div>
                            );
                        })}
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    <div className="space-y-2.5">
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Annotated Escalation Timeline
                        </h3>
                        {result.timeline.map((item, idx) => (
                            <div
                                key={idx}
                                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                            >
                                <div className="max-w-3xl space-y-1">
                                    <div className="font-mono font-bold text-cyan-300">
                                        Day {item.day} • {item.sender}
                                    </div>
                                    <p className="text-slate-200">{item.message}</p>
                                </div>
                                <span className="rounded bg-slate-800 px-2.5 py-1 font-mono font-bold text-amber-300">
                                    Cum. Risk: {item.cumulative_risk}
                                </span>
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </section>
    );
}