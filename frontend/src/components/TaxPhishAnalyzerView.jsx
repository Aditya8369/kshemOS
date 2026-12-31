import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const OFFICIAL_TAX_DOMAINS = [
    "incometax.gov.in",
    "incometaxindia.gov.in",
    "eportal.incometax.gov.in",
    "gst.gov.in",
    "services.gst.gov.in",
    "cbic.gov.in",
    "tdscpc.gov.in",
];

const LOCAL_GUIDE = {
    income_tax_portal: "https://www.incometax.gov.in",
    gst_portal: "https://www.gst.gov.in",
    phishing_report_email: "webmanager@incometax.gov.in",
    cybercrime_portal: "https://cybercrime.gov.in",
    helpline: "1930",
};

const SAMPLE_CASES = [
    {
        label: "Fake IT Refund Email (NetBanking Harvest)",
        notice_type: "income_tax_refund",
        sender_email_or_header: "refund-desk@incometax-india-refund.xyz",
        claimed_url: "http://incometax-refund-claim.xyz/verify",
        asks_netbanking_login: true,
        asks_pan_or_aadhaar_form: true,
        message_text:
            "Final reminder: Your Income Tax refund of INR 24,580 for the assessment year is approved. Link expires in 24 hours or refund will be forfeited. Submit your PAN and NetBanking password at http://incometax-refund-claim.xyz/verify to claim your refund.",
    },
    {
        label: "Official Domain Reference",
        notice_type: "income_tax_refund",
        sender_email_or_header: "donotreply@incometax.gov.in",
        claimed_url: "https://www.incometax.gov.in",
        asks_netbanking_login: false,
        asks_pan_or_aadhaar_form: false,
        message_text:
            "Your Income Tax e-Filing portal notification is available. Log in manually at https://www.incometax.gov.in to view details.",
    },
];

