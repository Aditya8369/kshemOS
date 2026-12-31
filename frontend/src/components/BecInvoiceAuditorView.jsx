import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_CHECKLIST = [
    "Call the supplier using a pre-verified phone number from your ERP vendor master (never from the email signature).",
    "Require dual-control approval before modifying beneficiary bank account numbers or IFSC codes.",
    "Reject emails where SPF/DKIM/DMARC fail or Reply-To diverges from the From domain.",
    "If funds were wired to a spoofed account, request an immediate RTGS/NEFT recall and call 1930.",
];

const SAMPLE_CASES = [
    {
        label: "Spoofed Domain + Sudden IFSC Change",
        vendor_name: "Bharat Precision Components Pvt Ltd",
        known_vendor_domain: "bharatprecision.in",
        sender_email: "accounts@bharatprecis1on.in",
        reply_to_email: "remittance@bharat-billing-desk.xyz",
        spf_status: "fail",
        dkim_status: "fail",
        dmarc_status: "fail",
        known_account_last4: "4421",
        new_account_number: "918020045112890",
        known_ifsc: "HDFC0001024",
        new_ifsc: "ICIC0004912",
        invoice_number: "INV-2026-8841",
        invoice_amount_inr: 1450000,
        email_body:
            "Urgent payment notice: Our old account is under audit freeze. Please remit overdue invoice INV-2026-8841 via RTGS immediately to our updated bank details. Do not call as CFO is currently travelling.",
    },
    {
        label: "Aligned Vendor Master Invoice",
        vendor_name: "Bharat Precision Components Pvt Ltd",
        known_vendor_domain: "bharatprecision.in",
        sender_email: "accounts@bharatprecision.in",
        reply_to_email: "accounts@bharatprecision.in",
        spf_status: "pass",
        dkim_status: "pass",
        dmarc_status: "pass",
        known_account_last4: "4421",
        new_account_number: "50200012344421",
        known_ifsc: "HDFC0001024",
        new_ifsc: "HDFC0001024",
        invoice_number: "INV-2026-8842",
        invoice_amount_inr: 185000,
        email_body:
            "Please find attached monthly invoice INV-2026-8842 payable as per standard 30-day terms to our existing registered account.",
    },
];

function extractDomain(raw) {
    const s = String(raw || "").trim().toLowerCase();
    if (!s) return "";
    const m = s.match(/@([a-z0-9.-]+\.[a-z]{2,})/);
    return m ? m[1] : s.split("/")[0].split(":")[0];
}

