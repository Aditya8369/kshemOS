import { useState } from "react";
import {
    SAMPLE_SMISHING_MESSAGES,
    analyzeSmishingLocally,
} from "../smishingRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function SmishingLinkInspector() {
    const [messageText, setMessageText] = useState(
        SAMPLE_SMISHING_MESSAGES[0].message_text
    );
    const [standaloneUrl, setStandaloneUrl] = useState("");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        analyzeSmishingLocally({
            messageText: SAMPLE_SMISHING_MESSAGES[0].message_text,
        })
    );

    function loadSample(sample) {
        setMessageText(sample.message_text);
        setStandaloneUrl("");
        setError("");
        setResult(analyzeSmishingLocally({ messageText: sample.message_text }));
        setEngineMode("local");
    }

    async function handleInspect(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/smishing/inspect`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        message_text: messageText,
                        url: standaloneUrl.trim() || null,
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
            const localRes = analyzeSmishingLocally({
                messageText,
                url: standaloneUrl,
            });
            setResult(localRes);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Unable to inspect message.");
        }
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 70
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 40
                ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
                : score >= 20
                    ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                    : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Zero-Fetch Static Sandbox
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        SMS & WhatsApp Phishing Link (“Smishing”) Inspector
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Unpack URIs, catch lookalike bank/government homoglyph domains, and block malicious .apk sideloading links without visiting the URL.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Sandbox: {engineMode === "backend" ? "FastAPI Live" : "Local Parser"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_SMISHING_MESSAGES.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => loadSample(sample)}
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
                        SMS / WhatsApp Message Body
                    </label>
                    <textarea
                        rows={3}
                        value={messageText}
                        onChange={(e) => setMessageText(e.target.value)}
                        placeholder="Paste the suspicious SMS or WhatsApp forward containing links..."
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Optional Standalone URL
                    </label>
                    <input
                        type="text"
                        value={standaloneUrl}
                        onChange={(e) => setStandaloneUrl(e.target.value)}
                        placeholder="https://sb1-kyc-update.online/verify"
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting URI..." : "Inspect Safely"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Smishing Phishing Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {result.risk_band} risk
                                </span>
                            </div>
                        </div>
                        <div className="text-right font-mono text-xs text-slate-400">
                            {result.url_count} URI(s) unpacked •{" "}
                            {result.matched_lure_keywords.length} lure trigger(s)
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    {result.inspected_urls.length > 0 && (
                        <div className="space-y-3">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Unpacked URI Breakdown ({result.inspected_urls.length})
                            </h3>
                            {result.inspected_urls.map((item, idx) => (
                                <div
                                    key={`${item.raw_url}-${idx}`}
                                    className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs"
                                >
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <span className="break-all font-mono font-bold text-cyan-300">
                                            {item.raw_url}
                                        </span>
                                        <span
                                            className={`rounded px-2 py-0.5 font-mono font-bold uppercase ${item.is_verified_official_domain
                                                    ? "bg-emerald-500/20 text-emerald-300"
                                                    : "bg-slate-800 text-slate-200"
                                                }`}
                                        >
                                            {item.is_verified_official_domain
                                                ? `Official (${item.matched_brand})`
                                                : `Risk ${item.url_risk_score}/100`}
                                        </span>
                                    </div>
                                    <div className="grid grid-cols-1 gap-2 pt-1 text-slate-400 sm:grid-cols-3">
                                        <div>
                                            Scheme:{" "}
                                            <span className="font-mono text-slate-200">
                                                {item.scheme}
                                            </span>
                                        </div>
                                        <div>
                                            Host:{" "}
                                            <span className="font-mono text-slate-200">
                                                {item.hostname}
                                            </span>
                                        </div>
                                        <div className="truncate">
                                            Path:{" "}
                                            <span className="font-mono text-slate-200">
                                                {item.path}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Detected Threats & Lures ({result.flags.length})
                        </h3>
                        {result.flags.length === 0 ? (
                            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm text-slate-400">
                                No homoglyph domains, executable sideload links, or urgency triggers detected.
                            </p>
                        ) : (
                            <ul className="space-y-2.5">
                                {result.flags.map((flag, idx) => (
                                    <li
                                        key={`${flag.code}-${idx}`}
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