import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const PERSONAL_HANDLES = new Set([
    "ybl",
    "okicici",
    "okhdfcbank",
    "oksbi",
    "okaxis",
    "paytm",
    "ibl",
    "axl",
    "fbl",
    "upi",
    "apl",
]);

const SAMPLE_FUNNEL = {
    app_name: "RoyalWin Color Prediction (Wingo)",
    rotation_interval_hours: 3,
    raw_funnel_text:
        "Join our Telegram prediction VIP group https://t.me/royalwin_vip_signals for sure shot period calls and agent salary!\n" +
        "Download latest app: http://royalwin-vip-pay.xyz/royalwin_v7.apk\n" +
        "Fresh deposit VPAs (rotating every 3 hrs): rw.pay01@ybl, fastcash.desk99@okicici, wingo.pool42@paytm",
};

function downloadFile(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function analyzeLocally(input) {
    const text = String(input.raw_funnel_text || "");
    const lower = text.toLowerCase();
    const rotHrs = Number(input.rotation_interval_hours) || 4;

    const vpaSet = new Set();
    for (const m of text.matchAll(/\b[a-zA-Z0-9._-]{2,256}@([a-zA-Z][a-zA-Z0-9.-]{1,64})\b/g)) {
        const handle = m[1].toLowerCase();
        if (!handle.includes(".") && !/gmail|yahoo|outlook|hotmail/.test(handle)) {
            vpaSet.add(m[0].toLowerCase());
        }
    }
    const vpas = [...vpaSet].sort();
    const personalVpas = vpas.filter((v) => PERSONAL_HANDLES.has(v.split("@")[1]));

    const channelSet = new Set();
    for (const m of text.matchAll(/(?:https?:\/\/)?(?:t\.me|telegram\.me)\/([a-zA-Z0-9_]{4,64})/gi)) {
        channelSet.add(`https://t.me/${m[1]}`);
    }
    const channels = [...channelSet].sort();

    const urlSet = new Set();
    for (const m of text.matchAll(/(?:https?:\/\/)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?::\d+)?(?:\/[^\s]*)?)/gi)) {
        if (!m[0].toLowerCase().includes("t.me/")) {
            urlSet.add(m[0]);
        }
    }
    const apkUrls = [...urlSet].map((u) => {
        const host = u.replace(/^https?:\/\//i, "").split("/")[0].toLowerCase();
        return {
            url: u,
            hostname: host,
            is_apk_sideload: /\.apk|download/i.test(u),
            has_disposable_tld: /\.(xyz|top|vip|club|shop|site|online|click|icu|live|win|bet)$/i.test(host),
        };
    });

    let score = 0;
    const flags = [];

    if (vpas.length >= 2) {
        score += Math.min(36, 18 + vpas.length * 6);
        flags.push({
            code: "ROTATING_DEPOSIT_VPAS",
            severity: "critical",
            title: `${vpas.length} Rotating Deposit Mule VPA(s) Detected`,
            detail: `Rotating VPAs (${vpas.slice(0, 4).join(", ")}) bypass UPI velocity limits.`,
        });
    }
    if (personalVpas.length > 0) {
        score += 20;
        flags.push({
            code: "PERSONAL_UPI_MULE_HANDLES",
            severity: "high",
            title: `${personalVpas.length} Personal Consumer UPI Handle(s) Collecting Bets`,
            detail: "Indicates rented or compromised mule accounts.",
        });
    }
    if (rotHrs <= 6 && vpas.length >= 2) {
        score += 18;
        flags.push({
            code: "RAPID_VPA_ROTATION_CYCLE",
            severity: "critical",
            title: `Fast VPA Rotation Cycle (~${rotHrs} hrs)`,
            detail: "Frequent collection-account churn aligns with offshore betting funnels.",
        });
    }
    if (channels.length > 0) {
        score += Math.min(24, 12 + channels.length * 4);
        flags.push({
            code: "TELEGRAM_AGENT_FUNNEL",
            severity: "high",
            title: `${channels.length} Telegram Agent / Prediction Channel(s)`,
            detail: "Coordinates prediction signals and distributes fresh mule VPAs.",
        });
    }
    if (apkUrls.some((u) => u.is_apk_sideload || u.has_disposable_tld)) {
        score += 28;
        flags.push({
            code: "OFFSTORE_APK_SIDELOADING",
            severity: "critical",
            title: "Off-Store APK Sideloading / Disposable Domain Detected",
            detail: "Distributing APKs outside official stores elevates malware and OTP-theft risk.",
        });
    }
    if (/color prediction|wingo|aviator|sure shot|agent salary|vip prediction|recharge bonus/.test(lower)) {
        score += 20;
        flags.push({
            code: "BETTING_PREDICTION_LURES",
            severity: "high",
            title: "Illegal Betting / Color-Prediction Lure Terms",
            detail: "Matches common offshore betting recruitment phrasing.",
        });
    }

    const clamped = Math.min(100, score);
    const riskBand = clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "medium";
    const reportId = `BET-LOCAL-${Date.now().toString().slice(-6)}`;

    const npciCsv = [
        "vpa,risk_band,app_name,report_ref,reason",
        ...vpas.map((v) => `${v},${riskBand.toUpperCase()},${input.app_name},${reportId},Illegal offshore betting rotating mule VPA`),
    ].join("\n");

    const ncrpSummary = [
        `1930 / NPCI BLOCKLIST SUBMISSION — REF: ${reportId}`,
        `APP: ${input.app_name}`,
        `RISK: ${clamped}/100 (${riskBand.toUpperCase()})`,
        `ROTATION: ~Every ${rotHrs} hr(s)`,
        `VPAs (${vpas.length}): ${vpas.join(", ") || "None"}`,
        `TELEGRAM (${channels.length}): ${channels.join(", ") || "None"}`,
        `APK URLs (${apkUrls.length}): ${apkUrls.map((u) => u.url).join(", ") || "None"}`,
    ].join("\n");

    return {
        report_id: reportId,
        app_name: input.app_name || "Unnamed Betting App",
        rotation_interval_hours: rotHrs,
        risk_score: clamped,
        risk_band: riskBand,
        verdict: clamped >= 65 ? "likely_illegal_betting_funnel" : "suspicious_payment_funnel",
        rotating_vpas: vpas,
        personal_vpas: personalVpas,
        telegram_channels: channels,
        apk_urls: apkUrls,
        flags,
        exports: {
            npci_vpa_csv: npciCsv,
            domains_txt: [...new Set(apkUrls.map((u) => u.hostname))].join("\n"),
            ncrp_1930_summary: ncrpSummary,
        },
    };
}