function auditLocally(input) {
    const senderDom = extractDomain(input.sender_email);
    const knownDom = extractDomain(input.known_vendor_domain);
    const replyDom = extractDomain(input.reply_to_email);
    const lowerBody = String(input.email_body || "").toLowerCase();
    const knownIfsc = String(input.known_ifsc || "").trim().toUpperCase();
    const newIfsc = String(input.new_ifsc || "").trim().toUpperCase();
    const newAcc = String(input.new_account_number || "").replace(/\D/g, "");
    const last4 = String(input.known_account_last4 || "").replace(/\D/g, "").slice(-4);

    let score = 0;
    const flags = [];

    if (senderDom && knownDom && senderDom !== knownDom) {
        const normS = senderDom.replace(/1/g, "l").replace(/0/g, "o");
        const normK = knownDom.replace(/1/g, "l").replace(/0/g, "o");
        const isLookalike = normS === normK || senderDom.includes(knownDom.split(".")[0].slice(0, 6));
        score += isLookalike ? 42 : 28;
        flags.push({
            code: isLookalike ? "LOOKALIKE_SUPPLIER_DOMAIN" : "SUPPLIER_DOMAIN_MISMATCH",
            severity: isLookalike ? "critical" : "high",
            title: `Supplier Domain Mismatch (${senderDom} ≠ ${knownDom})`,
            detail: isLookalike
                ? "Sender domain mimics the known ERP vendor master domain."
                : "Sender domain differs from the registered vendor domain.",
        });
    }

    if (replyDom && senderDom && replyDom !== senderDom) {
        score += 32;
        flags.push({
            code: "REPLY_TO_DOMAIN_MISMATCH",
            severity: "critical",
            title: `Reply-To Domain Mismatch (${replyDom} ≠ ${senderDom})`,
            detail: "Replies redirect to an external domain.",
        });
    }

    const failedAuth = ["spf_status", "dkim_status", "dmarc_status"]
        .filter((k) => ["fail", "softfail", "permerror"].includes(String(input[k] || "").toLowerCase()))
        .map((k) => k.replace("_status", "").toUpperCase());
    if (failedAuth.length > 0) {
        score += Math.min(36, 18 + failedAuth.length * 8);
        flags.push({
            code: "EMAIL_AUTH_HEADER_FAILURE",
            severity: "critical",
            title: `Email Authentication Failure (${failedAuth.join(", ")})`,
            detail: "Authentication headers indicate potential sender spoofing.",
        });
    }

    if (knownIfsc && newIfsc && knownIfsc !== newIfsc) {
        const bankChanged = knownIfsc.slice(0, 4) !== newIfsc.slice(0, 4);
        score += bankChanged ? 34 : 20;
        flags.push({
            code: "BENEFICIARY_IFSC_CHANGE",
            severity: bankChanged ? "critical" : "high",
            title: `Beneficiary IFSC Changed (${knownIfsc} → ${newIfsc})`,
            detail: "Requires out-of-band voice callback verification before releasing payment.",
        });
    }

    if (last4 && newAcc && !newAcc.endsWith(last4)) {
        score += 28;
        flags.push({
            code: "BENEFICIARY_ACCOUNT_CHANGE",
            severity: "critical",
            title: `Beneficiary Account Changed (***${last4} → ***${newAcc.slice(-4)})`,
            detail: "Verify via dual-control ERP vendor master workflow.",
        });
    }

    if (/updated bank details|new bank account|audit freeze|rtgs immediately|do not call|please remit to|overdue invoice/.test(lowerBody)) {
        score += 24;
        flags.push({
            code: "BEC_URGENCY_AND_CHANGE_LANGUAGE",
            severity: "high",
            title: "Urgent Payment / Bank-Change Pressure Language",
            detail: "Matches classic Business Email Compromise (BEC) coercion phrasing.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        vendor_name: input.vendor_name || "Unspecified Vendor",
        invoice_number: input.invoice_number || "N/A",
        invoice_amount_inr: Number(input.invoice_amount_inr) || 0,
        auth_headers: {
            spf: input.spf_status || "unknown",
            dkim: input.dkim_status || "unknown",
            dmarc: input.dmarc_status || "unknown",
        },
        risk_score: clamped,
        risk_band: clamped >= 60 ? "critical" : clamped >= 30 ? "high" : "low",
        verdict:
            clamped >= 60
                ? "hold_payment_likely_bec_spoof"
                : clamped >= 30
                    ? "require_out_of_band_callback"
                    : "baseline_checks_passed",
        recommendation:
            clamped >= 60
                ? "HOLD PAYMENT IMMEDIATELY. Verify directly with the supplier on a pre-existing ERP phone number."
                : clamped >= 30
                    ? "Pause invoice release until dual-control approval and voice confirmation are completed."
                    : "No overt spoofing or bank-change anomalies detected.",
        flags,
        verification_checklist: LOCAL_CHECKLIST,
    };
}

export default function BecInvoiceAuditorView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => auditLocally(SAMPLE_CASES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(auditLocally(sample));
        setEngineMode("local");
    }

    async function handleAudit(e) {
        e.preventDefault();
        setError("");
        const payload = {
            ...form,
            invoice_amount_inr: Number(form.invoice_amount_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/bec/audit-invoice`, {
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

        setResult(auditLocally(payload));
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
                        B2B Finance & AP Fraud Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        BEC & Vendor Invoice Bank-Change Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Detect spoofed supplier emails, SPF/DKIM/DMARC failures, lookalike domains, and sudden beneficiary account/IFSC changes before releasing payments.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Auditor: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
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
                onSubmit={handleAudit}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Vendor Name
                        </label>
                        <input
                            type="text"
                            value={form.vendor_name}
                            onChange={(e) => updateField("vendor_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Known ERP Vendor Domain
                        </label>
                        <input
                            type="text"
                            value={form.known_vendor_domain}
                            onChange={(e) => updateField("known_vendor_domain", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Invoice Amount (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.invoice_amount_inr}
                            onChange={(e) => updateField("invoice_amount_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Sender Email (From)
                        </label>
                        <input
                            type="text"
                            value={form.sender_email}
                            onChange={(e) => updateField("sender_email", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Reply-To Email
                        </label>
                        <input
                            type="text"
                            value={form.reply_to_email}
                            onChange={(e) => updateField("reply_to_email", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                        {["spf_status", "dkim_status", "dmarc_status"].map((k) => (
                            <div key={k}>
                                <label className="block text-[10px] font-semibold uppercase text-slate-400">
                                    {k.replace("_status", "")}
                                </label>
                                <select
                                    value={form[k]}
                                    onChange={(e) => updateField(k, e.target.value)}
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-1.5 py-2 text-[11px] text-white"
                                >
                                    <option value="pass">pass</option>
                                    <option value="fail">fail</option>
                                    <option value="softfail">softfail</option>
                                    <option value="none">none</option>
                                </select>
                            </div>
                        ))}
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Known ERP IFSC
                        </label>
                        <input
                            type="text"
                            value={form.known_ifsc}
                            onChange={(e) => updateField("known_ifsc", e.target.value.toUpperCase())}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Requested New IFSC
                        </label>
                        <input
                            type="text"
                            value={form.new_ifsc}
                            onChange={(e) => updateField("new_ifsc", e.target.value.toUpperCase())}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                        <div>
                            <label className="block text-[10px] font-semibold uppercase text-slate-400">
                                ERP Last 4
                            </label>
                            <input
                                type="text"
                                maxLength={4}
                                value={form.known_account_last4}
                                onChange={(e) => updateField("known_account_last4", e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-xs text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[10px] font-semibold uppercase text-slate-400">
                                New A/C No.
                            </label>
                            <input
                                type="text"
                                value={form.new_account_number}
                                onChange={(e) => updateField("new_account_number", e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-xs text-white"
                            />
                        </div>
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Email Body Text
                    </label>
                    <textarea
                        rows={3}
                        value={form.email_body}
                        onChange={(e) => updateField("email_body", e.target.value)}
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
                        {loading ? "Auditing Invoice..." : "Audit Vendor Email & Bank Change"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                BEC Fraud Risk Score ({result.vendor_name} • {result.invoice_number})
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
                        <div className="font-mono text-xs text-slate-300">
                            SPF: <strong>{result.auth_headers.spf}</strong> • DKIM:{" "}
                            <strong>{result.auth_headers.dkim}</strong> • DMARC:{" "}
                            <strong>{result.auth_headers.dmarc}</strong>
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
                            Finance AP Verification Checklist
                        </div>
                        <ul className="list-disc space-y-1 pl-4 text-slate-200">
                            {result.verification_checklist.map((item, idx) => (
                                <li key={idx}>{item}</li>
                            ))}
                        </ul>
                    </div>
                </div>
            )}
        </section>
    );
}