import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const SEBI_PATTERNS = [
    { category: "Research Analyst (RA)", regex: /^INH\d{9}$/i },
    { category: "Investment Adviser (IA)", regex: /^INA\d{9}$/i },
    { category: "Stock Broker (SB)", regex: /^INZ\d{9}$/i },
    { category: "Portfolio Manager (PMS)", regex: /^INP\d{9}$/i },
];

const GUARANTEED_KEYWORDS = [
    "guaranteed return",
    "100% profit",
    "assured profit",
    "daily profit",
    "double your money",
    "no loss",
    "risk-free",
    "fixed return",
    "sure shot call",
];

const BLOCK_TRADE_KEYWORDS = [
    "institutional block trade",
    "block deal",
    "qib quota",
    "pre-ipo allotment",
    "vip trading group",
    "fii desk",
    "upper circuit lock",
    "exclusive ipo quota",
    "whatsapp trading group",
    "assistant will guide",
];

const CLONED_APP_CUES = [
    "download apk",
    "install from link",
    "transfer to current account",
    "third party bank account",
    "personal upi",
    "withdraw tax first",
    "account frozen",
    "vip upgrade deposit",
];

const LOCAL_LINKS = {
    scores_portal: "https://scores.sebi.gov.in",
    intermediary_check:
        "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&intmId=14",
    cybercrime_portal: "https://cybercrime.gov.in",
    helpline: "1930",
    checklist: [
        "Verify the claimed INH / INA / INZ registration ID directly on SEBI's official intermediary directory.",
        "Genuine SEBI-registered brokers never run WhatsApp/Telegram 'VIP institutional block-trade' groups.",
        "Never install trading apps from direct .apk links or transfer funds into third-party bank accounts.",
        "Report impersonation, fake certificates, and cloned apps on SEBI SCORES (scores.sebi.gov.in) and dial 1930.",
    ],
};

const SAMPLE_CASES = [
    {
        label: "VIP Block-Trade Group + Cloned APK",
        group_name: "Institutional FII Alpha Club #42",
        claimed_entity: "Apex Capital Research (Fake)",
        sebi_reg_id: "INH-2026-VIP-99",
        app_or_site_url: "https://apex-vip-trades.xyz/download-apk",
        promised_monthly_return_pct: 45,
        chat_or_cert_text:
            "Welcome to our VIP trading group! Our assistant will guide you into today's institutional block trade with QIB quota and guaranteed return of 45% monthly. Download apk and transfer to current account to activate upper circuit lock allocation.",
    },
    {
        label: "Valid Format RA Syntax Check",
        group_name: "Public Market Research Notes",
        claimed_entity: "Registered Research Desk",
        sebi_reg_id: "INH000001234",
        app_or_site_url: "https://www.sebi.gov.in",
        promised_monthly_return_pct: 0,
        chat_or_cert_text:
            "Quarterly equity research report with standard market-risk disclosures. No guaranteed returns.",
    },
];

