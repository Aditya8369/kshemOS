import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const OFFICIAL_DOMAINS = [
    "echallan.parivahan.gov.in",
    "parivahan.gov.in",
    "mparivahan.parivahan.gov.in",
    "vahan.parivahan.gov.in",
    "mahatrafficechallan.gov.in",
];

const CHALLAN_REGEX = /^[A-Z]{2}[0-9A-Z]{10,18}$/i;
const APK_REGEX = /\b[\w.-]+\.apk\b/gi;
const URL_REGEX = /(?:https?:\/\/)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?::\d+)?(?:\/[^\s]*)?)/gi;

const LOCAL_GUIDE = {
    official_portal: "https://echallan.parivahan.gov.in",
    maha_portal: "https://mahatrafficechallan.gov.in",
    sanchar_saathi: "https://sancharsaathi.gov.in",
    cybercrime_portal: "https://cybercrime.gov.in",
    helpline: "1930",
    safety_rules: [
        "Only pay traffic fines on official .gov.in portals such as echallan.parivahan.gov.in.",
        "Traffic police and Parivahan never send .apk files over SMS or WhatsApp.",
        "If you installed an unknown .apk, turn ON Airplane Mode immediately, uninstall it, and call your bank + 1930.",
    ],
};

const SAMPLE_CASES = [
    {
        label: "Fake RTO APK + Lookalike Link",
        sender_number_or_header: "+91 98204 41190",
        challan_number: "RTO-FINE-991",
        payment_url: "http://parivahan-challan-pay.xyz/RTO_Challan_v4.apk",
        attachment_name: "RTO_Challan_v4.apk",
        sms_text:
            "URGENT: Pending fine INR 1,500. Pay today or licence suspended! Download apk RTO_Challan_v4.apk from http://parivahan-challan-pay.xyz/RTO_Challan_v4.apk immediately.",
    },
    {
        label: "Official Parivahan Portal Reference",
        sender_number_or_header: "VM-ECHALN-G",
        challan_number: "MH12202612304567",
        payment_url: "https://echallan.parivahan.gov.in",
        attachment_name: "",
        sms_text:
            "Traffic e-Challan MH12202612304567 has been issued. View or pay online at https://echallan.parivahan.gov.in.",
    },
];

