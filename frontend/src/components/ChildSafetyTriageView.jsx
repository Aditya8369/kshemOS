import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_RESOURCES = [
    { name: "CHILDLINE India (24x7 Emergency)", contact: "1098", portal: "https://www.childlineindia.org" },
    { name: "I4C / NCRP (Child Related Crime)", contact: "1930", portal: "https://cybercrime.gov.in" },
    { name: "NCMEC Take It Down (Minors <18)", contact: "Hash-only", portal: "https://takeitdown.ncmec.org" },
    { name: "StopNCII.org (Hash Takedown)", contact: "Hash-only", portal: "https://stopncii.org" },
];

const LOCAL_STEPS = [
    "Do NOT pay any ransom or send additional images.",
    "Do NOT upload or attach explicit imagery — use local hash-only services (Take It Down / StopNCII.org).",
    "Block the perpetrator immediately and tighten social privacy settings.",
    "Preserve only non-explicit metadata: offending URLs, handles, timestamps, and payment demands.",
    "File confidentially under 'Child Related Crime' at cybercrime.gov.in or dial 1098 / 1930.",
];

async function sha256Hex(value) {
    const clean = String(value || "").trim().toLowerCase();
    const data = new TextEncoder().encode(clean);
    if (globalThis.crypto?.subtle) {
        const hashBuf = await globalThis.crypto.subtle.digest("SHA-256", data);
        return Array.from(new Uint8Array(hashBuf))
            .map((b) => b.toString(16).padStart(2, "0"))
            .join("");
    }
    return `local-${clean.length}-${Date.now().toString(16)}`;
}

