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

const STOP_WORDS = new Set(["the", "and", "of", "in", "pvt", "ltd", "limited", "store", "shop", "mart", "enterprises", "traders"]);

const LOCAL_CHECKLIST = [
    "Always check the Payee Name (pn) on your UPI app before entering your PIN.",
    "Feel the printed standee surface for thin replacement stickers pasted over the original QR.",
    "Shopkeepers should verify counter standees each morning and evening.",
    "If tampered, photograph the standee, note the decoded VPA (pa), report to your bank/PSP and dial 1930.",
];

const SAMPLE_CASES = [
    {
        label: "Tampered Sticker Overlay (Mismatched Personal VPA)",
        expected_shop_name: "Mahalaxmi Medical & General Store",
        expected_vpa: "mahalaxmimedical@bharatpe",
        decoded_qr_uri: "upi://pay?pa=9820441190@ybl&pn=Ramesh%20Kumar&am=500&tn=Bill",
        decoded_pa: "",
        decoded_pn: "",
    },
    {
        label: "Verified Merchant Standee",
        expected_shop_name: "Mahalaxmi Medical & General Store",
        expected_vpa: "mahalaxmimedical@bharatpe",
        decoded_qr_uri: "upi://pay?pa=mahalaxmimedical@bharatpe&pn=Mahalaxmi%20Medical&mc=5912",
        decoded_pa: "",
        decoded_pn: "",
    },
];

function nameSimilarity(a, b) {
    const norm = (s) =>
        new Set(
            String(s || "")
                .toLowerCase()
                .replace(/[^a-z0-9\s]/g, " ")
                .split(/\s+/)
                .filter((t) => t.length >= 2 && !STOP_WORDS.has(t))
        );
    const ta = norm(a);
    const tb = norm(b);
    if (ta.size === 0 || tb.size === 0) return 0;
    let overlap = 0;
    ta.forEach((tok) => {
        if (tb.has(tok)) overlap += 1;
    });
    return Number((overlap / Math.max(ta.size, tb.size)).toFixed(2));
}

function parseUpiUri(raw) {
    const cleaned = String(raw || "").trim();
    if (cleaned.toLowerCase().startsWith("upi://pay")) {
        try {
            const q = cleaned.split("?")[1] || "";
            const params = new URLSearchParams(q);
            return {
                pa: (params.get("pa") || "").trim().toLowerCase(),
                pn: (params.get("pn") || "").trim(),
                mc: (params.get("mc") || "").trim(),
                am: (params.get("am") || "").trim(),
            };
        } catch {
            return { pa: "", pn: "", mc: "", am: "" };
        }
    }
    return { pa: cleaned.includes("@") ? cleaned.toLowerCase() : "", pn: "", mc: "", am: "" };
}

