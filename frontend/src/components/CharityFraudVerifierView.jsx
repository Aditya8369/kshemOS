import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const OFFICIAL_DOMAINS = [
    "ketto.org",
    "milaap.org",
    "impactguru.com",
    "giveindia.org",
    "give.do",
    "pmcares.gov.in",
    "cmrf.maharashtra.gov.in",
    "donation.cmdrf.kerala.gov.in",
    "redcrossindia.org",
];

const OFFICIAL_DIRECTORY = [
    { platform: "PM CARES Fund", portal: "https://www.pmcares.gov.in" },
    { platform: "GiveIndia / Give.do", portal: "https://www.give.do" },
    { platform: "Milaap", portal: "https://milaap.org" },
    { platform: "Ketto", portal: "https://www.ketto.org" },
    { platform: "ImpactGuru", portal: "https://www.impactguru.com" },
];

const LOCAL_CHECKLIST = [
    "Verify 80G / 12A Unique Registration Numbers on incometax.gov.in.",
    "Verify 9-digit FCRA registration IDs on fcraonline.nic.in for foreign-contribution claims.",
    "Confirm the UPI payee name matches a registered Trust, NGO, or Hospital account.",
    "Be cautious of newly registered domains (< 30 days old) copied from viral forwards.",
];

const SAMPLE_CAMPAIGNS = [
    {
        label: "Fake Disaster Relief Site + Cloned Personal UPI",
        campaign_name: "Emergency Flood Relief India 2026",
        campaign_url: "http://india-flood-relief-help.xyz",
        claimed_80g_urn: "80G-FREE-2026",
        claimed_fcra_id: "FCRA9912",
        domain_age_days: 6,
        beneficiary_account_type: "personal_savings",
        upi_vpa: "relief.help99@ybl",
        payee_name: "Rohan Kumar",
        appeal_text:
            "Urgent disaster fund! Donate immediately via UPI relief.help99@ybl and send screenshot on WhatsApp for instant 80G receipt. 100% tax free. Forward to 10 groups!",
    },
    {
        label: "Verified Official Platform Reference",
        campaign_name: "Give.do Verified Flood Relief",
        campaign_url: "https://www.give.do",
        claimed_80g_urn: "AAACT1234FE20214",
        claimed_fcra_id: "231661234",
        domain_age_days: 2200,
        beneficiary_account_type: "trust_or_hospital",
        upi_vpa: "",
        payee_name: "Give Foundation",
        appeal_text:
            "Verified NGO relief fundraiser supporting displaced families with audited disbursements.",
    },
];