export default function BettingFunnelView() {
    const [appName, setAppName] = useState(SAMPLE_FUNNEL.app_name);
    const [rotationHours, setRotationHours] = useState(SAMPLE_FUNNEL.rotation_interval_hours);
    const [rawText, setRawText] = useState(SAMPLE_FUNNEL.raw_funnel_text);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => analyzeLocally(SAMPLE_FUNNEL));

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");
        const payload = {
            app_name: appName,
            raw_funnel_text: rawText,
            rotation_interval_hours: Number(rotationHours) || 4,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/betting-funnel/analyze`, {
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

        setResult(analyzeLocally(payload));
        setEngineMode("local");
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        1930 / NPCI Blocklist Intelligence
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Illegal Betting & Rotating Mule VPA Tracker
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Track rotating deposit VPAs, Telegram agent channels, and APK sideloading URLs; export ready-to-submit NPCI & 1930 blocklists.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Analyzer: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <form
                onSubmit={handleAnalyze}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Betting / Color-Prediction App Name
                        </label>
                        <input
                            type="text"
                            value={appName}
                            onChange={(e) => setAppName(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            VPA Rotation Cycle (Hours)
                        </label>
                        <input
                            type="number"
                            min={0.5}
                            step={0.5}
                            value={rotationHours}
                            onChange={(e) => setRotationHours(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Funnel Messages, VPAs, Telegram Links & APK URLs
                    </label>
                    <textarea
                        rows={4}
                        value={rawText}
                        onChange={(e) => setRawText(e.target.value)}
                        placeholder="Paste Telegram promos, rotating UPI VPAs, and APK download links..."
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Analyzing Funnel..." : "Analyze & Build Blocklist"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="font-mono text-xs text-cyan-300">{result.report_id}</div>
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
                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.exports.npci_vpa_csv, `${result.report_id}-npci-vpas.csv`, "text/csv")
                                }
                                className="rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                            >
                                Export NPCI CSV
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.exports.ncrp_1930_summary, `${result.report_id}-1930-blocklist.txt`, "text/plain")
                                }
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:border-cyan-400"
                            >
                                Export 1930 Summary
                            </button>
                        </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs">
                            <div className="text-[10px] font-bold uppercase text-amber-300">
                                Rotating Deposit VPAs ({result.rotating_vpas.length})
                            </div>
                            <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-slate-200">
                                {result.rotating_vpas.map((v) => (
                                    <li key={v}>{v}</li>
                                ))}
                            </ul>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs">
                            <div className="text-[10px] font-bold uppercase text-cyan-300">
                                Telegram Channels ({result.telegram_channels.length})
                            </div>
                            <ul className="mt-1.5 space-y-1 break-all font-mono text-[11px] text-slate-200">
                                {result.telegram_channels.map((c) => (
                                    <li key={c}>{c}</li>
                                ))}
                            </ul>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs">
                            <div className="text-[10px] font-bold uppercase text-red-300">
                                APK Sideload URLs ({result.apk_urls.length})
                            </div>
                            <ul className="mt-1.5 space-y-1 break-all font-mono text-[11px] text-slate-200">
                                {result.apk_urls.map((u) => (
                                    <li key={u.url}>{u.url}</li>
                                ))}
                            </ul>
                        </div>
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2">
                            {result.flags.map((f) => (
                                <li
                                    key={f.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-white">{f.title}</span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {f.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-slate-400">{f.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}

                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[11px] text-slate-200">
                        {result.exports.ncrp_1930_summary}
                    </pre>
                </div>
            )}
        </section>
    );
}