function verifyLocally(input) {
    const cleanText = String(input.sms_text || "").trim();
    const cleanUrl = String(input.payment_url || "").trim();
    const cleanAttach = String(input.attachment_name || "").trim();
    const cleanSender = String(input.sender_number_or_header || "").trim();
    const cleanChallan = String(input.challan_number || "").trim().replace(/[\s-]/g, "").toUpperCase();

    let score = 0;
    const flags = [];
    const apks = new Set(
        `${cleanText} ${cleanAttach} ${cleanUrl}`.match(APK_REGEX) || []
    );
    if (cleanAttach.toLowerCase().endsWith(".apk")) apks.add(cleanAttach);

    if (apks.size > 0) {
        score += 55;
        flags.push({
            code: "MALICIOUS_APK_ATTACHMENT",
            severity: "critical",
            title: `Malicious .APK Attachment / Sideload Detected (${[...apks].join(", ")})`,
            detail:
                "Traffic police and Parivahan never distribute .apk files over SMS or WhatsApp.",
        });
    }

    const rawUrls = [];
    if (cleanUrl) rawUrls.push(cleanUrl);
    for (const m of cleanText.matchAll(URL_REGEX)) {
        if (!rawUrls.includes(m[0])) rawUrls.push(m[0]);
    }

    let hasOfficial = false;
    rawUrls.slice(0, 5).forEach((raw) => {
        try {
            const parsed = new URL(raw.includes("://") ? raw : `https://${raw}`);
            const host = parsed.hostname.toLowerCase();
            const isOfficial = OFFICIAL_DOMAINS.some(
                (d) => host === d || host.endsWith(`.${d}`)
            );
            if (isOfficial) hasOfficial = true;
            const looksParivahan =
                /parivahan|echallan|e-challan|vahan|challan|rto/.test(host) && !isOfficial;
            if (looksParivahan) {
                score += 40;
                flags.push({
                    code: "LOOKALIKE_PARIVAHAN_DOMAIN",
                    severity: "critical",
                    title: `Lookalike Parivahan / RTO Domain (${host})`,
                    detail: "Imitates an official portal but is not an authorized .gov.in domain.",
                });
            } else if (/\.(xyz|top|shop|site|online|club|click|icu|live)$/.test(host)) {
                score += 28;
                flags.push({
                    code: "DISPOSABLE_PHISHING_TLD",
                    severity: "high",
                    title: `High-Risk Disposable TLD (${host})`,
                    detail: "Commonly used in smishing payment portals.",
                });
            }
            if (parsed.protocol === "http:") {
                score += 12;
                flags.push({
                    code: "INSECURE_HTTP_LINK",
                    severity: "medium",
                    title: `Unencrypted HTTP Link (${host})`,
                    detail: "Official government payment portals enforce HTTPS.",
                });
            }
        } catch {
            // Ignore malformed candidate URL
        }
    });

    const challanValid = Boolean(cleanChallan) && CHALLAN_REGEX.test(cleanChallan);
    if (cleanChallan && !challanValid) {
        score += 18;
        flags.push({
            code: "INVALID_CHALLAN_SYNTAX",
            severity: "medium",
            title: `Invalid Challan Number Syntax (${cleanChallan})`,
            detail: "Expected 12–20 character state-prefixed alphanumeric format.",
        });
    }

    if (/^(?:\+91|0)?[6-9]\d{9}$/.test(cleanSender.replace(/[\s-]/g, ""))) {
        score += 20;
        flags.push({
            code: "PERSONAL_MOBILE_SENDER",
            severity: "high",
            title: `Personal Mobile Number Sender (${cleanSender})`,
            detail: "Official e-Challan alerts use TRAI DLT headers, not personal 10-digit numbers.",
        });
    }

    if (/licence suspended|license suspended|pay today|download apk|install app|pending fine/.test(cleanText.toLowerCase())) {
        score += 18;
        flags.push({
            code: "URGENCY_THREAT_LANGUAGE",
            severity: "high",
            title: "Coercive / Urgent Threat Language in Notice",
            detail: "Artificial urgency pushes victims to tap phishing links or install APKs.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "fake_echallan_phishing"
                : clamped >= 30
                    ? "suspicious_echallan_notice"
                    : hasOfficial
                        ? "official_domain_matched"
                        : "no_overt_phishing_markers",
        recommendation:
            clamped >= 60
                ? "DO NOT CLICK THE LINK OR INSTALL ANY .APK FILE. Verify directly on echallan.parivahan.gov.in and report on Sanchar Saathi / 1930."
                : "Always type echallan.parivahan.gov.in manually to verify pending traffic fines.",
        detected_apks: [...apks],
        challan_check: {
            provided: Boolean(cleanChallan),
            challan_number: cleanChallan || null,
            format_valid: challanValid,
        },
        flags,
        official_guide: LOCAL_GUIDE,
    };
}

export default function EchallanPhishView() {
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

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/echallan/verify`, {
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

        setResult(verifyLocally(form));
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
                        Smishing & APK Sideload Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Fake e-Challan SMS & Link Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate official echallan.parivahan.gov.in domains, catch malicious .apk attachments, and check challan number syntax.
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
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Sender Number / Header
                        </label>
                        <input
                            type="text"
                            value={form.sender_number_or_header}
                            onChange={(e) => updateField("sender_number_or_header", e.target.value)}
                            placeholder="+91 98204 41190 or VM-ECHALN-G"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Challan Number
                        </label>
                        <input
                            type="text"
                            value={form.challan_number}
                            onChange={(e) => updateField("challan_number", e.target.value)}
                            placeholder="e.g. MH12202612304567"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Payment URL (Do NOT click)
                        </label>
                        <input
                            type="text"
                            value={form.payment_url}
                            onChange={(e) => updateField("payment_url", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Attachment Filename (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.attachment_name}
                            onChange={(e) => updateField("attachment_name", e.target.value)}
                            placeholder="e.g. RTO_Challan_v4.apk"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        SMS / WhatsApp Message Text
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
                        {loading ? "Verifying..." : "Verify e-Challan Notice"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                e-Challan Phishing Risk Score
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
                        <a
                            href={result.official_guide.official_portal}
                            target="_blank"
                            rel="noreferrer"
                            className="rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                        >
                            Open Official Parivahan
                        </a>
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