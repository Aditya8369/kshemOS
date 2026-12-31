import { useEffect, useState } from "react";
import { runBenchmarkLocally } from "../benchmarkDataset";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function RuleBenchmarkView() {
    const [threshold, setThreshold] = useState(50);
    const [customCases, setCustomCases] = useState([]);
    const [newTranscript, setNewTranscript] = useState("");
    const [newCategory, setNewCategory] = useState("edge_case");
    const [newExpectedScam, setNewExpectedScam] = useState(true);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [report, setReport] = useState(() =>
        runBenchmarkLocally({ threshold: 50, customCases: [] })
    );

    useEffect(() => {
        let active = true;
        async function executeBenchmark() {
            if (API_BASE) {
                setLoading(true);
                try {
                    const res = await fetch(`${API_BASE}/api/benchmark/run`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            threshold,
                            custom_cases: customCases,
                        }),
                    });
                    if (res.ok) {
                        const payload = await res.json();
                        if (!active) return;
                        setReport(payload);
                        setEngineMode("backend");
                        setLoading(false);
                        return;
                    }
                } catch {
                    // Fall back to local benchmark runner
                }
                if (active) setLoading(false);
            }

            if (!active) return;
            setReport(runBenchmarkLocally({ threshold, customCases }));
            setEngineMode("local");
        }

        executeBenchmark();
        return () => {
            active = false;
        };
    }, [threshold, customCases]);

    function handleAddCustomCase(e) {
        e.preventDefault();
        const trimmed = newTranscript.trim();
        if (!trimmed) return;
        setCustomCases((prev) => [
            ...prev,
            {
                case_id: `CUSTOM-${String(prev.length + 1).padStart(3, "0")}`,
                category: newCategory.trim() || "edge_case",
                expected_is_scam: newExpectedScam,
                transcript: trimmed,
            },
        ]);
        setNewTranscript("");
    }

    const m = report.metrics;
    const cm = report.confusion_matrix;

    return (
        <section className="mx-auto max-w-6xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Contributor & Officer Rule Diagnostics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Scam Detection Rule Regression Benchmarker
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Measure precision, recall, F1 score, and scoring latency across labeled scam and benign scripts to isolate false positives and missed edge cases.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Runner: {engineMode === "backend" ? "FastAPI Live" : "Local Suite"}
                    {loading ? " (Running...)" : ""}
                </span>
            </div>

            <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Precision
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-cyan-300">
                        {(m.precision * 100).toFixed(1)}%
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Recall
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-emerald-400">
                        {(m.recall * 100).toFixed(1)}%
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        F1 Score
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-white">
                        {(m.f1_score * 100).toFixed(1)}%
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Avg / P95 Latency
                    </div>
                    <div className="mt-1 font-mono text-lg font-extrabold text-amber-300">
                        {m.avg_latency_ms} / {m.p95_latency_ms} ms
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Misclassified
                    </div>
                    <div
                        className={`mt-1 font-mono text-2xl font-extrabold ${report.misclassified_count > 0
                                ? "text-red-400"
                                : "text-emerald-400"
                            }`}
                    >
                        {report.misclassified_count} / {report.total_cases}
                    </div>
                </div>
            </div>

            <div className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 md:grid-cols-2">
                <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold uppercase tracking-wider text-slate-400">
                            Classification Risk Cutoff Threshold
                        </span>
                        <span className="font-mono text-sm font-bold text-cyan-300">
                            Score ≥ {threshold}
                        </span>
                    </div>
                    <input
                        type="range"
                        min={15}
                        max={85}
                        step={5}
                        value={threshold}
                        onChange={(e) => setThreshold(Number(e.target.value))}
                        className="w-full accent-cyan-400"
                    />
                    <p className="text-xs text-slate-400">
                        Adjust the decision boundary to observe precision vs. recall trade-offs across edge cases.
                    </p>
                </div>

                <div className="grid grid-cols-4 gap-2 text-center text-xs">
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-2.5">
                        <div className="text-[10px] uppercase text-emerald-300">TP</div>
                        <div className="mt-1 font-mono text-lg font-bold text-white">
                            {cm.true_positives}
                        </div>
                    </div>
                    <div className="rounded-xl border border-red-500/30 bg-red-950/20 p-2.5">
                        <div className="text-[10px] uppercase text-red-300">FP</div>
                        <div className="mt-1 font-mono text-lg font-bold text-white">
                            {cm.false_positives}
                        </div>
                    </div>
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-2.5">
                        <div className="text-[10px] uppercase text-emerald-300">TN</div>
                        <div className="mt-1 font-mono text-lg font-bold text-white">
                            {cm.true_negatives}
                        </div>
                    </div>
                    <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-2.5">
                        <div className="text-[10px] uppercase text-amber-300">FN</div>
                        <div className="mt-1 font-mono text-lg font-bold text-white">
                            {cm.false_negatives}
                        </div>
                    </div>
                </div>
            </div>

            {report.misclassified_cases.length > 0 && (
                <div className="space-y-3 rounded-2xl border border-red-500/40 bg-red-950/20 p-5">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-red-300">
                        Misclassified Edge Cases Requiring Rule Tuning ({report.misclassified_count})
                    </h3>
                    <div className="space-y-2.5">
                        {report.misclassified_cases.map((item) => (
                            <div
                                key={item.case_id}
                                className="rounded-xl border border-red-500/30 bg-slate-950/85 p-3.5 text-xs"
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono font-bold text-white">
                                        {item.case_id} • {item.category}
                                    </span>
                                    <div className="flex items-center gap-2">
                                        <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono font-bold text-red-300">
                                            {item.outcome === "FP"
                                                ? "False Positive"
                                                : "False Negative"}
                                        </span>
                                        <span className="font-mono text-slate-300">
                                            Score: {item.risk_score}/100 (Expected:{" "}
                                            {item.expected_is_scam ? "Scam" : "Benign"})
                                        </span>
                                    </div>
                                </div>
                                <p className="mt-1.5 text-slate-300">
                                    “{item.transcript}”
                                </p>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            <form
                onSubmit={handleAddCustomCase}
                className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                    Add Custom Regression Test Case
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <input
                        type="text"
                        value={newTranscript}
                        onChange={(e) => setNewTranscript(e.target.value)}
                        placeholder="Paste sample call or SMS script to test..."
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white sm:col-span-2"
                    />
                    <select
                        value={newExpectedScam ? "scam" : "benign"}
                        onChange={(e) => setNewExpectedScam(e.target.value === "scam")}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    >
                        <option value="scam">Ground Truth: Scam</option>
                        <option value="benign">Ground Truth: Benign</option>
                    </select>
                    <button
                        type="submit"
                        className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
                    >
                        + Add & Re-Run Suite
                    </button>
                </div>
            </form>

            <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
                <table className="w-full border-collapse text-left text-xs">
                    <thead>
                        <tr className="border-b border-slate-800 bg-slate-950/80 text-[11px] uppercase text-slate-400">
                            <th className="p-3">Case</th>
                            <th className="p-3">Expected</th>
                            <th className="p-3">Score</th>
                            <th className="p-3">Result</th>
                            <th className="p-3">Latency</th>
                            <th className="p-3">Transcript</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                        {report.results.map((row) => {
                            const isPass = row.outcome === "TP" || row.outcome === "TN";
                            return (
                                <tr key={row.case_id} className="hover:bg-slate-950/50">
                                    <td className="p-3 font-mono font-bold text-slate-200">
                                        {row.case_id}
                                    </td>
                                    <td className="p-3">
                                        {row.expected_is_scam ? "Scam" : "Benign"}
                                    </td>
                                    <td className="p-3 font-mono font-bold text-white">
                                        {row.risk_score}
                                    </td>
                                    <td className="p-3">
                                        <span
                                            className={`rounded px-2 py-0.5 font-mono font-bold ${isPass
                                                    ? "bg-emerald-500/20 text-emerald-300"
                                                    : "bg-red-500/20 text-red-300"
                                                }`}
                                        >
                                            {row.outcome}
                                        </span>
                                    </td>
                                    <td className="p-3 font-mono text-slate-400">
                                        {row.latency_ms} ms
                                    </td>
                                    <td className="max-w-md truncate p-3 text-slate-300">
                                        {row.transcript}
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>

            {/* Precision / Recall Comparison Chart & >2% False-Positive Regression Alert */}
            {report && (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-cyan-500/20 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase text-cyan-300">
                                Regression Guardrail
                            </span>
                            <h3 className="mt-1 text-base font-bold text-white">
                                Precision / Recall Comparison &amp; False-Positive Regression
                            </h3>
                        </div>

                        {(() => {
                            const fp = report.confusion_matrix?.false_positives ?? 0;
                            const tn = report.confusion_matrix?.true_negatives ?? 0;
                            const fpRate = fp / Math.max(1, fp + tn);
                            const isRegressed = fpRate - 0.02 > 0.02;
                            return (
                                <span
                                    className={`rounded-full px-3 py-1 font-mono text-xs font-bold ${
                                        isRegressed
                                            ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                                            : "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                                    }`}
                                >
                                    {isRegressed
                                        ? `⚠ FP REGRESSION (>2% increase): ${(fpRate * 100).toFixed(1)}%`
                                        : `✓ FP Rate Within Guardrail (${(fpRate * 100).toFixed(1)}%)`}
                                </span>
                            );
                        })()}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-mono">
                        <div className="space-y-1.5">
                            <div className="flex justify-between text-slate-300">
                                <span>Precision</span>
                                <strong>{Math.round((report.metrics?.precision ?? 0) * 100)}%</strong>
                            </div>
                            <div className="h-2.5 w-full rounded-full bg-slate-800 overflow-hidden">
                                <div
                                    className="h-full bg-cyan-500"
                                    style={{ width: `${Math.round((report.metrics?.precision ?? 0) * 100)}%` }}
                                />
                            </div>
                        </div>

                        <div className="space-y-1.5">
                            <div className="flex justify-between text-slate-300">
                                <span>Recall</span>
                                <strong>{Math.round((report.metrics?.recall ?? 0) * 100)}%</strong>
                            </div>
                            <div className="h-2.5 w-full rounded-full bg-slate-800 overflow-hidden">
                                <div
                                    className="h-full bg-emerald-500"
                                    style={{ width: `${Math.round((report.metrics?.recall ?? 0) * 100)}%` }}
                                />
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}