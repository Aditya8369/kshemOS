import { useState } from "react";
import {
    SAMPLE_MMI_CODES,
    analyzeMmiCodeLocally,
} from "../mmiCodeRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function SimForwardingGuard() {
    const initial = SAMPLE_MMI_CODES[0];
    const [codeInput, setCodeInput] = useState(initial.code);
    const [carrier, setCarrier] = useState(initial.carrier);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [checkedSteps, setCheckedSteps] = useState({});
    const [result, setResult] = useState(() =>
        analyzeMmiCodeLocally(initial.code, initial.carrier)
    );

    function applySample(sample) {
        setCodeInput(sample.code);
        setCarrier(sample.carrier);
        setError("");
        setResult(analyzeMmiCodeLocally(sample.code, sample.carrier));
        setEngineMode("local");
    }

    async function handleInspect(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/sim-guard/analyze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ code: codeInput, carrier }),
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
            setResult(analyzeMmiCodeLocally(codeInput, carrier));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Unable to decode dialer string.");
        }
    }

    const level = result?.risk_level || "low";
    const badgeClass =
        level === "critical"
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : level === "high"
                ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
                : level === "medium"
                    ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                    : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        USSD / MMI Forwarding Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        SIM-Swap & Call-Forwarding Hijack Diagnostic
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Inspect suspicious dialer strings (*21*, **67*, *401*) before dialing, see exact OTP-diversion side effects, and get carrier-safe cancellation codes.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Decoder: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_MMI_CODES.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleInspect}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div className="sm:col-span-2">
                        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Suspicious USSD / MMI Dialer String
                        </label>
                        <input
                            type="text"
                            value={codeInput}
                            onChange={(e) => setCodeInput(e.target.value)}
                            placeholder="e.g. *401*9820441190# or **21*9876543210#"
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 font-mono text-sm text-white placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Mobile Carrier
                        </label>
                        <select
                            value={carrier}
                            onChange={(e) => setCarrier(e.target.value)}
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white"
                        >
                            <option value="generic">GSM (Airtel / Vi / BSNL)</option>
                            <option value="jio">Reliance Jio</option>
                        </select>
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Decoding..." : "Decode Dialer Code"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Hijack Risk Assessment ({result.normalized_code})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.risk_level}
                                </span>
                            </div>
                        </div>

                        <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/25 px-4 py-2.5 text-right">
                            <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-300">
                                Safe Cancellation Code
                            </div>
                            <div className="font-mono text-lg font-extrabold text-white">
                                {result.recommended_cancel_code}
                            </div>
                        </div>
                    </div>

                    <div className="space-y-2 rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm">
                        <div className="font-bold text-white">{result.action_summary}</div>
                        <p className="text-xs text-slate-300">{result.side_effect}</p>
                        {result.extracted_target_number && (
                            <div className="pt-1 font-mono text-xs text-red-300">
                                Target Attacker Number: {result.extracted_target_number}
                            </div>
                        )}
                    </div>

                    <div className="space-y-2.5 rounded-xl border border-cyan-500/30 bg-cyan-950/15 p-4">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                            Hijack-Prevention & Recovery Checklist
                        </h3>
                        <div className="space-y-2">
                            {result.checklist.map((step, idx) => (
                                <label
                                    key={idx}
                                    className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/75 p-2.5 text-xs text-slate-200"
                                >
                                    <input
                                        type="checkbox"
                                        checked={Boolean(checkedSteps[idx])}
                                        onChange={() =>
                                            setCheckedSteps((prev) => ({
                                                ...prev,
                                                [idx]: !prev[idx],
                                            }))
                                        }
                                        className="mt-0.5 h-4 w-4 accent-cyan-400"
                                    />
                                    <span>{step}</span>
                                </label>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}