import { useState } from "react";
import {
    SAMPLE_LOAN_CASES,
    auditLoanHarassmentLocally,
} from "../loanAppRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function downloadBrief(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
}

export default function LoanHarassmentAuditor() {
    const initial = SAMPLE_LOAN_CASES[0];
    const [lenderName, setLenderName] = useState(initial.app_or_lender_name);
    const [messageText, setMessageText] = useState(initial.message_text);
    const [recoveryContact, setRecoveryContact] = useState(initial.recovery_contact);
    const [claimedCor, setClaimedCor] = useState(initial.claimed_rbi_cor);
    const [disputedAmount, setDisputedAmount] = useState(initial.disputed_amount_inr);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [bundle, setBundle] = useState(() =>
        auditLoanHarassmentLocally({
            appOrLenderName: initial.app_or_lender_name,
            messageText: initial.message_text,
            recoveryContact: initial.recovery_contact,
            claimedRbiCor: initial.claimed_rbi_cor,
            disputedAmountInr: initial.disputed_amount_inr,
        })
    );

    function applySample(sample) {
        setLenderName(sample.app_or_lender_name);
        setMessageText(sample.message_text);
        setRecoveryContact(sample.recovery_contact);
        setClaimedCor(sample.claimed_rbi_cor);
        setDisputedAmount(sample.disputed_amount_inr);
        setError("");
        setBundle(
            auditLoanHarassmentLocally({
                appOrLenderName: sample.app_or_lender_name,
                messageText: sample.message_text,
                recoveryContact: sample.recovery_contact,
                claimedRbiCor: sample.claimed_rbi_cor,
                disputedAmountInr: sample.disputed_amount_inr,
            })
        );
        setEngineMode("local");
    }

    async function handleAudit(e) {
        e.preventDefault();
        setError("");

        const payload = {
            app_or_lender_name: lenderName,
            message_text: messageText,
            recovery_contact: recoveryContact,
            claimed_rbi_cor: claimedCor,
            disputed_amount_inr: Number(disputedAmount) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/loan-guard/audit`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setBundle(await res.json());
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

        try {
            setBundle(
                auditLoanHarassmentLocally({
                    appOrLenderName: payload.app_or_lender_name,
                    messageText: payload.message_text,
                    recoveryContact: payload.recovery_contact,
                    claimedRbiCor: payload.claimed_rbi_cor,
                    disputedAmountInr: payload.disputed_amount_inr,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Audit failed.");
        }
    }

    const report = bundle?.report;
    const score = report?.risk_score ?? 0;
    const badgeStyle =
        score >= 70
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 40
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        RBI Sachet & 1930 Escalation Compiler
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Loan App Harassment & Lender Legitimacy Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Check claimed NBFCs against regulated patterns, map coercive recovery messages to IT Act / BNS provisions, and export an escalation brief.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Auditor: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_LOAN_CASES.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleAudit}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Loan App / Claimed NBFC Name
                        </label>
                        <input
                            type="text"
                            value={lenderName}
                            onChange={(e) => setLenderName(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed RBI CoR (Optional)
                        </label>
                        <input
                            type="text"
                            value={claimedCor}
                            onChange={(e) => setClaimedCor(e.target.value)}
                            placeholder="e.g. B-13.01234"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Recovery Phone / WhatsApp / UPI
                        </label>
                        <input
                            type="text"
                            value={recoveryContact}
                            onChange={(e) => setRecoveryContact(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Demanded Amount (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={disputedAmount}
                            onChange={(e) => setDisputedAmount(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Harassment / Recovery Notice Message Excerpt
                    </label>
                    <textarea
                        rows={3}
                        value={messageText}
                        onChange={(e) => setMessageText(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Auditing..." : "Audit Lender & Generate Brief"}
                    </button>
                </div>
            </form>

            {report && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <span className="font-mono text-xs text-cyan-300">
                                {report.brief_id}
                            </span>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {report.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {report.risk_band} risk
                                </span>
                            </div>
                        </div>

                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadBrief(
                                        JSON.stringify(report, null, 2),
                                        `${report.brief_id}.json`,
                                        "application/json"
                                    )
                                }
                                className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                            >
                                Download JSON
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadBrief(
                                        bundle.html,
                                        `${report.brief_id}.html`,
                                        "text/html"
                                    )
                                }
                                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                Export Sachet / 1930 Brief (HTML)
                            </button>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-xs text-slate-200">
                        <div className="font-bold uppercase tracking-wider text-amber-300">
                            Lender Status: {report.lender_status.replace(/_/g, " ")}
                        </div>
                        <p className="mt-1 text-slate-300">{report.lender_note}</p>
                        <p className="mt-2 font-medium text-white">{report.recommendation}</p>
                    </div>

                    {report.offence_findings.length > 0 && (
                        <ul className="space-y-2.5">
                            {report.offence_findings.map((finding) => (
                                <li
                                    key={finding.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <span className="font-semibold text-white">
                                            {finding.title}
                                        </span>
                                        <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono text-[10px] uppercase text-red-300">
                                            {finding.severity}
                                        </span>
                                    </div>
                                    <div className="mt-1.5 text-cyan-300">
                                        Statutes: {finding.statutes.join(" • ")}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}