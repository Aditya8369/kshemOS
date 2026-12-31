import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const DISCOM_DIRECTORY = [
    { code: "MSEDCL", name: "MSEDCL (Mahavitaran)", state: "Maharashtra", helpline: "1912 / 19120 / 1800-212-3435", portal: "https://www.mahadiscom.in" },
    { code: "BESCOM", name: "BESCOM", state: "Karnataka", helpline: "1912", portal: "https://bescom.karnataka.gov.in" },
    { code: "TATA_POWER", name: "Tata Power (Mumbai / Delhi)", state: "Maharashtra / Delhi", helpline: "19123 / 1800-209-5161", portal: "https://www.tatapower.com" },
    { code: "ADANI_ELEC", name: "Adani Electricity Mumbai", state: "Maharashtra", helpline: "19122 / 1800-532-9998", portal: "https://www.adanielectricity.com" },
    { code: "BSES", name: "BSES Rajdhani / Yamuna", state: "Delhi", helpline: "19123 / 19122", portal: "https://www.bsesdelhi.com" },
    { code: "TANGEDCO", name: "TANGEDCO (TNEB)", state: "Tamil Nadu", helpline: "1912 / 94987-94987", portal: "https://www.tangedco.org" },
    { code: "UPPCL", name: "UPPCL", state: "Uttar Pradesh", helpline: "1912", portal: "https://www.uppcl.org" },
    { code: "CESC", name: "CESC Limited", state: "West Bengal", helpline: "1912 / 033-3501-1912", portal: "https://www.cesc.co.in" },
];

const SAMPLE_MESSAGES = [
    {
        label: "Fake 9:30 PM Disconnection SMS",
        sender_number_or_header: "+91-9820441190",
        callback_number: "9876543210",
        sms_text:
            "Dear consumer your electricity power will be disconnected tonight at 9.30 pm from MSEDCL office because your previous month bill was not updated. Immediately contact our electricity officer 9876543210 and install AnyDesk to pay ₹10 update fee.",
    },
    {
        label: "Standard Official DISCOM Alert",
        sender_number_or_header: "VM-MSEDCL-S",
        callback_number: "1912",
        sms_text:
            "Monthly electricity bill generated for your consumer number. Pay securely at https://www.mahadiscom.in or call 1912 for assistance.",
    },
];

