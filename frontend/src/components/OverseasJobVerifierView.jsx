import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const RA_LICENSE_REGEX =
    /^B-\d{3,5}\/[A-Z]{3,4}\/(?:PER|COM|PART)\/[0-9+]+\/\d+\/\d{3,5}\/\d{4}$/i;
const EMAIL_REGEX = /[a-zA-Z0-9._%+-]+@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})/;
const FREEMAIL_DOMAINS = new Set([
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "rediffmail.com",
    "proton.me",
    "zoho.com",
]);

const FEE_KEYWORDS = [
    "visa processing fee",
    "security deposit",
    "refundable deposit",
    "medical clearance fee",
    "offer letter confirmation fee",
    "poe clearance fee",
    "emigrate registration fee",
    "pay to agent upi",
    "transfer via western union",
];

const COERCIVE_KEYWORDS = [
    "no interview required",
    "direct joining",
    "guaranteed visa",
    "tourist visa to work",
    "visit visa convert",
    "submit original passport immediately",
    "pay within 24 hours",
    "whatsapp only",
];

const EMIGRATE_CHECKLIST = [
    "Verify the Recruiting Agent (RA) Registration Certificate number directly on https://emigrate.gov.in.",
    "Licensed RAs are typically capped at INR 30,000 + GST for standard recruitment—never pay into personal UPI accounts.",
    "Confirm visa status independently on the destination country's official embassy or immigration portal.",
    "Never travel abroad on a Tourist/Visit Visa with promises of converting it to a Work Permit on arrival.",
    "Do not courier your original passport to unverified agents demanding advance cash deposits.",
];

const SAMPLE_OFFERS = [
    {
        label: "Fake Dubai Offer (Freemail + Advance Fee)",
        company_name: "Gulf Horizon Construction LLC",
        agent_name: "Global FastTrack Overseas",
        ra_license_number: "RA-DUBAI-2026-991",
        hr_email: "hr.gulfhorizon.dubai@gmail.com",
        destination_country: "UAE (Dubai)",
        demanded_fee_inr: 65000,
        visa_type: "tourist_visa",
        offer_letter_text:
            "Congratulations! Direct joining, no interview required. Pay INR 65,000 visa processing fee and refundable deposit within 24 hours via UPI. Guaranteed visa—travel on tourist visa to work and submit original passport immediately.",
    },
    {
        label: "Standard Format Licensed RA Offer",
        company_name: "Al-Futtaim Engineering",
        agent_name: "Deccan Overseas Recruitment",
        ra_license_number: "B-0412/MUM/PER/1000+/5/9214/2023",
        hr_email: "careers@alfuttaim-engineering.ae",
        destination_country: "UAE",
        demanded_fee_inr: 25000,
        visa_type: "work_visa",
        offer_letter_text:
            "Following your technical interview on 18 December, we are pleased to issue this conditional offer subject to official eMigrate PoE clearance and embassy stamping.",
    },
];

