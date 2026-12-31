import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_CHECKLIST = [
    "Attach the bank SMS/email debit alert showing exact timestamp, UTR/RRN, and amount.",
    "Include the 1930 / NCRP acknowledgement number or Police e-FIR copy.",
    "Save the bank's official Dispute Ticket ID and timestamped acknowledgement email.",
    "For cyber-insurance claims, include the policy number, FIR/NCRP copy, and bank response letter.",
    "If unresolved after 30 days, escalate directly on RBI CMS (https://cms.rbi.org.in).",
];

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

function addWorkingDays(dateObj, days) {
    const d = new Date(dateObj.getTime());
    let added = 0;
    while (added < days) {
        d.setDate(d.getDate() + 1);
        const wd = d.getDay();
        if (wd !== 0 && wd !== 6) added += 1;
    }
    return d;
}

function compileLocally(form) {
    const txnDt = form.transaction_timestamp_iso ? new Date(form.transaction_timestamp_iso) : new Date();
    const repDt = form.reported_timestamp_iso ? new Date(form.reported_timestamp_iso) : new Date();
    const d3 = addWorkingDays(txnDt, 3);
    const d7 = addWorkingDays(txnDt, 7);

    let windowLabel = "Reported within 3 working days (Zero Liability window)";
    let category = "zero_liability";
    if (form.shared_credentials_or_otp) {
        category = "negligence_review_required";
        windowLabel = "Customer-shared OTP / credentials noted";
    } else if (repDt > d7) {
        category = "beyond_7_working_days";
        windowLabel = "Reported beyond 7 working days";
    } else if (repDt > d3) {
        category = "limited_liability_4_to_7_days";
        windowLabel = "Reported within 4–7 working days (Limited Liability window)";
    }

    const utrs = String(form.utrs_text || "")
        .split(/[\n,]+/)
        .map((u) => u.trim().toUpperCase())
        .filter(Boolean);
    const packetId = `CBK-LOCAL-${Date.now().toString().slice(-6)}`;
    const amt = Number(form.disputed_amount_inr) || 0;
    const last4 = String(form.account_or_card_last4 || "XXXX").slice(-4);

    const bankLetter = [
        `FORMAL DISPUTE & ZERO-LIABILITY LETTER — REF: ${packetId}`,
        `TO: Nodal Officer, ${form.bank_name} (${form.branch_or_nodal_email || "nodal@bank.example"})`,
        `FROM: ${form.account_holder_name} | A/C/Card ending ${last4}`,
        `AMOUNT: INR ${amt.toLocaleString("en-IN")} via ${form.payment_channel}`,
        `UTR / RRN(s): ${utrs.join(", ") || "Pending"}`,
        `NCRP / 1930 ACK: ${form.ncrp_1930_ack || "Pending"} | FIR: ${form.fir_number || "N/A"}`,
        `LIABILITY WINDOW: ${windowLabel} (RBI/2017-18/15 dated July 6, 2017)`,
        `SUMMARY: ${form.incident_description || "Unauthorised electronic transaction reported promptly."}`,
    ].join("\n");

    const ombudsmanDraft = [
        `RBI INTEGRATED OMBUDSMAN (CMS) ESCALATION — REF: ${packetId}`,
        "PORTAL: https://cms.rbi.org.in",
        `BANK: ${form.bank_name} | AMOUNT: INR ${amt.toLocaleString("en-IN")}`,
        `1930 ACK: ${form.ncrp_1930_ack || "Pending"} | UTR(s): ${utrs.join(", ") || "Pending"}`,
        `STATUS: ${windowLabel}. Requesting reversal with applicable interest.`,
    ].join("\n");

    const insuranceCover = [
        `CYBER INSURANCE CLAIM COVER — REF: ${packetId}`,
        `INSURER: ${form.cyber_insurance_provider || "Unspecified"} | POLICY: ${form.cyber_insurance_policy_no || "Pending"}`,
        `INSURED: ${form.account_holder_name} | CLAIM: INR ${amt.toLocaleString("en-IN")}`,
        `1930 ACK: ${form.ncrp_1930_ack || "Pending"} | FIR: ${form.fir_number || "Pending"}`,
    ].join("\n");

    return {
        packet_id: packetId,
        liability_assessment: { category, window_label: windowLabel },
        checklist: LOCAL_CHECKLIST,
        documents: {
            bank_dispute_letter: bankLetter,
            rbi_ombudsman_draft: ombudsmanDraft,
            cyber_insurance_packet: insuranceCover,
            html: `<pre>${bankLetter}\n\n---\n\n${ombudsmanDraft}\n\n---\n\n${insuranceCover}</pre>`,
        },
    };
}