function verifyLocally(input) {
    const parsed = parseUpiUri(input.decoded_qr_uri);
    const pa = String(input.decoded_pa || parsed.pa || "").trim().toLowerCase();
    const pn = String(input.decoded_pn || parsed.pn || "").trim();
    const mc = String(parsed.mc || "").trim();
    const expName = String(input.expected_shop_name || "").trim();
    const expVpa = String(input.expected_vpa || "").trim().toLowerCase();

    let score = 0;
    const flags = [];
    const handle = pa.includes("@") ? pa.split("@")[1] : "";
    const userPart = pa.includes("@") ? pa.split("@")[0] : pa;

    if (expVpa && pa && pa !== expVpa) {
        score += 55;
        flags.push({
            code: "EXPECTED_VPA_MISMATCH",
            severity: "critical",
            title: `Decoded VPA Mismatch (${pa} ≠ ${expVpa})`,
            detail: "Scanned QR routes funds to a different VPA than the registered standee.",
        });
    }

    const sim = expName && pn ? nameSimilarity(expName, pn) : 1;
    if (expName && pn && sim < 0.35) {
        score += 42;
        flags.push({
            code: "PAYEE_NAME_MISMATCH",
            severity: "critical",
            title: `Payee Name Mismatch ('${pn}' vs '${expName}')`,
            detail: "Decoded payee name does not match the registered shop name.",
        });
    }

    if (PERSONAL_HANDLES.has(handle) && !/bharatpe|paytmqr|merchant|razorpay|pos/.test(pa) && (!mc || mc === "0000")) {
        score += sim < 0.7 ? 28 : 12;
        flags.push({
            code: "PERSONAL_VPA_ON_MERCHANT_STANDEE",
            severity: sim < 0.7 ? "high" : "low",
            title: `Personal Consumer UPI Handle Detected (${pa})`,
            detail: "Commercial standees usually carry merchant handles or MCC codes.",
        });
    }

    if (parsed.am) {
        score += 20;
        flags.push({
            code: "HARDCODED_AMOUNT_IN_STANDEE",
            severity: "high",
            title: `Pre-filled Hardcoded Amount in Static Standee (INR ${parsed.am})`,
            detail: "Static standees generally do not embed a fixed payment amount.",
        });
    }

    if (/^\d{10}$/.test(userPart) && expName && sim < 0.5) {
        score += 18;
        flags.push({
            code: "NUMERIC_MOBILE_ALIAS_MISMATCH",
            severity: "high",
            title: `Personal 10-Digit Mobile VPA on Mismatched Name (${pa})`,
            detail: "Overlay stickers often route to disposable mobile-linked UPI accounts.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        decoded: { pa: pa || null, pn: pn || null, mc: mc || null, am: parsed.am || null },
        expected: { shop_name: expName || null, vpa: expVpa || null },
        name_similarity: sim,
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "likely_tampered_qr_overlay"
                : clamped >= 30
                    ? "suspicious_qr_mismatch"
                    : "qr_matches_registered_merchant",
        recommendation:
            clamped >= 60
                ? "STOP — DO NOT PAY. Strong indicators of a fraudulent sticker overlay. Alert the shopkeeper and report to 1930."
                : "Decoded VPA and payee name align with the expected merchant details.",
        flags,
        safety_checklist: LOCAL_CHECKLIST,
    };
}

export default function QrTamperDetectorView() {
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
                const res = await fetch(`${API_BASE}/api/qr-tamper/verify`, {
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
                        Merchant Counter & UPI QR Integrity
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        UPI QR Standee Tamper Detector
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Compare decoded pa (VPA) and pn (Payee Name) against the registered shop name to catch fraudulent sticker overlays.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Detector: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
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
                            Expected Shop / Merchant Name
                        </label>
                        <input
                            type="text"
                            value={form.expected_shop_name}
                            onChange={(e) => updateField("expected_shop_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Registered Standee VPA (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.expected_vpa}
                            onChange={(e) => updateField("expected_vpa", e.target.value)}
                            placeholder="e.g. mahalaxmimedical@bharatpe"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Decoded UPI QR URI (upi://pay?pa=...&pn=...)
                    </label>
                    <input
                        type="text"
                        value={form.decoded_qr_uri}
                        onChange={(e) => updateField("decoded_qr_uri", e.target.value)}
                        placeholder="upi://pay?pa=merchant@ybl&pn=Shop%20Name"
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Manual Override: Decoded pa (VPA)
                        </label>
                        <input
                            type="text"
                            value={form.decoded_pa}
                            onChange={(e) => updateField("decoded_pa", e.target.value)}
                            placeholder="Optional if URI provided"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Manual Override: Decoded pn (Payee Name)
                        </label>
                        <input
                            type="text"
                            value={form.decoded_pn}
                            onChange={(e) => updateField("decoded_pn", e.target.value)}
                            placeholder="Optional if URI provided"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Checking QR..." : "Verify QR Standee"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                QR Tampering Risk Score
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
                            Decoded: <strong>{result.decoded.pn || "N/A"}</strong> ({result.decoded.pa || "N/A"})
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
                            Physical Standee Inspection Checklist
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