function verifyLocally(input) {
    const urlStr = String(input.campaign_url || "").trim();
    const urn = String(input.claimed_80g_urn || "").replace(/[\s-]/g, "").toUpperCase();
    const fcra = String(input.claimed_fcra_id || "").replace(/[\s-]/g, "");
    const age = Number(input.domain_age_days) || 0;
    const vpa = String(input.upi_vpa || "").trim().toLowerCase();
    const text = String(input.appeal_text || "").toLowerCase();

    let score = 0;
    const flags = [];
    let host = null;
    let isOfficial = false;

    if (urn && !/^[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]{5,7}$/.test(urn)) {
        score += 28;
        flags.push({
            code: "INVALID_80G_URN_FORMAT",
            severity: "critical",
            title: `Malformed 80G Tax Exemption URN (${urn})`,
            detail: "Does not match standard CBDT 80G Unique Registration Number syntax.",
        });
    }

    if (fcra && !/^\d{9}$/.test(fcra)) {
        score += 28;
        flags.push({
            code: "INVALID_FCRA_FORMAT",
            severity: "critical",
            title: `Malformed FCRA Registration ID (${fcra})`,
            detail: "Standard FCRA registration numbers are typically 9 digits.",
        });
    }

    if (urlStr) {
        try {
            const parsed = new URL(urlStr.includes("://") ? urlStr : `https://${urlStr}`);
            host = parsed.hostname.toLowerCase();
            isOfficial = OFFICIAL_DOMAINS.some((d) => host === d || host.endsWith(`.${d}`));
            if (!isOfficial) {
                score += 18;
                flags.push({
                    code: "UNLISTED_CROWDFUNDING_DOMAIN",
                    severity: "medium",
                    title: `Unlisted Fundraising Domain (${host})`,
                    detail: "Not on the curated list of major Indian crowdfunding/relief portals.",
                });
            }
            if (/\.(xyz|top|shop|site|online|club|click|icu|live|vip|store)$/.test(host)) {
                score += 28;
                flags.push({
                    code: "DISPOSABLE_CHARITY_TLD",
                    severity: "high",
                    title: `High-Risk Disposable TLD (${host})`,
                    detail: "Commonly used in short-lived disaster-relief phishing sites.",
                });
            }
            if (parsed.protocol === "http:") {
                score += 14;
                flags.push({
                    code: "INSECURE_HTTP_DONATION_SITE",
                    severity: "medium",
                    title: `Unencrypted HTTP Donation Link (${host})`,
                    detail: "Legitimate fundraising portals enforce HTTPS.",
                });
            }
        } catch {
            // Ignore malformed URL
        }
    }

    if (age < 30 && !isOfficial) {
        score += 32;
        flags.push({
            code: "NEWLY_REGISTERED_DOMAIN",
            severity: "critical",
            title: `Newly Registered Domain (~${age} day(s) old)`,
            detail: "Fresh domains created right after disasters carry high fraud risk.",
        });
    }

    if (input.beneficiary_account_type === "personal_savings") {
        score += 34;
        flags.push({
            code: "PERSONAL_VS_TRUST_ACCOUNT_MISMATCH",
            severity: "critical",
            title: "Personal Savings Account Used for Trust / Disaster Relief",
            detail: "Verified NGOs typically collect into registered trust or hospital escrow accounts.",
        });
    }

    if (/@(?:ybl|okicici|okhdfcbank|oksbi|okaxis|paytm|ibl|axl|upi)\b/.test(`${vpa} ${text}`)) {
        score += 30;
        flags.push({
            code: "PERSONAL_UPI_VPA_ON_APPEAL",
            severity: "high",
            title: `Personal Consumer UPI Handle (${vpa || "detected in text"})`,
            detail: "Confirm payee name matches the intended hospital or NGO before paying.",
        });
    }

    if (/urgent surgery|last 2 hours|flood relief|disaster fund|donate immediately|forward to 10 groups|send screenshot on whatsapp|instant 80g/.test(text)) {
        score += 22;
        flags.push({
            code: "EMOTIONAL_URGENCY_AND_FORWARDING",
            severity: "high",
            title: "High-Pressure Emotional Urgency / Forwarding Language",
            detail: "Scammers exploit emergencies to rush unverified donations.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        campaign_name: input.campaign_name || "Unnamed Campaign",
        hostname: host,
        is_official_domain: isOfficial,
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "likely_fraudulent_charity_appeal"
                : clamped >= 30
                    ? "unverified_campaign_caution"
                    : isOfficial
                        ? "official_platform_matched"
                        : "no_overt_charity_fraud_markers",
        recommendation:
            clamped >= 60
                ? "Do not donate via this link or personal UPI QR. Verify directly on official relief portals and report on 1930."
                : "Verify 80G/FCRA registration and beneficiary details independently before donating.",
        flags,
        official_directory: OFFICIAL_DIRECTORY,
        verification_checklist: LOCAL_CHECKLIST,
    };
}

export default function CharityFraudVerifierView() {
    const [form, setForm] = useState(SAMPLE_CAMPAIGNS[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => verifyLocally(SAMPLE_CAMPAIGNS[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(verifyLocally(sample));
        setEngineMode("local");
    }

    async function handleVerify(e) {
        e.preventDefault();
        setError("");
        const payload = {
            ...form,
            domain_age_days: Number(form.domain_age_days) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/charity-fraud/verify`, {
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

        setResult(verifyLocally(payload));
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
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        80G / FCRA & Donation Integrity
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Charity & Crowdfunding Fraud Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Check 80G/FCRA registration formats, domain age, and personal-vs-trust bank/UPI mismatches on disaster-relief and medical appeals.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Verifier: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_CAMPAIGNS.map((s) => (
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
                onSubmit={handleVerify}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Campaign / NGO Name
                        </label>
                        <input
                            type="text"
                            value={form.campaign_name}
                            onChange={(e) => updateField("campaign_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div className="lg:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Crowdfunding URL
                        </label>
                        <input
                            type="text"
                            value={form.campaign_url}
                            onChange={(e) => updateField("campaign_url", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed 80G URN (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.claimed_80g_urn}
                            onChange={(e) => updateField("claimed_80g_urn", e.target.value.toUpperCase())}
                            placeholder="e.g. AAACT1234FE20214"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed FCRA ID (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.claimed_fcra_id}
                            onChange={(e) => updateField("claimed_fcra_id", e.target.value)}
                            placeholder="9-digit numeric ID"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Domain Age (Days)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.domain_age_days}
                            onChange={(e) => updateField("domain_age_days", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Beneficiary Account Type
                        </label>
                        <select
                            value={form.beneficiary_account_type}
                            onChange={(e) => updateField("beneficiary_account_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="trust_or_hospital">Registered Trust / Hospital</option>
                            <option value="personal_savings">Personal Savings Account</option>
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            UPI VPA (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.upi_vpa}
                            onChange={(e) => updateField("upi_vpa", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Decoded Payee Name (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.payee_name}
                            onChange={(e) => updateField("payee_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Appeal / WhatsApp Message Text
                    </label>
                    <textarea
                        rows={3}
                        value={form.appeal_text}
                        onChange={(e) => updateField("appeal_text", e.target.value)}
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
                        {loading ? "Verifying Campaign..." : "Verify Campaign Legitimacy"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Campaign Fraud Risk Score ({result.campaign_name})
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
                        <div className="font-bold uppercase tracking-wider text-emerald-300">
                            Verified Platforms & Checklist
                        </div>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {result.official_directory.map((item) => (
                                <div
                                    key={item.portal}
                                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/80 p-2.5"
                                >
                                    <span className="font-semibold text-slate-100">{item.platform}</span>
                                    <a
                                        href={item.portal}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="font-mono text-[11px] text-cyan-400 hover:underline"
                                    >
                                        Open Official
                                    </a>
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}