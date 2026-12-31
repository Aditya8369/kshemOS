import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_PLAYBOOKS = {
    whatsapp: {
        display_name: "WhatsApp",
        official_recovery_url: "https://faq.whatsapp.com",
        steps: [
            "Open WhatsApp, enter your mobile number, and request a fresh 6-digit SMS code to log out the hijacker.",
            "If Two-Step Verification PIN was set by the attacker, alert contacts via SMS/calls while waiting out the reset timer.",
            "Email support@whatsapp.com with subject 'Lost/Stolen: Please deactivate my account' and your number in +91 format.",
            "After recovery, check Settings -> Linked Devices and log out any unknown desktop/web sessions.",
            "Turn on Two-Step Verification with a strong 6-digit PIN and recovery email.",
        ],
    },
    instagram: {
        display_name: "Instagram",
        official_recovery_url: "https://www.instagram.com/hacked/",
        steps: [
            "Go to https://www.instagram.com/hacked/ and select 'My account was hacked'.",
            "Check email alerts from security@mail.instagram.com to revert unauthorized email/phone changes.",
            "Use Meta's in-app video-selfie verification if password and 2FA were altered.",
            "After recovery, review Accounts Center -> Password and security -> Where you're logged in and drop unknown devices.",
            "Enable authenticator-app 2FA and store backup codes offline.",
        ],
    },
    facebook: {
        display_name: "Facebook",
        official_recovery_url: "https://www.facebook.com/hacked",
        steps: [
            "Visit https://www.facebook.com/hacked and choose 'My account is compromised'.",
            "Use your previously linked phone number or email to complete identity confirmation.",
            "Check emails from security@facebookmail.com to revert email swaps.",
            "Remove unfamiliar sessions inside Accounts Center -> Where you're logged in.",
            "Enable authenticator-app 2FA and audit connected Instagram/third-party apps.",
        ],
    },
};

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

function buildPlanLocally(form) {
    const key = LOCAL_PLAYBOOKS[form.platform] ? form.platform : "whatsapp";
    const playbook = LOCAL_PLAYBOOKS[key];
    const amountStr = Number(form.demanded_amount_inr) > 0
        ? `INR ${Number(form.demanded_amount_inr).toLocaleString("en-IN")}`
        : "emergency money";
    const vpaClause = form.scammer_vpa ? ` to UPI ID '${form.scammer_vpa}'` : "";
    const name = form.victim_name || "Account Owner";
    const caseId = `HIJ-LOCAL-${Date.now().toString().slice(-6)}`;

    const shortSms = `URGENT: My ${playbook.display_name} (${form.hijacked_handle}) is HACKED. Please IGNORE any message asking for ${amountStr}${vpaClause}. It is a scammer, NOT me (${name}). Do not send money or OTPs.`;
    const waBroadcast = `🚨 *ACCOUNT HACKED WARNING — ${name.toUpperCase()}* 🚨\n\nMy *${playbook.display_name}* account (${form.hijacked_handle}) has been compromised.\nIf you receive any message asking for *${amountStr}* via UPI${vpaClause}, *DO NOT PAY*.\n\nCall me directly on my regular number to verify and please screenshot + report the account.`;
    const evidenceText = [
        `NCRP (1930) SOCIAL ACCOUNT HIJACK LOG — REF: ${caseId}`,
        `PLATFORM: ${playbook.display_name}`,
        `VICTIM: ${name}`,
        `HIJACKED HANDLE: ${form.hijacked_handle}`,
        `SCAMMER VPA: ${form.scammer_vpa || "Not captured yet"}`,
        `AMOUNT DEMANDED: ${amountStr}`,
        `FINANCIAL LOSS REPORTED: ${form.contacts_lost_money ? "YES (Call 1930 immediately)" : "Attempted / Prevention"}`,
        `NOTES: ${form.incident_notes || "Attacker impersonating account holder for emergency UPI transfers."}`,
    ].join("\n");

    return {
        case_id: caseId,
        platform_display: playbook.display_name,
        playbook,
        broadcasts: {
            short_sms: shortSms,
            whatsapp_status_broadcast: waBroadcast,
        },
        evidence_log: {
            plain_text: evidenceText,
            html: `<pre>${evidenceText}\n\n---\n\n${waBroadcast}</pre>`,
        },
    };
}

