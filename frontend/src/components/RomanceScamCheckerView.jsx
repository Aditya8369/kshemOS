import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_CHECKLIST = [
    "Run a reverse image search (Google Lens / TinEye) on profile photos to spot stolen or stock images.",
    "Never pay 'customs clearance', 'anti-money laundering', or 'airport release' fees for gift parcels.",
    "Real customs and courier firms do not collect clearance fees into personal UPI handles.",
    "Stay on the matrimonial platform until identity is verified via live video call.",
    "If money was sent, save screenshots/UTRs and dial 1930 / report at cybercrime.gov.in.",
];

const SAMPLE_CASES = [
    {
        label: "Fake NRI Doctor + Customs Gift Parcel",
        platform_name: "Matrimonial Portal",
        claimed_profession: "UK Surgeon / NRI Doctor",
        claimed_location: "London, UK",
        contact_handle: "+44 7700 900123",
        profile_photo_reverse_hits: 3,
        refuses_video_call: true,
        demanded_amount_inr: 45000,
        chat_transcript:
            "I am a widower and NRI doctor in London looking for soulmate. Let's move to WhatsApp and delete profile. I sent a diplomatic parcel with gold jewelry inside. A delivery agent calling from Delhi airport customs says you must pay clearance fee of INR 45,000 via UPI today. Don't tell your family.",
    },
    {
        label: "Clean On-Platform Introduction",
        platform_name: "Matrimonial Portal",
        claimed_profession: "Software Engineer",
        claimed_location: "Pune, Maharashtra",
        contact_handle: "Verified Portal Chat",
        profile_photo_reverse_hits: 0,
        refuses_video_call: false,
        demanded_amount_inr: 0,
        chat_transcript:
            "Hi, happy to connect and arrange a call with both families this weekend.",
    },
];

function evaluateLocally(input) {
    const lower = `${input.claimed_profession} ${input.claimed_location} ${input.chat_transcript}`.toLowerCase();
    let score = 0;
    const flags = [];

    if (/customs clearance|customs fee|airport customs|gift parcel|diplomatic parcel|parcel seized|clearance fee|gold jewelry inside/.test(lower)) {
        score += 42;
        flags.push({
            code: "CUSTOMS_GIFT_PARCEL_SCAM",
            severity: "critical",
            title: "Fake Gift-Parcel / Airport Customs Fee Lure",
            detail: "Scammers fabricate seized parcels containing jewelry or cash to extort 'clearance' fees.",
        });
    }
    if (/nri doctor|uk surgeon|us army|oil rig|widower|lost my wife|card blocked abroad|stranded at airport/.test(lower)) {
        score += 28;
        flags.push({
            code: "NRI_MILITARY_IMPERSONATION",
            severity: "high",
            title: "NRI / Military / Offshore Impersonation Script",
            detail: "Common persona scripts used to create trust and justify remote emergencies.",
        });
    }
    if (/move to whatsapp|switch to whatsapp|chat on telegram|delete profile|deactivate matrimonial/.test(lower)) {
        score += 18;
        flags.push({
            code: "OFF_PLATFORM_MIGRATION",
            severity: "medium",
            title: "Rapid Off-Platform Migration (WhatsApp / Telegram)",
            detail: "Moving off-platform removes matrimonial portal safety logging and moderation.",
        });
    }
    if (Number(input.demanded_amount_inr) > 0 || /send money|upi|gift card|western union|usdt|don't tell your family/.test(lower)) {
        score += 32;
        flags.push({
            code: "EMOTIONAL_FINANCIAL_REQUEST",
            severity: "critical",
            title: "Emotional-Grooming Financial Request",
            detail: "Never transfer money or gift cards to someone you have not met and verified.",
        });
    }
    if (Number(input.profile_photo_reverse_hits) > 0) {
        score += Number(input.profile_photo_reverse_hits) >= 2 ? 35 : 22;
        flags.push({
            code: "STOLEN_OR_SYNTHETIC_PHOTO",
            severity: "critical",
            title: `Stolen / Duplicate Profile Photo (${input.profile_photo_reverse_hits} Reverse Match(es))`,
            detail: "Profile photo appears elsewhere online under different identities.",
        });
    }
    if (input.refuses_video_call) {
        score += 18;
        flags.push({
            code: "VIDEO_CALL_EVASION",
            severity: "medium",
            title: "Persistent Video-Call Refusal",
            detail: "Avoidance of live video verification is a strong impersonation indicator.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        platform_name: input.platform_name || "Matrimonial Portal",
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "low",
        verdict:
            clamped >= 65
                ? "likely_matrimonial_romance_scam"
                : clamped >= 35
                    ? "suspicious_grooming_pattern"
                    : "no_overt_scam_markers",
        recommendation:
            clamped >= 65
                ? "Do not send money, gift cards, or customs fees. Block and report the profile, and call 1930 if funds were sent."
                : "Verify identity safely through live video calls and family references.",
        flags,
        safety_checklist: LOCAL_CHECKLIST,
    };
}

export default function RomanceScamCheckerView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => evaluateLocally(SAMPLE_CASES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(evaluateLocally(sample));
        setEngineMode("local");
    }

    async function handleEvaluate(e) {
        e.preventDefault();
        setError("");

        const payload = {
            ...form,
            profile_photo_reverse_hits: Number(form.profile_photo_reverse_hits) || 0,
            demanded_amount_inr: Number(form.demanded_amount_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/romance-scam/evaluate`, {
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

        setResult(evaluateLocally(payload));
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
                        Matrimonial & Romance Safety
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Matrimonial & Romance Scam Checker
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Score profile photos, fake NRI/military gift-parcel customs stories, off-platform WhatsApp migration, and financial grooming cues.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Checker: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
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
                onSubmit={handleEvaluate}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Profession
                        </label>
                        <input
                            type="text"
                            value={form.claimed_profession}
                            onChange={(e) => updateField("claimed_profession", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Location
                        </label>
                        <input
                            type="text"
                            value={form.claimed_location}
                            onChange={(e) => updateField("claimed_location", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Phone / Email Handle
                        </label>
                        <input
                            type="text"
                            value={form.contact_handle}
                            onChange={(e) => updateField("contact_handle", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Reverse Image Hits
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={50}
                            value={form.profile_photo_reverse_hits}
                            onChange={(e) => updateField("profile_photo_reverse_hits", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Demanded Amount (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.demanded_amount_inr}
                            onChange={(e) => updateField("demanded_amount_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <label className="flex cursor-pointer items-center gap-2 self-end rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-slate-200">
                        <input
                            type="checkbox"
                            checked={Boolean(form.refuses_video_call)}
                            onChange={(e) => updateField("refuses_video_call", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Refuses Live Video Call
                    </label>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Conversation Transcript
                    </label>
                    <textarea
                        rows={4}
                        value={form.chat_transcript}
                        onChange={(e) => updateField("chat_transcript", e.target.value)}
                        placeholder="Paste messages about parcels, customs fees, moving to WhatsApp, or financial emergencies..."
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
                        {loading ? "Evaluating..." : "Evaluate Profile & Chat"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Romance / Matrimonial Scam Risk Score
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

                    <div className="space-y-2 rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 text-xs">
                        <div className="font-bold uppercase tracking-wider text-emerald-300">
                            Verification & Safety Checklist
                        </div>
                        <ul className="list-disc space-y-1 pl-4 text-slate-200">
                            {result.safety_checklist.map((item, idx) => (
                                <li key={idx}>{item}</li>
                            ))}
                        </ul>
                    </div>
                </div>
            )}
        </section>
    );
}