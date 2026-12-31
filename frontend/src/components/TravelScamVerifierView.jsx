import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const OFFICIAL_DOMAINS = [
    "irctc.co.in",
    "irctctourism.com",
    "heliyatra.irctc.co.in",
    "registrationandtouristcare.uk.gov.in",
    "gmvnonline.com",
    "ttdevasthanams.ap.gov.in",
    "tirumala.org",
    "maavaishnodevi.org",
    "shriamarnathjishrine.com",
    "uttarakhandtourism.gov.in",
    "badrikedar.org",
];

const OFFICIAL_DIRECTORY = [
    { service: "Chardham Helicopter (IRCTC HeliYatra)", portal: "https://heliyatra.irctc.co.in" },
    { service: "Uttarakhand Chardham Registration", portal: "https://registrationandtouristcare.uk.gov.in" },
    { service: "Tirupati Darshan & Rooms (TTD)", portal: "https://ttdevasthanams.ap.gov.in" },
    { service: "IRCTC Rail & Tourism", portal: "https://www.irctc.co.in" },
    { service: "Vaishno Devi Shrine Board", portal: "https://www.maavaishnodevi.org" },
    { service: "GMVN Rest Houses", portal: "https://gmvnonline.com" },
];

const LOCAL_CHECKLIST = [
    "Book Chardham helicopter tickets only on heliyatra.irctc.co.in after registering on registrationandtouristcare.uk.gov.in.",
    "Book Tirupati darshan and accommodation strictly via ttdevasthanams.ap.gov.in.",
    "Avoid sending booking advances to personal UPI handles or WhatsApp QR codes.",
    "If you transferred money to a fake booking site, dial 1930 and report at cybercrime.gov.in.",
];

const SAMPLE_CASES = [
    {
        label: "Fake Kedarnath Helicopter Site + Personal UPI",
        service_type: "chardham_helicopter",
        portal_url: "http://kedarnath-heliyatra-booking.xyz",
        upi_vpa: "kedarnath.booking99@ybl",
        contact_number: "+91-9820441190",
        demanded_advance_inr: 11200,
        page_or_chat_text:
            "Last 2 seats left! Direct helicopter pass for Kedarnath. Pay 100% advance INR 11,200 to kedarnath.booking99@ybl and send screenshot on WhatsApp for instant confirmation.",
    },
    {
        label: "Official IRCTC HeliYatra Reference",
        service_type: "chardham_helicopter",
        portal_url: "https://heliyatra.irctc.co.in",
        upi_vpa: "",
        contact_number: "",
        demanded_advance_inr: 0,
        page_or_chat_text:
            "Book official Uttarakhand helicopter shuttle tickets through IRCTC HeliYatra portal after Yatra registration.",
    },
];

