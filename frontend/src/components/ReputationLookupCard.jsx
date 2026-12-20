import { useEffect, useState } from "react";
import {
    CAMPAIGN_CATEGORIES,
    SAMPLE_REPUTATION_QUERIES,
    fetchTrendingBackend,
    listTrendingLocally,
    lookupReputationLocally,
    normalizeIdentifier,
    sha256Hex,
    submitReportLocally,
} from "../reputationHash";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const BADGE_STYLES = {
    confirmed_scam_ring: {
        label: "CONFIRMED SCAM RING",
        pill: "border-red-500/40 bg-red-500/15 text-red-300",
        score: "text-red-400",
    },
    high_risk_reported: {
        label: "HIGH RISK REPORTED",
        pill: "border-orange-500/40 bg-orange-500/15 text-orange-300",
        score: "text-orange-400",
    },
    watch_list: {
        label: "COMMUNITY WATCHLIST",
        pill: "border-amber-500/40 bg-amber-500/15 text-amber-300",
        score: "text-amber-300",
    },
    unreported: {
        label: "NO REPORTS FOUND",
        pill: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
        score: "text-emerald-400",
    },
};

export default function ReputationLookupCard() {
    const [queryInput, setQueryInput] = useState("+919820441190");
    const [reportCategory, setReportCategory] = useState("digital_arrest");
    const [record, setRecord] = useState(null);
    const [trending, setTrending] = useState([]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [reporting, setReporting] = useState(false);
    const [error, setError] = useState("");
    const [statusNote, setStatusNote] = useState("");

    useEffect(() => {
        let active = true;
        async function init() {
            const initial = await lookupReputationLocally("+919820441190");
            const topList = await listTrendingLocally(5);
            if (!active) return;
            setRecord(initial);
            setTrending(topList);
            if (API_BASE) {
                try {
                    const backendTrending = await fetchTrendingBackend(5);
                    if (active && backendTrending.length > 0) {
                        setTrending(backendTrending);
                        setEngineMode("backend");
                    }
                } catch {
                    // Keep local trending when backend is unavailable.
                }
            }
        }
        init();
        return () => {
            active = false;
        };
    }, []);

    async function handleLookup(e, overrideValue) {
        e?.preventDefault();
        setError("");
        setStatusNote("");
        const target = overrideValue ?? queryInput;

        let normalizedInfo;
        try {
            normalizedInfo = normalizeIdentifier(target);
        } catch (err) {
            setError(err.message || "Invalid phone number or VPA.");
            return;
        }

        const digest = await sha256Hex(normalizedInfo.normalized);

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(
                    `${API_BASE}/api/reputation/lookup?identifier_hash=${encodeURIComponent(digest)}`
                );
                if (res.ok) {
                    const data = await res.json();
                    setRecord({
                        ...data,
                        identifier_type: normalizedInfo.type,
                    });
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        const localData = await lookupReputationLocally(target);
        setRecord(localData);
        setEngineMode("local");
    }

    async function handleCommunityReport() {
        setError("");
        setStatusNote("");
        let normalizedInfo;
        try {
            normalizedInfo = normalizeIdentifier(queryInput);
        } catch (err) {
            setError(err.message || "Invalid identifier.");
            return;
        }

        const digest = await sha256Hex(normalizedInfo.normalized);
        setReporting(true);

        if (API_BASE) {
            try {
                const res = await fetch(`${API_BASE}/api/reputation/report`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        identifier_hash: digest,
                        identifier_type: normalizedInfo.type,
                        category: reportCategory,
                    }),
                });
                if (res.ok) {
                    const updated = await res.json();
                    setRecord(updated);
                    setEngineMode("backend");
                    setStatusNote("SHA-256 hash report recorded in live registry.");
                    try {
                        setTrending(await fetchTrendingBackend(5));
                    } catch {
                        // Trending refresh is best-effort; report already recorded.
                    }
                    setReporting(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
        }

        const updatedLocal = await submitReportLocally(queryInput, reportCategory);
        const updatedTrending = await listTrendingLocally(5);
        setRecord(updatedLocal);
        setTrending(updatedTrending);
        setEngineMode("local");
        setStatusNote("Privacy-hashed report added to local registry.");
        setReporting(false);
    }

    const badgeTheme =
        BADGE_STYLES[record?.badge || "unreported"] || BADGE_STYLES.unreported;

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Privacy-Preserving Scam Number & VPA Registry
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Identifiers are hashed locally via SHA-256 before lookup—raw phone numbers and VPAs never need to leave your browser.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Registry: {engineMode === "backend" ? "FastAPI Hash Store" : "Local SHA-256"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_REPUTATION_QUERIES.map((sample) => (
                    <button
                        key={sample.value}
                        type="button"
                        onClick={() => {
                            setQueryInput(sample.value);
                            handleLookup(null, sample.value);
                        }}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form onSubmit={handleLookup} className="flex flex-col gap-3 sm:flex-row">
                <input
                    type="text"
                    value={queryInput}
                    onChange={(e) => setQueryInput(e.target.value)}
                    placeholder="Enter phone (+9198XXXXXXXX) or UPI VPA (name@okicici)"
                    className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 font-mono text-sm text-white placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                />
                <button
                    type="submit"
                    disabled={loading}
                    className="rounded-xl bg-cyan-500 px-6 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                >
                    {loading ? "Hashing & Checking..." : "Check Reputation"}
                </button>
            </form>

            {error && <p className="text-sm text-red-400">{error}</p>}
            {statusNote && <p className="text-sm text-emerald-400">{statusNote}</p>}

            {record && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="flex items-center gap-2.5">
                                <span
                                    className={`rounded-full border px-3 py-0.5 text-xs font-bold tracking-wide ${badgeTheme.pill}`}
                                >
                                    {badgeTheme.label}
                                </span>
                                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs uppercase text-slate-300">
                                    {record.identifier_type}
                                </span>
                            </div>
                            <div className="mt-2 font-mono text-xs text-slate-400">
                                SHA-256: {record.identifier_hash}
                            </div>
                        </div>

                        <div className="text-right">
                            <div className="text-[11px] uppercase tracking-wider text-slate-400">
                                Trust Score
                            </div>
                            <div className={`text-4xl font-extrabold ${badgeTheme.score}`}>
                                {record.reputation_score}
                                <span className="text-base font-normal text-slate-500">/100</span>
                            </div>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {record.summary}
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                            <div className="text-[11px] uppercase text-slate-500">
                                Community Reports
                            </div>
                            <div className="mt-1 font-mono text-xl font-bold text-white">
                                {record.report_count}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                            <div className="text-[11px] uppercase text-slate-500">
                                Primary Campaign Vector
                            </div>
                            <div className="mt-1 font-mono text-sm font-bold uppercase text-cyan-300">
                                {record.dominant_category
                                    ? record.dominant_category.replace(/_/g, " ")
                                    : "None"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                            <div className="text-[11px] uppercase text-slate-500">
                                Last Reported (UTC)
                            </div>
                            <div className="mt-1 truncate font-mono text-xs text-slate-300">
                                {record.last_reported_at || "Never"}
                            </div>
                        </div>
                    </div>

                    {Object.keys(record.categories || {}).length > 0 && (
                        <div className="flex flex-wrap gap-2">
                            {Object.entries(record.categories).map(([cat, count]) => (
                                <span
                                    key={cat}
                                    className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 text-xs text-slate-200"
                                >
                                    <span className="font-semibold uppercase text-cyan-300">
                                        {cat.replace(/_/g, " ")}
                                    </span>
                                    : {count}
                                </span>
                            ))}
                        </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
                        <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-semibold text-slate-300">
                                Flag this identifier:
                            </span>
                            <select
                                value={reportCategory}
                                onChange={(e) => setReportCategory(e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white focus:border-cyan-500 focus:outline-none"
                            >
                                {CAMPAIGN_CATEGORIES.map((c) => (
                                    <option key={c.id} value={c.id}>
                                        {c.label}
                                    </option>
                                ))}
                            </select>
                        </div>
                        <button
                            type="button"
                            disabled={reporting}
                            onClick={handleCommunityReport}
                            className="rounded-lg bg-red-600 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-red-500 disabled:opacity-50"
                        >
                            {reporting ? "Submitting Hash..." : "Submit Community Report"}
                        </button>
                    </div>
                </div>
            )}

            {trending.length > 0 && (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5">
                    <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-400">
                        Active High-Frequency Identifiers (Privacy-Masked)
                    </h3>
                    <div className="divide-y divide-slate-800 text-xs">
                        {trending.map((item) => (
                            <div
                                key={item.identifier_hash}
                                className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                            >
                                <div className="font-mono text-slate-200">
                                    {item.masked_preview}{" "}
                                    <span className="text-slate-500">
                                        ({item.identifier_type.toUpperCase()})
                                    </span>
                                </div>
                                <div className="flex items-center gap-3">
                                    <span className="uppercase text-cyan-300">
                                        {(item.dominant_category || "general").replace(/_/g, " ")}
                                    </span>
                                    <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono font-bold text-red-300">
                                        {item.report_count} reports
                                    </span>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </section>
    );
}