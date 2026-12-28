import { useState } from "react";
import {
    PII_CATEGORIES,
    SAMPLE_SCAM_TRANSCRIPT,
    redactPiiLocally,
    restorePiiLocally,
} from "../piiRedactionRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function PrivacyRedactorView() {
    const [rawText, setRawText] = useState(SAMPLE_SCAM_TRANSCRIPT);
    const [enabledCategories, setEnabledCategories] = useState(
        PII_CATEGORIES.map((c) => c.id)
    );
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [copied, setCopied] = useState(false);
    const [result, setResult] = useState(() =>
        redactPiiLocally(SAMPLE_SCAM_TRANSCRIPT)
    );
    const [restoredPreview, setRestoredPreview] = useState("");

    function toggleCategory(catId) {
        setEnabledCategories((prev) =>
            prev.includes(catId)
                ? prev.filter((id) => id !== catId)
                : [...prev, catId]
        );
    }

    async function handleRedact(e) {
        e.preventDefault();
        setError("");
        setRestoredPreview("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/pii/redact`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        text: rawText,
                        enabled_categories: enabledCategories,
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
            setResult(redactPiiLocally(rawText, enabledCategories));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Redaction failed.");
        }
    }

    function handleRestore() {
        if (!result?.redacted_text) return;
        const restored = restorePiiLocally(result.redacted_text, result.token_map);
        setRestoredPreview(restored.restored_text);
    }

    async function handleCopyRedacted() {
        if (!result?.redacted_text) return;
        try {
            await navigator.clipboard.writeText(result.redacted_text);
            setCopied(true);
            setTimeout(() => setCopied(false), 1800);
        } catch {
            setError("Clipboard copy failed.");
        }
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Deterministic PII Masking
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Scam Script Redaction & Privacy-Safe Sharing Tool
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Detect and mask Indian Aadhaar, PAN, IFSC, mobile numbers, bank accounts, emails, and UPI VPAs using reversible placeholder tokens.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Scrubber: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <form
                onSubmit={handleRedact}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="flex flex-wrap gap-2">
                    {PII_CATEGORIES.map((cat) => {
                        const active = enabledCategories.includes(cat.id);
                        return (
                            <button
                                key={cat.id}
                                type="button"
                                onClick={() => toggleCategory(cat.id)}
                                className={`rounded-lg border px-3 py-1 text-xs font-semibold transition ${active
                                        ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-200"
                                        : "border-slate-700 bg-slate-950 text-slate-500"
                                    }`}
                            >
                                {cat.label}
                            </button>
                        );
                    })}
                </div>

                <textarea
                    rows={5}
                    value={rawText}
                    onChange={(e) => setRawText(e.target.value)}
                    placeholder="Paste scam transcript, complaint notes, or SMS logs..."
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-100"
                />

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Scrubbing PII..." : "Redact Sensitive Entities"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="text-sm font-bold text-white">
                            Redacted Output ({result.total_redactions} token(s) masked)
                        </div>
                        <div className="flex gap-2">
                            <button
                                type="button"
                                onClick={handleCopyRedacted}
                                className="rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                {copied ? "Copied!" : "Copy Safe Text"}
                            </button>
                            <button
                                type="button"
                                onClick={handleRestore}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                            >
                                Preview Reversible Restore
                            </button>
                        </div>
                    </div>

                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-emerald-300">
                        {result.redacted_text}
                    </pre>

                    <div className="flex flex-wrap gap-2">
                        {Object.entries(result.counts_by_category).map(([cat, count]) => (
                            <span
                                key={cat}
                                className="rounded bg-slate-800 px-2.5 py-1 font-mono text-[11px] text-slate-200"
                            >
                                {cat}: {count}
                            </span>
                        ))}
                    </div>

                    {restoredPreview && (
                        <div className="space-y-1.5 border-t border-slate-800 pt-3">
                            <div className="text-[11px] font-bold uppercase tracking-wider text-amber-300">
                                Restored Preview (Token Map Verified)
                            </div>
                            <pre className="whitespace-pre-wrap rounded-xl border border-amber-500/30 bg-slate-950 p-3 font-mono text-xs text-slate-200">
                                {restoredPreview}
                            </pre>
                        </div>
                    )}
                </div>
            )}
        </section>
    );
}