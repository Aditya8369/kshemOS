import { useState } from "react";
import {
    SAMPLE_INCIDENT_CASES,
    correlateCasesLocally,
} from "../entityMatcher";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function EntityCorrelatorPanel() {
    const [cases, setCases] = useState(SAMPLE_INCIDENT_CASES);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        correlateCasesLocally(SAMPLE_INCIDENT_CASES)
    );

    function updateCase(index, field, value) {
        setCases((prev) =>
            prev.map((c, idx) => (idx === index ? { ...c, [field]: value } : c))
        );
    }

    function addCase() {
        setCases((prev) => [
            ...prev,
            {
                case_id: `INC-2026-${105 + prev.length}`,
                district: "Pune",
                amount_inr: 50000,
                typology: "general_fraud",
                notes: "",
            },
        ]);
    }

    function removeCase(index) {
        if (cases.length <= 1) return;
        setCases((prev) => prev.filter((_, idx) => idx !== index));
    }

    async function handleCorrelate(e) {
        e.preventDefault();
        setError("");
        const payload = {
            cases: cases.map((c) => ({
                ...c,
                amount_inr: Number(c.amount_inr) || 0,
            })),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/correlator/correlate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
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
            setResult(correlateCasesLocally(payload.cases));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Correlation failed.");
        }
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Cross-District Entity Resolution
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Cross-Case Entity Deduplicator & Alias Correlator
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Canonicalize phone numbers, UPI VPAs, domains, and account numbers across complaints to merge linked cases into unified investigation threads.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Engine: {engineMode === "backend" ? "FastAPI Live" : "Local Union-Find"}
                </span>
            </div>

            <form onSubmit={handleCorrelate} className="space-y-4">
                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div className="flex items-center justify-between">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Incident Reports ({cases.length})
                        </h3>
                        <button
                            type="button"
                            onClick={addCase}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                        >
                            + Add Incident
                        </button>
                    </div>

                    <div className="space-y-2.5">
                        {cases.map((c, idx) => (
                            <div
                                key={idx}
                                className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                            >
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                                    <input
                                        type="text"
                                        value={c.case_id}
                                        onChange={(e) => updateCase(idx, "case_id", e.target.value)}
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white sm:col-span-3"
                                    />
                                    <input
                                        type="text"
                                        value={c.district}
                                        onChange={(e) => updateCase(idx, "district", e.target.value)}
                                        placeholder="District"
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white sm:col-span-3"
                                    />
                                    <input
                                        type="number"
                                        min={0}
                                        value={c.amount_inr}
                                        onChange={(e) => updateCase(idx, "amount_inr", e.target.value)}
                                        placeholder="Amount INR"
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white sm:col-span-3"
                                    />
                                    <button
                                        type="button"
                                        onClick={() => removeCase(idx)}
                                        disabled={cases.length <= 1}
                                        className="rounded-lg border border-slate-800 text-xs text-slate-400 hover:text-red-400 disabled:opacity-30 sm:col-span-3"
                                    >
                                        Remove
                                    </button>
                                </div>
                                <textarea
                                    rows={2}
                                    value={c.notes}
                                    onChange={(e) => updateCase(idx, "notes", e.target.value)}
                                    placeholder="Paste complaint notes with phones, VPAs, domains, or account numbers..."
                                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2 font-mono text-xs text-slate-200"
                                />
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
                        {loading ? "Correlating..." : "Normalize & Correlate Cases"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Linked Ring Threads</div>
                            <div className="mt-1 font-mono text-2xl font-extrabold text-amber-300">
                                {result.linked_thread_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Shared Canonical Entities</div>
                            <div className="mt-1 font-mono text-2xl font-extrabold text-cyan-300">
                                {result.shared_entity_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Total Cases Analyzed</div>
                            <div className="mt-1 font-mono text-2xl font-extrabold text-white">
                                {result.total_cases}
                            </div>
                        </div>
                    </div>

                    <div className="space-y-3">
                        {result.threads.map((thread) => (
                            <div
                                key={thread.thread_id}
                                className={`space-y-2 rounded-xl border p-4 text-xs ${thread.is_linked_ring
                                        ? "border-amber-500/50 bg-amber-950/20"
                                        : "border-slate-800 bg-slate-950/75"
                                    }`}
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <div className="flex items-center gap-2">
                                        <span className="font-mono text-sm font-bold text-white">
                                            {thread.thread_id}
                                        </span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-200">
                                            {thread.case_count} case(s) • {thread.districts.join(", ")}
                                        </span>
                                    </div>
                                    <span className="font-mono font-bold text-emerald-300">
                                        ₹{thread.total_disputed_inr.toLocaleString("en-IN")}
                                    </span>
                                </div>
                                <div className="font-mono text-slate-300">
                                    Cases: {thread.case_ids.join(" ↔ ")}
                                </div>
                                {thread.shared_entities.length > 0 && (
                                    <div className="flex flex-wrap gap-2 pt-1">
                                        {thread.shared_entities.map((ent, i) => (
                                            <span
                                                key={i}
                                                className="rounded border border-cyan-500/40 bg-cyan-950/40 px-2.5 py-0.5 font-mono text-[11px] text-cyan-200"
                                            >
                                                {ent.type}: {ent.canonical_value} ({ent.overlap_count}x)
                                            </span>
                                        ))}
                                    </div>
                                )}
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </section>
    );
}