function checkLocally(input) {
    const combined = `${input.sms_text || ""} ${input.callback_number || ""} ${input.sender_number_or_header || ""}`;
    const lower = combined.toLowerCase();
    const mobileMatches = [
        ...new Set(
            (combined.match(/(?:\+?91[\s-]?)?0?([6-9]\d{4}[\s-]?\d{5})\b/g) || []).map((m) =>
                m.replace(/\D/g, "").slice(-10)
            )
        ),
    ].map((d) => `+91-${d}`);

    let score = 0;
    const flags = [];

    if (/disconnected tonight|power will be disconnected|9[.:]30 pm|10[.:]30 pm|bill not updated|previous month bill|electricity officer/.test(lower)) {
        score += 42;
        flags.push({
            code: "DISCONNECTION_URGENCY_TEMPLATE",
            severity: "critical",
            title: "Classic Same-Night Disconnection Threat Template",
            detail: "Scammers use late-night cutoff threats (9:30 PM / 10:30 PM) to trigger panic.",
        });
    }

    if (mobileMatches.length > 0) {
        score += 32;
        flags.push({
            code: "PERSONAL_MOBILE_UTILITY_OFFICER",
            severity: "critical",
            title: `Personal 10-Digit Mobile Posing as Utility Officer (${mobileMatches.join(", ")})`,
            detail: "Official DISCOMs use 1912 / 1800 toll-free numbers—never personal 10-digit numbers.",
        });
    }

    if (/anydesk|quicksupport|teamviewer|rustdesk|airdroid|screen share|\.apk/.test(lower)) {
        score += 40;
        flags.push({
            code: "REMOTE_ACCESS_OR_APK_COERCION",
            severity: "critical",
            title: "Remote-Access App / APK Sideload Lure",
            detail: "Never install AnyDesk, QuickSupport, or APKs to 'update' an electricity bill.",
        });
    }

    if (/pay\s*(?:₹|rs\.?|inr)\s*(?:5|10)|₹10|send screenshot|personal upi/.test(lower)) {
        score += 24;
        flags.push({
            code: "TOKEN_FEE_PAYMENT_TRAP",
            severity: "high",
            title: "Fake ₹5 / ₹10 'Bill Update' Payment Trap",
            detail: "Small token payments are used to steal credentials or trigger screen-share debits.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "confirmed_utility_scam_sms"
                : clamped >= 30
                    ? "suspicious_utility_notice"
                    : "no_overt_utility_scam_markers",
        extracted_mobile_numbers: mobileMatches,
        recommendation:
            clamped >= 60
                ? "DO NOT CALL THE NUMBER OR PAY ANYTHING. Verify your consumer number directly on your official DISCOM portal or dial 1912."
                : "Always pay electricity bills only through official DISCOM portals or verified BBPS apps.",
        flags,
        discom_directory: DISCOM_DIRECTORY,
    };
}

export default function UtilityScamBlockerView() {
    const [form, setForm] = useState(SAMPLE_MESSAGES[0]);
    const [stateFilter, setStateFilter] = useState("");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => checkLocally(SAMPLE_MESSAGES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(checkLocally(sample));
        setEngineMode("local");
    }

    async function handleCheck(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/utility-scam/check`, {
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

        setResult(checkLocally(form));
        setEngineMode("local");
    }

    const filteredDirectory = (result?.discom_directory || DISCOM_DIRECTORY).filter((d) =>
        `${d.name} ${d.state} ${d.code}`.toLowerCase().includes(stateFilter.toLowerCase())
    );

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
                        DISCOM Smishing & Fake Helpline Blocker
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Electricity Bill & Utility Scam Blocker
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Detect "disconnected tonight at 9:30 PM" SMS scams, fake MSEDCL/BESCOM/Tata Power officer numbers, and AnyDesk coercion cues.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Checker: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_MESSAGES.map((s) => (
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
                onSubmit={handleCheck}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            SMS Sender Number / Header
                        </label>
                        <input
                            type="text"
                            value={form.sender_number_or_header}
                            onChange={(e) => updateField("sender_number_or_header", e.target.value)}
                            placeholder="+91-9820441190 or VM-MSEDCL-S"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Callback Number in SMS
                        </label>
                        <input
                            type="text"
                            value={form.callback_number}
                            onChange={(e) => updateField("callback_number", e.target.value)}
                            placeholder="e.g. 9876543210 or 1912"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Utility Disconnection SMS / WhatsApp Text
                    </label>
                    <textarea
                        rows={3}
                        value={form.sms_text}
                        onChange={(e) => updateField("sms_text", e.target.value)}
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
                        {loading ? "Checking SMS..." : "Check Utility SMS"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Utility Scam Risk Score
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
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold uppercase tracking-wider text-emerald-300">
                                Official State DISCOM Helpline Directory
                            </span>
                            <input
                                type="text"
                                value={stateFilter}
                                onChange={(e) => setStateFilter(e.target.value)}
                                placeholder="Filter by state or DISCOM..."
                                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
                            />
                        </div>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {filteredDirectory.map((d) => (
                                <div
                                    key={d.code}
                                    className="flex flex-col justify-between rounded-lg border border-slate-800 bg-slate-950/80 p-2.5"
                                >
                                    <div className="font-bold text-white">
                                        {d.name}{" "}
                                        <span className="font-normal text-slate-400">({d.state})</span>
                                    </div>
                                    <div className="mt-1 flex items-center justify-between font-mono text-[11px]">
                                        <span className="text-emerald-300">{d.helpline}</span>
                                        <a
                                            href={d.portal}
                                            target="_blank"
                                            rel="noreferrer"
                                            className="text-cyan-400 hover:underline"
                                        >
                                            Official Site
                                        </a>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}