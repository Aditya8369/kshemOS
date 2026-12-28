import { useState } from "react";
import {
    SAMPLE_EMAIL_HEADERS,
    analyzeEmailHeadersLocally,
} from "../emailHeaderRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function EmailHeaderAnalyzer() {
    const initial = SAMPLE_EMAIL_HEADERS[0].raw_headers;
    const [rawHeaders, setRawHeaders] = useState(initial);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        analyzeEmailHeadersLocally(initial)
    );

    function applySample(sample) {
        setRawHeaders(sample.raw_headers);
        setError("");
        setResult(analyzeEmailHeadersLocally(sample.raw_headers));
        setEngineMode("local");
    }

    async function handleFileUpload(e) {
        const file = e.target.files?.[0];
        if (!file) return;
        const text = await file.text();
        setRawHeaders(text);
        setError("");
    }

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/email-forensics/analyze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ raw_headers: rawHeaders }),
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
            setResult(analyzeEmailHeadersLocally(rawHeaders));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Header parsing failed.");
        }
    }

    const score = result?.impersonation_score ?? 0;
    const badgeClass =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 30
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        SPF / DKIM / DMARC Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Email Header & Spoofed Domain Analyzer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Inspect raw RFC-5322 headers or .eml files to extract Received relay hops, catch From vs. Reply-To mismatches, and score spoofing risk.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Parser: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
                {SAMPLE_EMAIL_HEADERS.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
                <label className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:border-cyan-500">
                    Upload .eml / .txt
                    <input
                        type="file"
                        accept=".eml,.txt,.msg"
                        onChange={handleFileUpload}
                        className="hidden"
                    />
                </label>
            </div>

            <form
                onSubmit={handleAnalyze}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Raw Email Headers (.eml)
                    </label>
                    <textarea
                        rows={7}
                        value={rawHeaders}
                        onChange={(e) => setRawHeaders(e.target.value)}
                        placeholder="Paste raw email headers starting with From:, Received:, Authentication-Results:..."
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
                        {loading ? "Parsing Headers..." : "Analyze Headers"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Impersonation Risk Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.impersonation_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>

                        <div className="flex gap-2">
                            {["spf", "dkim", "dmarc"].map((proto) => {
                                const st = result.auth_results[proto];
                                const isPass = st === "pass";
                                const isFail = ["fail", "softfail", "permerror"].includes(st);
                                return (
                                    <div
                                        key={proto}
                                        className={`rounded-lg border px-3 py-1.5 text-center font-mono text-xs font-bold uppercase ${isPass
                                                ? "border-emerald-500/40 bg-emerald-950/30 text-emerald-300"
                                                : isFail
                                                    ? "border-red-500/40 bg-red-950/30 text-red-300"
                                                    : "border-slate-700 bg-slate-950 text-slate-400"
                                            }`}
                                    >
                                        {proto}: {st}
                                    </div>
                                );
                            })}
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">From Domain</div>
                            <div className="mt-1 font-mono font-bold text-white">
                                {result.summary.from_domain || "Missing"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">Reply-To Domain</div>
                            <div className="mt-1 font-mono font-bold text-amber-300">
                                {result.summary.reply_to_domain || "Same / Omitted"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">Return-Path Domain</div>
                            <div className="mt-1 font-mono font-bold text-cyan-300">
                                {result.summary.return_path_domain || "Same / Omitted"}
                            </div>
                        </div>
                    </div>

                    {result.received_hops.length > 0 && (
                        <div className="space-y-2">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Extracted Received Hop Chain ({result.received_hops.length})
                            </h3>
                            <ol className="space-y-2">
                                {result.received_hops.map((hop) => (
                                    <li
                                        key={hop.hop_index}
                                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-3 font-mono text-xs text-slate-300"
                                    >
                                        <span className="font-bold text-cyan-300">Hop {hop.hop_index}:</span>{" "}
                                        {hop.from_host} → {hop.by_host}{" "}
                                        {hop.source_ips.length > 0 && (
                                            <span className="text-amber-300">
                                                [{hop.source_ips.join(", ")}]
                                            </span>
                                        )}
                                    </li>
                                ))}
                            </ol>
                        </div>
                    )}

                    {result.flags.length > 0 && (
                        <ul className="space-y-2.5">
                            {result.flags.map((flag) => (
                                <li
                                    key={flag.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-white">{flag.title}</span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {flag.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-slate-400">{flag.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}