function inspectLocally(input) {
    const regId = String(input.sebi_reg_id || "").trim().toUpperCase();
    const matchedCat = SEBI_PATTERNS.find((p) => p.regex.test(regId));
    const lower = `${input.group_name} ${input.claimed_entity} ${input.chat_or_cert_text}`.toLowerCase();
    const urlLower = String(input.app_or_site_url || "").toLowerCase();

    let score = 0;
    const flags = [];

    if (!regId) {
        score += 20;
        flags.push({
            code: "MISSING_SEBI_REG_ID",
            severity: "high",
            title: "Missing SEBI Registration Number (INH / INA / INZ)",
            detail: "Unregistered groups offering stock tips or block trades violate SEBI rules.",
        });
    } else if (!matchedCat) {
        score += 32;
        flags.push({
            code: "INVALID_SEBI_REG_FORMAT",
            severity: "critical",
            title: `Malformed / Fake SEBI Registration ID (${regId})`,
            detail: "Expected 12-character syntax such as INH000001234, INA000005678, or INZ000001234.",
        });
    }

    if (
        urlLower.endsWith(".apk") ||
        urlLower.includes("download-apk") ||
        /\.(xyz|top|vip|club|shop|site|online|click|icu|live)\b/.test(urlLower)
    ) {
        score += 30;
        flags.push({
            code: "CLONED_OR_SIDELOAD_APP_URL",
            severity: "critical",
            title: "Suspicious / Cloned Trading App Link",
            detail: "Direct APK link or high-risk disposable TLD detected.",
        });
    }

    const guaranteedHits = GUARANTEED_KEYWORDS.filter((kw) => lower.includes(kw));
    if (guaranteedHits.length > 0) {
        score += Math.min(35, 18 + guaranteedHits.length * 6);
        flags.push({
            code: "GUARANTEED_RETURN_LURE",
            severity: "critical",
            title: "Illegal 'Guaranteed / Assured Return' Promise",
            detail: `Matched cues: ${guaranteedHits.join(", ")}.`,
        });
    }

    const blockHits = BLOCK_TRADE_KEYWORDS.filter((kw) => lower.includes(kw));
    if (blockHits.length > 0) {
        score += Math.min(35, 16 + blockHits.length * 6);
        flags.push({
            code: "VIP_BLOCK_TRADE_LURE",
            severity: "critical",
            title: "Fake 'VIP Group / Institutional Block-Trade' Lure",
            detail: `Matched cues: ${blockHits.join(", ")}.`,
        });
    }

    const paymentHits = CLONED_APP_CUES.filter((kw) => lower.includes(kw));
    if (paymentHits.length > 0) {
        score += Math.min(35, 18 + paymentHits.length * 7);
        flags.push({
            code: "OFF_PLATFORM_DEPOSIT_OR_LOCK",
            severity: "critical",
            title: "Off-Platform Deposit / Withdrawal-Tax Trap",
            detail: `Matched cues: ${paymentHits.join(", ")}.`,
        });
    }

    if (Number(input.promised_monthly_return_pct) >= 15) {
        score += 26;
        flags.push({
            code: "UNREALISTIC_MONTHLY_ROI",
            severity: "high",
            title: `Unrealistic Promised Monthly Return (${input.promised_monthly_return_pct}%)`,
            detail: "Consistent double-digit monthly returns indicate a simulated-profit scam.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        group_name: input.group_name || "Unspecified Group",
        claimed_entity: input.claimed_entity || "Unspecified Entity",
        registration_check: {
            provided: Boolean(regId),
            reg_id: regId || null,
            category: matchedCat ? matchedCat.category : regId ? "Unrecognized / Malformed" : null,
            format_valid: Boolean(matchedCat),
        },
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "low",
        verdict:
            clamped >= 65
                ? "likely_sebi_impersonation_scam"
                : clamped >= 35
                    ? "unverified_high_caution"
                    : "baseline_format_checked",
        recommendation:
            clamped >= 65
                ? "DO NOT DEPOSIT FUNDS OR INSTALL THIS APP. Report on SEBI SCORES (scores.sebi.gov.in) and dial 1930."
                : "Cross-verify the intermediary directly on sebi.gov.in before transferring funds.",
        flags,
        reporting_links: LOCAL_LINKS,
    };
}

export default function SebiImpersonationRadarView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => inspectLocally(SAMPLE_CASES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(inspectLocally(sample));
        setEngineMode("local");
    }

    async function handleInspect(e) {
        e.preventDefault();
        setError("");

        const payload = {
            ...form,
            promised_monthly_return_pct: Number(form.promised_monthly_return_pct) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/sebi-radar/inspect`, {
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

        setResult(inspectLocally(payload));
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
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        SEBI SCORES & VIP Trading Group Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        SEBI Impersonation Radar
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate SEBI RA/IA/Broker registration IDs (INH/INA/INZ), inspect cloned brokerage app links, and flag guaranteed-return or institutional block-trade lures.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Radar: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_CASES.map((s) => (
                    <button
                        key={s.label}
                        type="button"
                        onClick={() => applySample(s)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {s.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleInspect}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            WhatsApp / Telegram Group Name
                        </label>
                        <input
                            type="text"
                            value={form.group_name}
                            onChange={(e) => updateField("group_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Entity / Broker
                        </label>
                        <input
                            type="text"
                            value={form.claimed_entity}
                            onChange={(e) => updateField("claimed_entity", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            SEBI Registration ID (INH / INA / INZ)
                        </label>
                        <input
                            type="text"
                            value={form.sebi_reg_id}
                            onChange={(e) => updateField("sebi_reg_id", e.target.value.toUpperCase())}
                            placeholder="e.g. INH000001234"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Trading App / Certificate Download URL
                        </label>
                        <input
                            type="text"
                            value={form.app_or_site_url}
                            onChange={(e) => updateField("app_or_site_url", e.target.value)}
                            placeholder="https://... or direct .apk link"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Promised Monthly Return (%)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={1000}
                            value={form.promised_monthly_return_pct}
                            onChange={(e) => updateField("promised_monthly_return_pct", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Group Chat / Screenshot OCR Text
                    </label>
                    <textarea
                        rows={4}
                        value={form.chat_or_cert_text}
                        onChange={(e) => updateField("chat_or_cert_text", e.target.value)}
                        placeholder="Paste messages about VIP block trades, QIB quotas, assured returns, or deposit demands..."
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting..." : "Inspect Group & Certificate"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Impersonation Risk Score ({result.claimed_entity})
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
                        <div className="text-right font-mono text-xs">
                            SEBI ID:{" "}
                            <strong
                                className={
                                    result.registration_check.format_valid
                                        ? "text-emerald-400"
                                        : "text-red-400"
                                }
                            >
                                {result.registration_check.reg_id || "MISSING"} (
                                {result.registration_check.format_valid ? "FORMAT OK" : "INVALID"})
                            </strong>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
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

                    <div className="space-y-3 rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold uppercase tracking-wider text-emerald-300">
                                Official SEBI Verification & SCORES Reporting
                            </span>
                            <div className="flex flex-wrap gap-2">
                                <a
                                    href={result.reporting_links.scores_portal}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400"
                                >
                                    Open SEBI SCORES
                                </a>
                                <a
                                    href={result.reporting_links.intermediary_check}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="rounded-lg border border-emerald-500/40 bg-slate-950 px-3 py-1.5 font-semibold text-emerald-200 hover:border-emerald-400"
                                >
                                    Verify Intermediary ID
                                </a>
                            </div>
                        </div>
                        <ul className="list-disc space-y-1 pl-4 text-slate-200">
                            {result.reporting_links.checklist.map((item, idx) => (
                                <li key={idx}>{item}</li>
                            ))}
                        </ul>
                    </div>
                </div>
            )}
        </section>
    );
}