export default function SocialHijackWizardView() {
    const [form, setForm] = useState({
        platform: "whatsapp",
        victim_name: "Priya Deshmukh",
        hijacked_handle: "+91-9822000000",
        scammer_vpa: "emergency.help99@ybl",
        demanded_amount_inr: 15000,
        contacts_lost_money: false,
        incident_notes: "Scammer took over account via forwarded OTP and is messaging contacts for urgent hospital UPI transfers.",
    });
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [copiedKey, setCopiedKey] = useState("");
    const [checkedSteps, setCheckedSteps] = useState({});
    const [plan, setPlan] = useState(() => buildPlanLocally({
        platform: "whatsapp",
        victim_name: "Priya Deshmukh",
        hijacked_handle: "+91-9822000000",
        scammer_vpa: "emergency.help99@ybl",
        demanded_amount_inr: 15000,
        contacts_lost_money: false,
        incident_notes: "Scammer took over account via forwarded OTP and is messaging contacts for urgent hospital UPI transfers.",
    }));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handleGeneratePlan(e) {
        e.preventDefault();
        setError("");
        if (!String(form.hijacked_handle || "").trim()) {
            setError("Enter the hijacked phone number, username, or profile handle.");
            return;
        }

        const payload = {
            ...form,
            demanded_amount_inr: Number(form.demanded_amount_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/social-hijack/plan`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setPlan(await res.json());
                    setEngineMode("backend");
                    setCheckedSteps({});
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

        setPlan(buildPlanLocally(payload));
        setEngineMode("local");
        setCheckedSteps({});
    }

    async function handleCopy(text, key) {
        try {
            await navigator.clipboard.writeText(text);
            setCopiedKey(key);
            setTimeout(() => setCopiedKey(""), 1600);
        } catch {
            setError("Clipboard copy failed.");
        }
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Account Takeover & Emergency UPI Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Instagram / Facebook / WhatsApp Hijack Recovery Wizard
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Follow official recovery steps, broadcast instant friend-warning alerts, and export a 1930 impersonation evidence log.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Wizard: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <form
                onSubmit={handleGeneratePlan}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Compromised Platform
                        </label>
                        <select
                            value={form.platform}
                            onChange={(e) => updateField("platform", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="whatsapp">WhatsApp</option>
                            <option value="instagram">Instagram</option>
                            <option value="facebook">Facebook</option>
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Your Name
                        </label>
                        <input
                            type="text"
                            value={form.victim_name}
                            onChange={(e) => updateField("victim_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Hijacked Number / Handle
                        </label>
                        <input
                            type="text"
                            value={form.hijacked_handle}
                            onChange={(e) => updateField("hijacked_handle", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Scammer UPI VPA (Optional)
                        </label>
                        <input
                            type="text"
                            value={form.scammer_vpa}
                            onChange={(e) => updateField("scammer_vpa", e.target.value)}
                            placeholder="e.g. emergency.help99@ybl"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Amount Demanded (INR)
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
                            checked={Boolean(form.contacts_lost_money)}
                            onChange={(e) => updateField("contacts_lost_money", e.target.checked)}
                            className="h-4 w-4 accent-red-400"
                        />
                        A contact already sent money
                    </label>
                </div>

                <textarea
                    rows={2}
                    value={form.incident_notes}
                    onChange={(e) => updateField("incident_notes", e.target.value)}
                    placeholder="Brief notes (e.g., how takeover occurred or which contacts were messaged)..."
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                />

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Building Plan..." : "Generate Recovery & Broadcast Plan"}
                    </button>
                </div>
            </form>

            {plan && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                                {plan.case_id} • {plan.platform_display}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                Step-by-Step Recovery Checklist
                            </h3>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <a
                                href={plan.playbook.official_recovery_url}
                                target="_blank"
                                rel="noreferrer"
                                className="rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                            >
                                Open Official Recovery Page
                            </a>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(plan.evidence_log.html, `${plan.case_id}-recovery.html`, "text/html")
                                }
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3.5 py-1.5 text-xs font-bold text-white hover:border-cyan-400"
                            >
                                Download 1930 Packet
                            </button>
                        </div>
                    </div>

                    <div className="space-y-2">
                        {plan.playbook.steps.map((step, idx) => (
                            <label
                                key={idx}
                                className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-xs text-slate-200"
                            >
                                <input
                                    type="checkbox"
                                    checked={Boolean(checkedSteps[idx])}
                                    onChange={() =>
                                        setCheckedSteps((prev) => ({ ...prev, [idx]: !prev[idx] }))
                                    }
                                    className="mt-0.5 h-4 w-4 accent-emerald-400"
                                />
                                <span>
                                    <strong className="text-cyan-300">Step {idx + 1}:</strong> {step}
                                </span>
                            </label>
                        ))}
                    </div>

                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        <div className="space-y-2 rounded-xl border border-amber-500/35 bg-amber-950/15 p-4 text-xs">
                            <div className="flex items-center justify-between">
                                <span className="font-bold uppercase tracking-wider text-amber-300">
                                    WhatsApp / Status Broadcast
                                </span>
                                <button
                                    type="button"
                                    onClick={() => handleCopy(plan.broadcasts.whatsapp_status_broadcast, "wa")}
                                    className="rounded bg-amber-500 px-2.5 py-1 text-[11px] font-bold text-slate-950"
                                >
                                    {copiedKey === "wa" ? "Copied!" : "Copy"}
                                </button>
                            </div>
                            <pre className="whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-200">
                                {plan.broadcasts.whatsapp_status_broadcast}
                            </pre>
                        </div>

                        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs">
                            <div className="flex items-center justify-between">
                                <span className="font-bold uppercase tracking-wider text-cyan-300">
                                    Short SMS Warning
                                </span>
                                <button
                                    type="button"
                                    onClick={() => handleCopy(plan.broadcasts.short_sms, "sms")}
                                    className="rounded bg-cyan-500 px-2.5 py-1 text-[11px] font-bold text-slate-950"
                                >
                                    {copiedKey === "sms" ? "Copied!" : "Copy"}
                                </button>
                            </div>
                            <pre className="whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-[11px] text-slate-200">
                                {plan.broadcasts.short_sms}
                            </pre>
                        </div>
                    </div>

                    <div className="space-y-2">
                        <div className="flex items-center justify-between">
                            <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                                1930 / NCRP Impersonation Evidence Log
                            </span>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(plan.evidence_log.plain_text, `${plan.case_id}-1930-log.txt`, "text/plain")
                                }
                                className="rounded border border-slate-700 bg-slate-950 px-3 py-1 text-xs font-semibold text-cyan-300 hover:border-cyan-400"
                            >
                                Download .TXT
                            </button>
                        </div>
                        <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[11px] text-slate-200">
                            {plan.evidence_log.plain_text}
                        </pre>
                    </div>
                </div>
            )}
        </section>
    );
}