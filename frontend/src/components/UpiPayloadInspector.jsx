import { useState } from "react";
import {
    SAMPLE_UPI_PAYLOADS,
    inspectUpiPayloadLocally,
} from "../upiUriRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function UpiPayloadInspector() {
    const initialPayload = SAMPLE_UPI_PAYLOADS[0].payload;
    const [payloadInput, setPayloadInput] = useState(initialPayload);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        inspectUpiPayloadLocally(initialPayload)
    );

    function applySample(sample) {
        setPayloadInput(sample.payload);
        setError("");
        setResult(inspectUpiPayloadLocally(sample.payload));
        setEngineMode("local");
    }

    async function handleInspect(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/upi/inspect-intent`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ payload: payloadInput }),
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
            setResult(inspectUpiPayloadLocally(payloadInput));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Unable to inspect UPI payload.");
        }
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Zero-Payment Static Parser
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        UPI Collect & QR Code Payload Inspector
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Safely decode upi://pay URIs or VPA handles to verify payee name, pre-filled amounts, merchant category codes, and refund/collect lures without initiating any payment.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Parser: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_UPI_PAYLOADS.map((sample) => (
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
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Raw UPI URI / Decoded QR String / VPA Handle
                    </label>
                    <textarea
                        rows={3}
                        value={payloadInput}
                        onChange={(e) => setPayloadInput(e.target.value)}
                        placeholder="upi://pay?pa=example@okicici&pn=Payee&am=5000&cu=INR&tn=Note"
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting Payload..." : "Inspect UPI Payload"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                UPI Payload Risk Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                        <span className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 font-mono text-xs text-slate-300">
                            Action: upi://{result.action_type}
                        </span>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Payee VPA (pa)
                            </div>
                            <div className="mt-1 break-all font-mono font-bold text-cyan-300">
                                {result.fields.pa || "Missing"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Payee Name (pn)
                            </div>
                            <div className="mt-1 font-semibold text-white">
                                {result.fields.pn}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Pre-Filled Amount (am)
                            </div>
                            <div className="mt-1 font-mono text-sm font-bold text-amber-300">
                                {result.fields.am !== null
                                    ? `${result.fields.cu} ${result.fields.am.toLocaleString("en-IN")}`
                                    : "User-Entered (Open)"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs sm:col-span-2">
                            <div className="text-[10px] uppercase text-slate-500">
                                Transaction Note (tn)
                            </div>
                            <div className="mt-1 text-slate-200">{result.fields.tn}</div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Merchant Category (mc)
                            </div>
                            <div className="mt-1 font-mono font-bold text-white">
                                {result.fields.mc}
                            </div>
                            <div className="mt-0.5 text-[11px] text-slate-400">
                                {result.fields.mcc_description}
                            </div>
                        </div>
                    </div>

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Detected Risk Flags ({result.flags.length})
                        </h3>
                        {result.flags.length === 0 ? (
                            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm text-slate-400">
                                No suspicious VPA keywords, collect-lure notes, or unverified high-amount pre-fills detected.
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

                    {/* Red Warning Banner for Locked Amount or Personal Phone VPA */}
                    {(result.is_amount_locked ||
                        (result.fields?.am && Number(result.fields.am) > 0) ||
                        result.is_personal_phone_vpa ||
                        /^[6-9]\d{9}@/.test(String(result.fields?.pa || ""))) && (
                        <div className="rounded-xl border-2 border-red-500/60 bg-red-950/40 p-4 text-xs text-red-200 space-y-1">
                            <div className="font-bold uppercase tracking-wider text-red-300">
                                ⚠ HIGH-RISK INTENT PARAMETER ALERT
                            </div>
                            {(result.is_amount_locked || (result.fields?.am && Number(result.fields.am) > 0)) && (
                                <p>
                                    <strong>Locked Pre-Filled Amount (am=₹{result.fields.am}):</strong> Approving this QR/deep-link will immediately debit ₹{result.fields.am} from your account.
                                </p>
                            )}
                            {(result.is_personal_phone_vpa || /^[6-9]\d{9}@/.test(String(result.fields?.pa || ""))) && (
                                <p>
                                    <strong>Personal Phone VPA Detected ({result.fields?.pa}):</strong> Funds are routed to an unverified personal mobile number rather than a registered merchant.
                                </p>
                            )}
                        </div>
                    )}

                    {/* Live UPI Intent Parameter Breakdown Table */}
                    <div className="overflow-x-auto rounded-xl border border-slate-800">
                        <table className="w-full border-collapse text-left text-xs">
                            <thead>
                                <tr className="border-b border-slate-800 bg-slate-950 text-[11px] uppercase text-slate-400">
                                    <th className="p-2.5">Param</th>
                                    <th className="p-2.5">Meaning</th>
                                    <th className="p-2.5">Extracted Value</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/80 bg-slate-950/60 font-mono">
                                {[
                                    ["pa", "Payee VPA Address", result.fields?.pa || "—"],
                                    ["pn", "Payee Name", result.fields?.pn || "Not Provided"],
                                    ["am", "Locked Amount", result.fields?.am ? `₹${result.fields.am}` : "Unlocked"],
                                    ["cu", "Currency", result.fields?.cu || "INR"],
                                    ["tn", "Transaction Note", result.fields?.tn || "None"],
                                    ["mode", "Initiation Mode", result.fields?.mode || "Default"],
                                ].map(([k, label, val]) => (
                                    <tr key={k}>
                                        <td className="p-2.5 font-bold text-cyan-300">{k}</td>
                                        <td className="p-2.5 font-sans text-slate-400">{label}</td>
                                        <td className="p-2.5 text-white">{val}</td>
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