function analyzeLocally(input) {
    const text = String(input.message_text || "").trim();
    const lower = text.toLowerCase();
    const sender = String(input.sender_email_or_header || "").trim().toLowerCase();
    const urlStr = String(input.claimed_url || "").trim();

    let score = 0;
    const flags = [];

    const emailMatch = sender.match(/@([a-z0-9.-]+\.[a-z]{2,})/);
    const senderDomain = emailMatch ? emailMatch[1] : null;
    if (senderDomain) {
        const isOfficialSender = OFFICIAL_TAX_DOMAINS.some(
            (d) => senderDomain === d || senderDomain.endsWith(`.${d}`)
        );
        if (/gmail\.com|yahoo\.com|yahoo\.in|outlook\.com|hotmail\.com|rediffmail\.com/.test(senderDomain)) {
            score += 34;
            flags.push({
                code: "FREEMAIL_TAX_SENDER",
                severity: "critical",
                title: `Personal Freemail Posing as Tax Authority (${senderDomain})`,
                detail: "CBDT/GSTN emails originate from `.gov.in` domains rather than freemail providers.",
            });
        } else if (!isOfficialSender) {
            score += 28;
            flags.push({
                code: "UNOFFICIAL_SENDER_DOMAIN",
                severity: "high",
                title: `Unofficial Sender Domain (${senderDomain})`,
                detail: `Sender domain '${senderDomain}' does not match verified CBDT/GSTN domains.`,
            });
        }
    }

    let hasOfficialUrl = false;
    if (urlStr) {
        try {
            const parsed = new URL(urlStr.includes("://") ? urlStr : `https://${urlStr}`);
            const host = parsed.hostname.toLowerCase();
            const isOfficial = OFFICIAL_TAX_DOMAINS.some(
                (d) => host === d || host.endsWith(`.${d}`)
            );
            if (isOfficial) hasOfficialUrl = true;
            if (/incometax|income-tax|itrefund|taxrefund|cbdt|gst-refund|gstportal|gstn/.test(host) && !isOfficial) {
                score += 40;
                flags.push({
                    code: "LOOKALIKE_TAX_DOMAIN",
                    severity: "critical",
                    title: `Lookalike Income Tax / GST Domain (${host})`,
                    detail: "Spoofs official CBDT/GSTN branding without an authorized `.gov.in` domain.",
                });
            } else if (/\.(xyz|top|shop|site|online|club|click|icu|live|vip)$/.test(host)) {
                score += 26;
                flags.push({
                    code: "DISPOSABLE_TAX_TLD",
                    severity: "high",
                    title: `High-Risk Disposable TLD (${host})`,
                    detail: "Commonly used for short-lived credential-harvesting sites.",
                });
            }
            if (parsed.protocol === "http:") {
                score += 12;
                flags.push({
                    code: "INSECURE_HTTP_TAX_LINK",
                    severity: "medium",
                    title: `Unencrypted HTTP Link (${host})`,
                    detail: "Official tax and GST portals enforce HTTPS.",
                });
            }
        } catch {
            // Ignore malformed URL
        }
    }

    if (/refund approved|claim your refund|link expires in 24 hours|forfeited|final reminder|pending refund/.test(lower)) {
        score += 22;
        flags.push({
            code: "REFUND_URGENCY_LURE",
            severity: "high",
            title: "Urgent Tax / GST Refund Claim Language",
            detail: "Artificial expiration pressure pushes users into phishing forms.",
        });
    }

    if (input.asks_netbanking_login || /netbanking password|internet banking login|atm pin|cvv|enter otp/.test(lower)) {
        score += 40;
        flags.push({
            code: "NETBANKING_CREDENTIAL_HARVEST",
            severity: "critical",
            title: "NetBanking / Banking Credential Harvesting Detected",
            detail: "Official tax portals do not request NetBanking passwords or OTPs via email/SMS links.",
        });
    }

    if (input.asks_pan_or_aadhaar_form) {
        score += 24;
        flags.push({
            code: "PAN_AADHAAR_HARVEST_FORM",
            severity: "high",
            title: "External PAN / Aadhaar Data-Harvesting Form",
            detail: "Verify refund status directly inside incometax.gov.in or gst.gov.in.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        notice_type: input.notice_type,
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "likely_tax_phishing_scam"
                : clamped >= 30
                    ? "suspicious_tax_notice"
                    : hasOfficialUrl
                        ? "official_domain_matched"
                        : "no_overt_tax_phishing_markers",
        recommendation:
            clamped >= 60
                ? "Do not click the link or enter NetBanking, PAN, or OTP details. Check directly on incometax.gov.in or gst.gov.in."
                : "Log in manually to the official e-Filing or GST portal to confirm any notice or refund.",
        flags,
        official_guide: LOCAL_GUIDE,
    };
}

export default function TaxPhishAnalyzerView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => analyzeLocally(SAMPLE_CASES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(analyzeLocally(sample));
        setEngineMode("local");
    }

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/tax-phish/analyze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(form),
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

        setResult(analyzeLocally(form));
        setEngineMode("local");
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 60
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 30
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        CBDT / GSTN Refund Phishing Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Tax Notice & Refund Link Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Flag spoofed incometax.gov.in / gst.gov.in domains, refund-claim urgency, and NetBanking/PAN/Aadhaar harvesting forms.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Analyzer: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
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
                onSubmit={handleAnalyze}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Notice Type
                        </label>
                        <select
                            value={form.notice_type}
                            onChange={(e) => updateField("notice_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="income_tax_refund">Income Tax Refund</option>
                            <option value="gst_refund">GST Refund / Notice</option>
                            <option value="tds_demand">TDS / Assessment Notice</option>
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Sender Email / SMS Header
                        </label>
                        <input
                            type="text"
                            value={form.sender_email_or_header}
                            onChange={(e) => updateField("sender_email_or_header", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Refund / Verification URL
                        </label>
                        <input
                            type="text"
                            value={form.claimed_url}
                            onChange={(e) => updateField("claimed_url", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.asks_netbanking_login)}
                            onChange={(e) => updateField("asks_netbanking_login", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Requests NetBanking Login / Password
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.asks_pan_or_aadhaar_form)}
                            onChange={(e) => updateField("asks_pan_or_aadhaar_form", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Requests PAN / Aadhaar Form Submission
                    </label>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Email / SMS Notice Body
                    </label>
                    <textarea
                        rows={4}
                        value={form.message_text}
                        onChange={(e) => updateField("message_text", e.target.value)}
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
                        {loading ? "Analyzing..." : "Verify Tax Notice & Link"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Tax Phishing Risk Score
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
                        <div className="flex gap-2">
                            <a
                                href={result.official_guide.income_tax_portal}
                                target="_blank"
                                rel="noreferrer"
                                className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                            >
                                Official Income Tax
                            </a>
                            <a
                                href={result.official_guide.gst_portal}
                                target="_blank"
                                rel="noreferrer"
                                className="rounded-lg border border-emerald-500/40 bg-slate-950 px-3 py-1.5 text-xs font-bold text-emerald-200 hover:border-emerald-400"
                            >
                                Official GST Portal
                            </a>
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
                </div>
            )}
        </section>
    );
}