function verifyLocally(input) {
    const ra = String(input.ra_license_number || "").trim().toUpperCase();
    const raValid = Boolean(ra) && RA_LICENSE_REGEX.test(ra);
    const emailText = `${input.hr_email || ""} ${input.offer_letter_text || ""}`;
    const domMatch = emailText.match(EMAIL_REGEX);
    const emailDomain = domMatch ? domMatch[1].toLowerCase() : null;
    const lower = `${input.company_name} ${input.agent_name} ${input.offer_letter_text}`.toLowerCase();

    let score = 0;
    const flags = [];

    if (!ra) {
        score += 22;
        flags.push({
            code: "MISSING_RA_LICENSE",
            severity: "high",
            title: "Missing eMigrate RA License Number",
            detail: "Recruiting for ECR countries requires an MEA-issued RA certificate.",
        });
    } else if (!raValid) {
        score += 32;
        flags.push({
            code: "INVALID_RA_LICENSE_FORMAT",
            severity: "critical",
            title: `Malformed RA License Number (${ra})`,
            detail: "Expected standard MEA eMigrate format (e.g., B-0123/MUM/PER/1000+/5/1234/2024).",
        });
    }

    if (emailDomain && FREEMAIL_DOMAINS.has(emailDomain)) {
        score += 28;
        flags.push({
            code: "PERSONAL_DOMAIN_HR_EMAIL",
            severity: "high",
            title: `Personal Freemail Used for HR (${emailDomain})`,
            detail: "Official international employers rarely use personal freemail accounts.",
        });
    }

    const feeHits = FEE_KEYWORDS.filter((kw) => lower.includes(kw));
    if (feeHits.length > 0) {
        score += Math.min(38, 18 + feeHits.length * 8);
        flags.push({
            code: "ADVANCE_FEE_EXTORTION_CLAUSE",
            severity: "critical",
            title: "Advance-Fee / Upfront Visa Processing Demand",
            detail: `Matched clauses: ${feeHits.join(", ")}.`,
        });
    }

    if (Number(input.demanded_fee_inr) > 30000) {
        score += 25;
        flags.push({
            code: "EXCEEDS_STATUTORY_FEE_CAP",
            severity: "high",
            title: `Demanded Fee Exceeds Statutory Cap (INR ${Number(input.demanded_fee_inr).toLocaleString("en-IN")})`,
            detail: "Standard licensed RA fees are typically capped around INR 30,000 + GST.",
        });
    }

    const coerciveHits = COERCIVE_KEYWORDS.filter((kw) => lower.includes(kw));
    if (coerciveHits.length > 0) {
        score += Math.min(30, 14 + coerciveHits.length * 6);
        flags.push({
            code: "COERCIVE_OFFER_TERMS",
            severity: "high",
            title: "High-Pressure / Illegal Recruitment Clauses",
            detail: `Matched clauses: ${coerciveHits.join(", ")}.`,
        });
    }

    if (input.visa_type === "tourist_visa" || input.visa_type === "visit_visa") {
        score += 35;
        flags.push({
            code: "TOURIST_TO_WORK_VISA_TRAP",
            severity: "critical",
            title: "Tourist / Visit Visa Offered for Employment",
            detail: "Working on a tourist visa is illegal and a common cyber-scam-compound lure.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        company_name: input.company_name || "Unspecified Employer",
        agent_name: input.agent_name || "Unspecified Agent",
        ra_license_number: ra || null,
        ra_format_valid: raValid,
        hr_email_domain: emailDomain,
        destination_country: input.destination_country || "Unspecified",
        demanded_fee_inr: Number(input.demanded_fee_inr) || 0,
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "low",
        verdict:
            clamped >= 65
                ? "likely_fraudulent_offer"
                : clamped >= 35
                    ? "unverified_high_caution"
                    : "baseline_format_aligned",
        recommendation:
            clamped >= 65
                ? "DO NOT PAY ANY UPFRONT FEE OR SURRENDER YOUR PASSPORT. Verify the RA on emigrate.gov.in and report on 1930."
                : "Confirm the RA license directly on emigrate.gov.in before signing or paying.",
        flags,
        emigrate_checklist: EMIGRATE_CHECKLIST,
    };
}

export default function OverseasJobVerifierView() {
    const [form, setForm] = useState(SAMPLE_OFFERS[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [checkedSteps, setCheckedSteps] = useState({});
    const [result, setResult] = useState(() => verifyLocally(SAMPLE_OFFERS[0]));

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
            demanded_fee_inr: Number(form.demanded_fee_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/overseas-job/verify`, {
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
                        MEA eMigrate & PoE Verification
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Overseas Job Offer & Visa Scam Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate Recruiting Agent (RA) license formats, flag personal-domain HR emails, detect advance-fee extortion clauses, and review the eMigrate checklist.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Verifier: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_OFFERS.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleVerify}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Employer / Company Name
                        </label>
                        <input
                            type="text"
                            value={form.company_name}
                            onChange={(e) => updateField("company_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Recruiting Agent (RA) Name
                        </label>
                        <input
                            type="text"
                            value={form.agent_name}
                            onChange={(e) => updateField("agent_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            RA License Number
                        </label>
                        <input
                            type="text"
                            value={form.ra_license_number}
                            onChange={(e) => updateField("ra_license_number", e.target.value)}
                            placeholder="B-0412/MUM/PER/1000+/5/9214/2023"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            HR / Agent Email
                        </label>
                        <input
                            type="text"
                            value={form.hr_email}
                            onChange={(e) => updateField("hr_email", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Demanded Fee (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.demanded_fee_inr}
                            onChange={(e) => updateField("demanded_fee_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Visa Type Offered
                        </label>
                        <select
                            value={form.visa_type}
                            onChange={(e) => updateField("visa_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="work_visa">Employment / Work Visa</option>
                            <option value="tourist_visa">Tourist / Visit Visa</option>
                        </select>
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Offer Letter / PoE Clearance Text
                    </label>
                    <textarea
                        rows={4}
                        value={form.offer_letter_text}
                        onChange={(e) => updateField("offer_letter_text", e.target.value)}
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
                        {loading ? "Verifying Offer..." : "Verify Overseas Job Offer"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Offer Letter Risk Score ({result.company_name})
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
                        <div className="text-right font-mono text-xs text-slate-300">
                            RA Format:{" "}
                            <strong className={result.ra_format_valid ? "text-emerald-400" : "text-red-400"}>
                                {result.ra_format_valid ? "VALID" : "INVALID / MISSING"}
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

                    <div className="space-y-2.5 rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 text-xs">
                        <div className="flex items-center justify-between gap-2">
                            <span className="font-bold uppercase tracking-wider text-emerald-300">
                                eMigrate RA Verification Checklist
                            </span>
                            <a
                                href="https://emigrate.gov.in"
                                target="_blank"
                                rel="noreferrer"
                                className="rounded-lg bg-emerald-500 px-3 py-1 font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                Open emigrate.gov.in
                            </a>
                        </div>
                        <div className="space-y-1.5">
                            {result.emigrate_checklist.map((step, idx) => (
                                <label
                                    key={idx}
                                    className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-800 bg-slate-950/75 p-2 text-slate-200"
                                >
                                    <input
                                        type="checkbox"
                                        checked={Boolean(checkedSteps[idx])}
                                        onChange={() =>
                                            setCheckedSteps((prev) => ({
                                                ...prev,
                                                [idx]: !prev[idx],
                                            }))
                                        }
                                        className="mt-0.5 h-3.5 w-3.5 accent-emerald-400"
                                    />
                                    <span>{step}</span>
                                </label>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}