function verifyLocally(input) {
    const urlStr = String(input.portal_url || "").trim();
    const vpaStr = String(input.upi_vpa || "").trim().toLowerCase();
    const textStr = String(input.page_or_chat_text || "").trim();
    const lower = textStr.toLowerCase();
    const contact = String(input.contact_number || "").trim();

    let score = 0;
    const flags = [];
    let host = null;
    let isOfficial = false;

    if (urlStr) {
        try {
            const parsed = new URL(urlStr.includes("://") ? urlStr : `https://${urlStr}`);
            host = parsed.hostname.toLowerCase();
            isOfficial = OFFICIAL_DOMAINS.some((d) => host === d || host.endsWith(`.${d}`));
            const isLookalike =
                /chardham|char-dham|kedarnath|badrinath|heliyatra|helicopter|tirupati|ttd|darshan|irctc|vaishnodevi|amarnath|gmvn/.test(host) &&
                !isOfficial;

            if (isLookalike) {
                score += 45;
                flags.push({
                    code: "LOOKALIKE_PILGRIMAGE_DOMAIN",
                    severity: "critical",
                    title: `Lookalike Pilgrimage / IRCTC Domain (${host})`,
                    detail: "Uses yatra/temple/IRCTC keywords without being on the official whitelist.",
                });
            } else if (!isOfficial) {
                score += 22;
                flags.push({
                    code: "UNLISTED_BOOKING_DOMAIN",
                    severity: "medium",
                    title: `Unlisted Booking Domain (${host})`,
                    detail: "Verify authorization on the official state tourism or shrine-board site.",
                });
            }

            if (/\.(xyz|top|shop|site|online|club|click|icu|live|vip|store)$/.test(host)) {
                score += 28;
                flags.push({
                    code: "DISPOSABLE_BOOKING_TLD",
                    severity: "high",
                    title: `High-Risk Disposable TLD (${host})`,
                    detail: "Frequently used for short-lived fake helicopter and hotel booking sites.",
                });
            }

            if (parsed.protocol === "http:") {
                score += 14;
                flags.push({
                    code: "INSECURE_HTTP_BOOKING_SITE",
                    severity: "medium",
                    title: `Unencrypted HTTP Booking Portal (${host})`,
                    detail: "Official booking portals enforce HTTPS.",
                });
            }
        } catch {
            // Ignore malformed URL
        }
    }

    const combined = `${vpaStr} ${textStr}`;
    const personalVpaMatch = combined.match(/\b[a-zA-Z0-9._-]+@(?:ybl|okicici|okhdfcbank|oksbi|okaxis|paytm|ibl|axl|upi)\b/gi);
    if (personalVpaMatch && personalVpaMatch.length > 0) {
        const uniq = [...new Set(personalVpaMatch.map((v) => v.toLowerCase()))];
        score += 36;
        flags.push({
            code: "PERSONAL_UPI_VPA_ON_BOOKING",
            severity: "critical",
            title: `Personal UPI Handle Used for Advance (${uniq.join(", ")})`,
            detail: "Official portals use integrated payment gateways rather than personal UPI handles.",
        });
    }

    if (/last 2 seats|100% advance|50% advance|send screenshot on whatsapp|whatsapp booking|vip darshan guaranteed|direct helicopter pass/.test(lower)) {
        score += 22;
        flags.push({
            code: "BOOKING_URGENCY_AND_ADVANCE_CUES",
            severity: "high",
            title: "Urgency / WhatsApp Advance Payment Pressure",
            detail: "Artificial seat scarcity pushes travelers to pay direct UPI advances.",
        });
    }

    if (/^(?:\+?91|0)?[6-9]\d{9}$/.test(contact.replace(/[\s-]/g, ""))) {
        score += 18;
        flags.push({
            code: "PERSONAL_MOBILE_BOOKING_DESK",
            severity: "medium",
            title: `Personal Mobile Number Listed as Booking Desk (${contact})`,
            detail: "Official portals list toll-free or verified landline helpline numbers.",
        });
    }

    if (Number(input.demanded_advance_inr) >= 5000 && !isOfficial) {
        score += 16;
        flags.push({
            code: "HIGH_ADVANCE_UNVERIFIED_PORTAL",
            severity: "high",
            title: `High Advance Demand on Unverified Portal (INR ${Number(input.demanded_advance_inr).toLocaleString("en-IN")})`,
            detail: "Verify the operator on an official tourism/temple portal before paying.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        service_type: input.service_type,
        hostname: host,
        is_official_domain: isOfficial,
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "likely_fake_booking_portal"
                : clamped >= 30
                    ? "unverified_booking_caution"
                    : isOfficial
                        ? "official_whitelisted_domain"
                        : "no_overt_booking_scam_markers",
        recommendation:
            clamped >= 60
                ? "Do not send a UPI advance or share booking screenshots on WhatsApp. Use only official tourism or shrine-board portals."
                : "Confirm the exact official domain in your browser address bar before paying.",
        flags,
        official_directory: OFFICIAL_DIRECTORY,
        safety_checklist: LOCAL_CHECKLIST,
    };
}

export default function TravelScamVerifierView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => verifyLocally(SAMPLE_CASES[0]));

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
            demanded_advance_inr: Number(form.demanded_advance_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/travel-scam/verify`, {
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
                        Pilgrimage & IRCTC Booking Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Chardham, Tirupati & IRCTC Scam Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Cross-check helicopter and hotel booking domains against official state tourism/temple trust whitelists and flag personal UPI VPAs.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Verifier: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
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
                onSubmit={handleVerify}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Booking Service Type
                        </label>
                        <select
                            value={form.service_type}
                            onChange={(e) => updateField("service_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="chardham_helicopter">Chardham / Kedarnath Helicopter</option>
                            <option value="tirupati_darshan">Tirupati Darshan / Rooms</option>
                            <option value="irctc_rail_tour">IRCTC Rail / Tour Package</option>
                            <option value="temple_hotel">Dharamshala / Temple Hotel</option>
                        </select>
                    </div>
                    <div className="lg:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Booking Website URL
                        </label>
                        <input
                            type="text"
                            value={form.portal_url}
                            onChange={(e) => updateField("portal_url", e.target.value)}
                            placeholder="https://heliyatra.irctc.co.in"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            UPI VPA Requested (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.upi_vpa}
                            onChange={(e) => updateField("upi_vpa", e.target.value)}
                            placeholder="e.g. booking99@ybl"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Helpline / Contact Number
                        </label>
                        <input
                            type="text"
                            value={form.contact_number}
                            onChange={(e) => updateField("contact_number", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Demanded Advance (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.demanded_advance_inr}
                            onChange={(e) => updateField("demanded_advance_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Booking Page / WhatsApp Message Text
                    </label>
                    <textarea
                        rows={3}
                        value={form.page_or_chat_text}
                        onChange={(e) => updateField("page_or_chat_text", e.target.value)}
                        placeholder="Paste booking instructions, WhatsApp offers, or payment requests..."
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
                        {loading ? "Verifying Portal..." : "Verify Booking Portal"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Booking Portal Risk Score ({result.hostname || "Text Check"})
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
                            Official Pilgrimage & Tourism Portal Whitelist
                        </div>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {result.official_directory.map((item) => (
                                <div
                                    key={item.portal}
                                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/80 p-2.5"
                                >
                                    <span className="font-semibold text-slate-100">{item.service}</span>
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