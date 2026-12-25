import { useState } from "react";
import {
    SAMPLE_TASK_SCAMS,
    analyzeTaskScamLocally,
} from "../taskScamRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const FUNNEL_STAGE_STEPS = [
    { key: "stage_1_initial_lure", label: "1. Micro-Task Lure" },
    { key: "stage_2_telegram_pivot", label: "2. Telegram Pivot" },
    { key: "stage_3_prepaid_recharge", label: "3. Prepaid Recharge" },
    { key: "stage_4_withdrawal_extortion", label: "4. Withdrawal Lock" },
];

export default function TaskScamAnalyzer() {
    const initial = SAMPLE_TASK_SCAMS[0];
    const [messageText, setMessageText] = useState(initial.message_text);
    const [telegramHandle, setTelegramHandle] = useState(initial.telegram_handle);
    const [claimedBrand, setClaimedBrand] = useState(initial.claimed_brand);
    const [promisedDailyInr, setPromisedDailyInr] = useState(
        initial.promised_daily_inr
    );
    const [alreadyPaidInr, setAlreadyPaidInr] = useState(initial.already_paid_inr);
    const [nextDepositInr, setNextDepositInr] = useState(
        initial.next_deposit_asked_inr
    );
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        analyzeTaskScamLocally({
            messageText: initial.message_text,
            telegramHandle: initial.telegram_handle,
            claimedBrand: initial.claimed_brand,
            promisedDailyInr: initial.promised_daily_inr,
            alreadyPaidInr: initial.already_paid_inr,
            nextDepositAskedInr: initial.next_deposit_asked_inr,
        })
    );

    function applySample(sample) {
        setMessageText(sample.message_text);
        setTelegramHandle(sample.telegram_handle);
        setClaimedBrand(sample.claimed_brand);
        setPromisedDailyInr(sample.promised_daily_inr);
        setAlreadyPaidInr(sample.already_paid_inr);
        setNextDepositInr(sample.next_deposit_asked_inr);
        setError("");
        setResult(
            analyzeTaskScamLocally({
                messageText: sample.message_text,
                telegramHandle: sample.telegram_handle,
                claimedBrand: sample.claimed_brand,
                promisedDailyInr: sample.promised_daily_inr,
                alreadyPaidInr: sample.already_paid_inr,
                nextDepositAskedInr: sample.next_deposit_asked_inr,
            })
        );
        setEngineMode("local");
    }

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");

        const payload = {
            message_text: messageText,
            telegram_handle: telegramHandle,
            claimed_brand: claimedBrand,
            promised_daily_inr: Number(promisedDailyInr) || 0,
            already_paid_inr: Number(alreadyPaidInr) || 0,
            next_deposit_asked_inr: Number(nextDepositInr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/task-scam/analyze`, {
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

        try {
            setResult(
                analyzeTaskScamLocally({
                    messageText: payload.message_text,
                    telegramHandle: payload.telegram_handle,
                    claimedBrand: payload.claimed_brand,
                    promisedDailyInr: payload.promised_daily_inr,
                    alreadyPaidInr: payload.already_paid_inr,
                    nextDepositAskedInr: payload.next_deposit_asked_inr,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Unable to analyze job-offer message.");
        }
    }

    const score = result?.risk_score ?? 0;
    const badgeClass =
        score >= 70
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 40
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Multi-Stage Advance-Fee Classifier
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Fake Job & Telegram Task Scam Funnel Analyzer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Detect micro-task recruitment lures, Telegram receptionist pivots, cloned brand names, and escalating VIP recharge traps.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Classifier: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_TASK_SCAMS.map((sample) => (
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
                onSubmit={handleAnalyze}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Job Offer / Telegram Chat / Recharge Notice Text
                    </label>
                    <textarea
                        rows={3}
                        value={messageText}
                        onChange={(e) => setMessageText(e.target.value)}
                        placeholder="Paste WhatsApp job message or Telegram task recharge instructions..."
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Telegram Bot / HR Handle
                        </label>
                        <input
                            type="text"
                            value={telegramHandle}
                            onChange={(e) => setTelegramHandle(e.target.value)}
                            placeholder="@Booking_HR_Desk_Bot"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Brand / Platform
                        </label>
                        <input
                            type="text"
                            value={claimedBrand}
                            onChange={(e) => setClaimedBrand(e.target.value)}
                            placeholder="e.g. Booking.com / YouTube"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Promised Daily Income (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={promisedDailyInr}
                            onChange={(e) => setPromisedDailyInr(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Already Paid / Recharged (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={alreadyPaidInr}
                            onChange={(e) => setAlreadyPaidInr(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Next Deposit Demanded (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={nextDepositInr}
                            onChange={(e) => setNextDepositInr(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Scoring Funnel..." : "Analyze Task Funnel"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Task Scam Funnel Risk Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                        {FUNNEL_STAGE_STEPS.map((step) => {
                            const hit = result.detected_stages.includes(step.key);
                            return (
                                <div
                                    key={step.key}
                                    className={`rounded-xl border p-3 text-center text-xs font-bold ${hit
                                            ? "border-red-500/60 bg-red-950/35 text-red-200"
                                            : "border-slate-800 bg-slate-950/50 text-slate-500"
                                        }`}
                                >
                                    {step.label}
                                </div>
                            );
                        })}
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2.5">
                            {result.flags.map((flag) => (
                                <li
                                    key={flag.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-slate-100">
                                            {flag.title}
                                        </span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                            {flag.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-xs text-slate-400">{flag.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}