export default function ChargebackPackagerView() {
    const nowIso = new Date().toISOString().slice(0, 16);
    const txnIso = new Date(Date.now() - 6 * 3600 * 1000).toISOString().slice(0, 16);

    const [form, setForm] = useState({
        account_holder_name: "Aditya Mahajan",
        bank_name: "HDFC Bank",
        account_or_card_last4: "4421",
        branch_or_nodal_email: "pno@hdfcbank.com",
        customer_email: "aditya@example.com",
        customer_phone: "+91-9822000000",
        transaction_timestamp_iso: txnIso,
        reported_timestamp_iso: nowIso,
        disputed_amount_inr: 45000,
        utrs_text: "636411220488\n636411220489",
        payment_channel: "UPI",
        ncrp_1930_ack: "3261231004512",
        fir_number: "",
        cyber_insurance_provider: "",
        cyber_insurance_policy_no: "",
        shared_credentials_or_otp: false,
        incident_description: "Two unauthorised UPI debits occurred without my consent. Reported to 1930 immediately.",
    });
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [activeTab, setActiveTab] = useState("bank_dispute_letter");
    const [result, setResult] = useState(() => compileLocally(form));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handleCompile(e) {
        e.preventDefault();
        setError("");
        const payload = {
            ...form,
            disputed_amount_inr: Number(form.disputed_amount_inr) || 0,
            utr_references: String(form.utrs_text || "")
                .split(/[\n,]+/)
                .map((u) => u.trim())
                .filter(Boolean),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/chargeback/compile`, {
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

        setResult(compileLocally(form));
        setEngineMode("local");
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        RBI 2017 Zero-Liability & Ombudsman
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Bank Dispute & Chargeback Packager
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Compile RBI Zero-Liability notification letters, Ombudsman (CMS) escalations, and cyber-insurance claim packets with UTRs and 1930 acknowledgements.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Mode: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <form
                onSubmit={handleCompile}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <input
                        type="text"
                        value={form.account_holder_name}
                        onChange={(e) => updateField("account_holder_name", e.target.value)}
                        placeholder="Account Holder Name"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.bank_name}
                        onChange={(e) => updateField("bank_name", e.target.value)}
                        placeholder="Bank Name"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.branch_or_nodal_email}
                        onChange={(e) => updateField("branch_or_nodal_email", e.target.value)}
                        placeholder="Nodal Officer Email"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="number"
                        min={0}
                        value={form.disputed_amount_inr}
                        onChange={(e) => updateField("disputed_amount_inr", e.target.value)}
                        placeholder="Disputed Amount (INR)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.ncrp_1930_ack}
                        onChange={(e) => updateField("ncrp_1930_ack", e.target.value)}
                        placeholder="1930 / NCRP Ack Number"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.fir_number}
                        onChange={(e) => updateField("fir_number", e.target.value)}
                        placeholder="FIR Number (Optional)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="datetime-local"
                        value={form.transaction_timestamp_iso}
                        onChange={(e) => updateField("transaction_timestamp_iso", e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="datetime-local"
                        value={form.reported_timestamp_iso}
                        onChange={(e) => updateField("reported_timestamp_iso", e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <select
                        value={form.payment_channel}
                        onChange={(e) => updateField("payment_channel", e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    >
                        <option value="UPI">UPI</option>
                        <option value="IMPS">IMPS</option>
                        <option value="NEFT">NEFT</option>
                        <option value="RTGS">RTGS</option>
                        <option value="Credit/Debit Card">Credit / Debit Card</option>
                        <option value="NetBanking">NetBanking</option>
                    </select>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <textarea
                        rows={2}
                        value={form.utrs_text}
                        onChange={(e) => updateField("utrs_text", e.target.value)}
                        placeholder="UTR / RRN numbers (one per line or comma-separated)"
                        className="rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-white"
                    />
                    <textarea
                        rows={2}
                        value={form.incident_description}
                        onChange={(e) => updateField("incident_description", e.target.value)}
                        placeholder="Brief incident description..."
                        className="rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                    />
                </div>

                <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-200">
                    <input
                        type="checkbox"
                        checked={Boolean(form.shared_credentials_or_otp)}
                        onChange={(e) => updateField("shared_credentials_or_otp", e.target.checked)}
                        className="h-4 w-4 accent-cyan-400"
                    />
                    OTP / PIN / Credentials were shared (changes RBI liability framing)
                </label>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Compiling..." : "Compile Dispute & Claim Packet"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/15 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                                {result.packet_id} • {result.liability_assessment.window_label}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                Dispute & Claim Packet Ready
                            </h3>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <a
                                href="https://cms.rbi.org.in"
                                target="_blank"
                                rel="noreferrer"
                                className="rounded-lg border border-cyan-500/40 bg-slate-950 px-3 py-1.5 text-xs font-bold text-cyan-300 hover:border-cyan-400"
                            >
                                Open RBI CMS
                            </a>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.documents[activeTab], `${result.packet_id}-${activeTab}.txt`, "text/plain")
                                }
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3 py-1.5 text-xs font-bold text-white"
                            >
                                Download .TXT
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.documents.html, `${result.packet_id}.html`, "text/html")
                                }
                                className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-bold text-slate-950"
                            >
                                Download Full HTML
                            </button>
                        </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                        {[
                            { key: "bank_dispute_letter", label: "Bank Zero-Liability Letter" },
                            { key: "rbi_ombudsman_draft", label: "RBI Ombudsman (CMS)" },
                            { key: "cyber_insurance_packet", label: "Cyber Insurance Cover" },
                        ].map((tab) => (
                            <button
                                key={tab.key}
                                type="button"
                                onClick={() => setActiveTab(tab.key)}
                                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${activeTab === tab.key
                                        ? "bg-cyan-500 text-slate-950"
                                        : "border border-slate-700 bg-slate-950 text-slate-300"
                                    }`}
                            >
                                {tab.label}
                            </button>
                        ))}
                    </div>

                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {result.documents[activeTab]}
                    </pre>
                </div>
            )}
        </section>
    );
}