function redactLocalPii(text, minorName) {
    let out = String(text || "");
    let count = 0;
    if (minorName && minorName.trim()) {
        const re = new RegExp(minorName.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
        const matches = out.match(re);
        if (matches) count += matches.length;
        out = out.replace(re, "[MINOR_NAME_REDACTED]");
    }
    const phoneRe = /(?:\+?91[\s-]?)?0?[6-9]\d{4}[\s-]?\d{5}\b/g;
    const emailRe = /\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b/g;
    const idRe = /\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/g;
    [
        [phoneRe, "[PHONE_REDACTED]"],
        [emailRe, "[EMAIL_REDACTED]"],
        [idRe, "[GOV_ID_REDACTED]"],
    ].forEach(([re, label]) => {
        const m = out.match(re);
        if (m) count += m.length;
        out = out.replace(re, label);
    });
    return { out, count };
}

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

export default function ChildSafetyTriageView() {
    const [form, setForm] = useState({
        incident_category: "sextortion",
        platform_name: "Instagram",
        minor_age_group: "13-17",
        minor_name: "",
        reporter_role: "parent_or_guardian",
        offending_urls_text: "",
        offender_handles_text: "",
        demanded_amount_inr: 0,
        explicit_media_present: true,
        incident_description: "",
    });
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(null);
    const [activeTab, setActiveTab] = useState("i4c_ncrp_draft");

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handleTriage(e) {
        e.preventDefault();
        setError("");
        const urls = form.offending_urls_text
            .split(/[\n,]+/)
            .map((s) => s.trim())
            .filter(Boolean);
        const handles = form.offender_handles_text
            .split(/[\n,]+/)
            .map((s) => s.trim())
            .filter(Boolean);

        if (urls.length === 0 && handles.length === 0 && !form.incident_description.trim()) {
            setError("Provide at least one offending URL, handle, or non-explicit summary.");
            return;
        }

        const payload = {
            incident_category: form.incident_category,
            platform_name: form.platform_name,
            minor_age_group: form.minor_age_group,
            minor_name: form.minor_name,
            reporter_role: form.reporter_role,
            offending_urls: urls,
            offender_handles: handles,
            demanded_amount_inr: Number(form.demanded_amount_inr) || 0,
            incident_description: form.incident_description,
            explicit_media_present: Boolean(form.explicit_media_present),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/child-safety/triage`, {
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

        const { out: redactedSummary, count: redactionCount } = redactLocalPii(
            form.incident_description,
            form.minor_name
        );
        const hashedUrls = await Promise.all(
            urls.map(async (u) => ({ indicator_type: "url", sha256: await sha256Hex(u) }))
        );
        const hashedHandles = await Promise.all(
            handles.map(async (h) => ({ indicator_type: "handle", sha256: await sha256Hex(h) }))
        );
        const caseId = `SAFE-LOCAL-${Date.now().toString().slice(-6)}`;

        const i4cDraft = [
            `CONFIDENTIAL I4C / NCRP CHILD-SAFETY DRAFT — REF: ${caseId}`,
            `CATEGORY: ${form.incident_category.toUpperCase()} | PLATFORM: ${form.platform_name}`,
            `MINOR AGE GROUP: ${form.minor_age_group} (PII tokens scrubbed: ${redactionCount})`,
            `HASHED URLs: ${hashedUrls.length} | HASHED HANDLES: ${hashedHandles.length}`,
            `REDACTED SUMMARY: ${redactedSummary || "Pending non-explicit summary."}`,
            "EMERGENCY: Call 1098 (CHILDLINE) / 1930 (Cyber Crime) | https://cybercrime.gov.in",
        ].join("\n");

        const stopnciiDraft = [
            `STOPNCII / NCMEC TAKE-IT-DOWN GUIDANCE — REF: ${caseId}`,
            `PLATFORM: ${form.platform_name}`,
            "Do NOT upload explicit media here. Generate a local hash on https://takeitdown.ncmec.org (minors <18) or https://stopncii.org.",
        ].join("\n");

        setResult({
            case_id: caseId,
            category_label: form.incident_category.replace(/_/g, " "),
            privacy_attestation: {
                media_stored: false,
                pii_redaction_count: redactionCount,
                indicators_hashed_sha256: true,
            },
            hashed_urls: hashedUrls,
            hashed_handles: hashedHandles,
            immediate_steps: LOCAL_STEPS,
            support_resources: LOCAL_RESOURCES,
            drafts: {
                i4c_ncrp_draft: i4cDraft,
                stopncii_ncmec_draft: stopnciiDraft,
                html: `<pre>${i4cDraft}\n\n---\n\n${stopnciiDraft}</pre>`,
            },
        });
        setEngineMode("local");
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-violet-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-violet-300">
                        Zero Media Storage • Client/Hash Privacy
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Child-Safety & Sextortion Triage (I4C / NCMEC)
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Privacy-preserving workflow that redacts minor PII, SHA-256 hashes offending URLs/handles without storing explicit media, and drafts StopNCII / I4C takedown notices.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Mode: {engineMode === "backend" ? "FastAPI Live" : "Local Zero-Upload"}
                </span>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {LOCAL_RESOURCES.map((res) => (
                    <a
                        key={res.name}
                        href={res.portal}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-xl border border-violet-500/30 bg-violet-950/15 p-3 text-xs transition hover:border-violet-400"
                    >
                        <div className="font-bold text-white">{res.name}</div>
                        <div className="mt-1 font-mono text-violet-300">{res.contact}</div>
                    </a>
                ))}
            </div>

            <form
                onSubmit={handleTriage}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Incident Category
                        </label>
                        <select
                            value={form.incident_category}
                            onChange={(e) => updateField("incident_category", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="sextortion">Sextortion / Coercion</option>
                            <option value="morphed_imagery">Morphed / Deepfake Imagery</option>
                            <option value="cyberbullying">Severe Cyberbullying</option>
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Platform
                        </label>
                        <input
                            type="text"
                            value={form.platform_name}
                            onChange={(e) => updateField("platform_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Minor's Name (Scrubbed Only)
                        </label>
                        <input
                            type="text"
                            value={form.minor_name}
                            onChange={(e) => updateField("minor_name", e.target.value)}
                            placeholder="Optional — redacted from output"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Offending URLs (Hashed Only)
                        </label>
                        <textarea
                            rows={2}
                            value={form.offending_urls_text}
                            onChange={(e) => updateField("offending_urls_text", e.target.value)}
                            placeholder="One URL per line"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Perpetrator Handles (Hashed Only)
                        </label>
                        <textarea
                            rows={2}
                            value={form.offender_handles_text}
                            onChange={(e) => updateField("offender_handles_text", e.target.value)}
                            placeholder="@handle or ID, one per line"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Extortion Demand (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.demanded_amount_inr}
                            onChange={(e) => updateField("demanded_amount_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Non-Explicit Incident Summary (Do NOT paste explicit media links or personal IDs)
                    </label>
                    <textarea
                        rows={3}
                        value={form.incident_description}
                        onChange={(e) => updateField("incident_description", e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-violet-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
                    >
                        {loading ? "Generating Safe Notice..." : "Redact, Hash & Draft Takedown"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-violet-500/40 bg-violet-950/15 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-violet-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-violet-300">
                                {result.case_id} • {result.privacy_attestation.pii_redaction_count} PII Token(s) Scrubbed
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                Privacy-Preserving Takedown Packet Ready
                            </h3>
                        </div>
                        <div className="flex gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.drafts.i4c_ncrp_draft, `${result.case_id}-i4c.txt`, "text/plain")
                                }
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3 py-1.5 text-xs font-bold text-white"
                            >
                                Download .TXT
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.drafts.html, `${result.case_id}.html`, "text/html")
                                }
                                className="rounded-lg bg-violet-500 px-3 py-1.5 text-xs font-bold text-white"
                            >
                                Download HTML
                            </button>
                        </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                        <button
                            type="button"
                            onClick={() => setActiveTab("i4c_ncrp_draft")}
                            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${activeTab === "i4c_ncrp_draft"
                                    ? "bg-violet-500 text-white"
                                    : "border border-slate-700 bg-slate-950 text-slate-300"
                                }`}
                        >
                            I4C / NCRP Draft
                        </button>
                        <button
                            type="button"
                            onClick={() => setActiveTab("stopncii_ncmec_draft")}
                            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${activeTab === "stopncii_ncmec_draft"
                                    ? "bg-violet-500 text-white"
                                    : "border border-slate-700 bg-slate-950 text-slate-300"
                                }`}
                        >
                            StopNCII / NCMEC Guidance
                        </button>
                    </div>

                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {result.drafts[activeTab]}
                    </pre>

                    <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs">
                        <div className="font-bold uppercase tracking-wider text-emerald-300">
                            Immediate Protective Steps
                        </div>
                        <ol className="list-decimal space-y-1 pl-4 text-slate-200">
                            {result.immediate_steps.map((step, i) => (
                                <li key={i}>{step}</li>
                            ))}
                        </ol>
                    </div>
                </div>
            )}
        </section>
    );
}