import { useState } from "react";
import {
    SAMPLE_UPI_PAYLOADS,
    inspectUpiPayloadLocally,
} from "../upiRiskRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const BAND_STYLES = {
    critical: {
        badge: "bg-red-500/15 text-red-300 border-red-500/40",
        bar: "bg-red-500",
        banner: "border-red-500/40 bg-red-950/30 text-red-200",
    },
    high: {
        badge: "bg-orange-500/15 text-orange-300 border-orange-500/40",
        bar: "bg-orange-500",
        banner: "border-orange-500/40 bg-orange-950/30 text-orange-200",
    },
    medium: {
        badge: "bg-amber-500/15 text-amber-300 border-amber-500/40",
        bar: "bg-amber-400",
        banner: "border-amber-500/40 bg-amber-950/30 text-amber-200",
    },
    low: {
        badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
        bar: "bg-emerald-500",
        banner: "border-emerald-500/40 bg-emerald-950/30 text-emerald-200",
    },
};

export default function UpiPayloadInspector() {
    const [payload, setPayload] = useState(SAMPLE_UPI_PAYLOADS[0].payload);
    const [result, setResult] = useState(() =>
        inspectUpiPayloadLocally(SAMPLE_UPI_PAYLOADS[0].payload)
    );
    const [sourceMode, setSourceMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    async function handleInspect(e) {
        e?.preventDefault();
        setError("");
        const trimmed = payload.trim();
        if (!trimmed) {
            setError("Paste a UPI link, VPA handle, or decoded QR string first.");
            return;
        }

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/upi/inspect`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ payload: trimmed }),
                });
                if (!res.ok) {
                    throw new Error(`Backend returned ${res.status}`);
                }
                const data = await res.json();
                setResult(data);
                setSourceMode("backend");
                setLoading(false);
                return;
            } catch {
                setSourceMode("local");
            }
            setLoading(false);
        }

        try {
            const localResult = inspectUpiPayloadLocally(trimmed);
            setResult(localResult);
            setSourceMode("local");
        } catch (err) {
            setError(err.message || "Unable to parse UPI payload.");
        }
    }

    function applySample(samplePayload) {
        setPayload(samplePayload);
        setError("");
        setResult(inspectUpiPayloadLocally(samplePayload));
        setSourceMode("local");
    }

    const band = result?.risk_band || "low";
    const theme = BAND_STYLES[band] || BAND_STYLES.low;

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        UPI & QR Payload Inspector
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Unpack payment links, VPA handles, and decoded QR strings before entering your UPI PIN.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Engine: {sourceMode === "backend" ? "FastAPI Live" : "Client Rule Engine"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_UPI_PAYLOADS.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample.payload)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form onSubmit={handleInspect} className="space-y-3">
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                    UPI Deep Link / VPA / QR Text
                </label>
                <textarea
                    rows={3}
                    value={payload}
                    onChange={(e) => setPayload(e.target.value)}
                    placeholder="upi://pay?pa=example@okicici&pn=Merchant&am=500&tn=Payment"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3.5 font-mono text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                />
                {error && <p className="text-sm text-red-400">{error}</p>}
                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting..." : "Inspect Payload"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <span className="text-xs uppercase tracking-wider text-slate-400">
                                Intervention Risk Score
                            </span>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-lg font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 text-xs font-semibold uppercase ${theme.badge}`}
                                >
                                    {result.risk_band} risk
                                </span>
                            </div>
                        </div>
                        <div className="w-full max-w-xs">
                            <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                                <div
                                    className={`h-full transition-all duration-300 ${theme.bar}`}
                                    style={{ width: `${result.risk_score}%` }}
                                />
                            </div>
                        </div>
                    </div>

                    <div className={`rounded-xl border p-4 text-sm font-medium ${theme.banner}`}>
                        {result.recommendation}
                    </div>

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Decoded URI Parameters
                        </h3>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
                            {Object.entries(result.parsed_fields).map(([key, val]) => (
                                <div
                                    key={key}
                                    className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                                >
                                    <div className="text-[11px] uppercase tracking-wider text-slate-500">
                                        {key.replace(/_/g, " ")}
                                    </div>
                                    <div className="mt-1 truncate font-mono text-sm text-slate-200">
                                        {val || "—"}
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Detected Risk Signals ({result.flags.length})
                        </h3>
                        {result.flags.length === 0 ? (
                            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm text-slate-400">
                                No suspicious URI parameters detected.
                            </p>
                        ) : (
                            <ul className="space-y-2.5">
                                {result.flags.map((flag) => (
                                    <li
                                        key={flag.code}
                                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                    >
                                        <div className="flex items-center justify-between gap-2">
                                            <span className="font-semibold text-slate-100">
                                                {flag.title}
                                            </span>
                                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                                {flag.severity}
                                            </span>
                                        </div>
                                        <p className="mt-1 text-xs text-slate-400">{flag.detail}</p>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                </div>
            )}
        </section>
    );
}