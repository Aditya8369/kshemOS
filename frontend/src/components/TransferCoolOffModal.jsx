import { useEffect, useState } from "react";
import {
    evaluateTransferCoolOffLocally,
    formatCountdownClock,
} from "../cooloffRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function TransferCoolOffModal({
    isOpen = true,
    onClose,
    onTransferResolved,
}) {
    const [amountInr, setAmountInr] = useState(185000);
    const [beneficiaryName, setBeneficiaryName] = useState(
        "Supreme Court Verification Escrow"
    );
    const [beneficiaryAccount, setBeneficiaryAccount] = useState("918020045112890");
    const [transferReason, setTransferReason] = useState(
        "Urgent RBI clearance deposit requested on call"
    );

    const [isFirstTime, setIsFirstTime] = useState(true);
    const [onActiveCall, setOnActiveCall] = useState(true);
    const [instructedUrgency, setInstructedUrgency] = useState(true);
    const [askedSecrecy, setAskedSecrecy] = useState(true);
    const [liquidatingFd, setLiquidatingFd] = useState(false);

    const [session, setSession] = useState(null);
    const [secondsLeft, setSecondsLeft] = useState(0);
    const [checkedReflections, setCheckedReflections] = useState({});
    const [guardianName, setGuardianName] = useState("Aarav Sharma");
    const [guardianPhone, setGuardianPhone] = useState("+91-9820112233");
    const [guardianConfirmed, setGuardianConfirmed] = useState(false);
    const [notUnderVideoPressure, setNotUnderVideoPressure] = useState(false);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!session?.enforce_cooloff || secondsLeft <= 0) return undefined;
        const timer = window.setInterval(() => {
            setSecondsLeft((prev) => Math.max(0, prev - 1));
        }, 1000);
        return () => window.clearInterval(timer);
    }, [session, secondsLeft]);

    if (!isOpen) return null;

    async function handleAssessTransfer(e) {
        e.preventDefault();
        setError("");
        setCheckedReflections({});
        setGuardianConfirmed(false);

        const payload = {
            amount_inr: Number(amountInr) || 0,
            beneficiary_name: beneficiaryName,
            beneficiary_vpa_or_account: beneficiaryAccount,
            is_first_time_beneficiary: isFirstTime,
            on_active_call: onActiveCall,
            instructed_urgency: instructedUrgency,
            asked_for_secrecy: askedSecrecy,
            liquidating_savings_or_fd: liquidatingFd,
            transfer_reason: transferReason,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/cooloff/evaluate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    const data = await res.json();
                    setSession(data);
                    setSecondsLeft(data.cooloff_duration_seconds || 0);
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        const localSession = evaluateTransferCoolOffLocally({
            amountInr: payload.amount_inr,
            beneficiaryName: payload.beneficiary_name,
            beneficiaryVpaOrAccount: payload.beneficiary_vpa_or_account,
            isFirstTimeBeneficiary: payload.is_first_time_beneficiary,
            onActiveCall: payload.on_active_call,
            instructedUrgency: payload.instructed_urgency,
            askedForSecrecy: payload.asked_for_secrecy,
            liquidatingSavingsOrFd: payload.liquidating_savings_or_fd,
            transferReason: payload.transfer_reason,
        });
        setSession(localSession);
        setSecondsLeft(localSession.cooloff_duration_seconds);
        setEngineMode("local");
    }

    async function handleOneClickGuardianCheck() {
        if (!session) return;
        setError("");

        if (API_BASE && engineMode === "backend") {
            try {
                const res = await fetch(
                    `${API_BASE}/api/cooloff/${encodeURIComponent(session.session_id)}/guardian-check`,
                    {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            guardian_name: guardianName,
                            guardian_phone: guardianPhone,
                        }),
                    }
                );
                if (res.ok) {
                    const updated = await res.json();
                    setSession(updated);
                    return;
                }
            } catch {
                // Fall back to local state update
            }
        }

        setSession((prev) => ({
            ...prev,
            guardian_check_status: "ping_dispatched",
            guardian_contact: {
                name: guardianName,
                phone: guardianPhone,
                dispatched_at: new Date().toISOString(),
                summary_sent: `KshemOS Cool-Off Alert: Transfer of INR ${prev.amount_inr.toLocaleString(
                    "en-IN"
                )} to ${prev.beneficiary_name} held for 5-minute family verification.`,
            },
        }));
    }

    async function handleResolve(action) {
        if (!session) return;
        setError("");

        if (
            action === "proceed" &&
            session.risk_band === "critical" &&
            !guardianConfirmed
        ) {
            setError(
                "Confirm that you spoke with your trusted guardian before releasing a critical-risk transfer."
            );
            return;
        }

        if (API_BASE && engineMode === "backend") {
            try {
                const res = await fetch(
                    `${API_BASE}/api/cooloff/${encodeURIComponent(session.session_id)}/resolve`,
                    {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            action,
                            guardian_confirmed: guardianConfirmed,
                        }),
                    }
                );
                if (res.ok) {
                    const resolved = await res.json();
                    setSession(resolved);
                    onTransferResolved?.(resolved);
                    return;
                }
            } catch {
                // Fall back to local resolution
            }
        }

        const resolvedLocal = {
            ...session,
            decision:
                action === "abort" ? "aborted_by_user" : "released_after_reflection",
            guardian_check_status: guardianConfirmed
                ? "verified"
                : session.guardian_check_status,
            resolved_at: new Date().toISOString(),
        };
        setSession(resolvedLocal);
        onTransferResolved?.(resolvedLocal);
    }

    const allReflectionsAck =
        session?.reflection_prompts?.every((_, idx) => checkedReflections[idx]) ??
        false;

    const canProceed =
        !session?.enforce_cooloff ||
        (secondsLeft === 0 &&
            allReflectionsAck &&
            (session.risk_band !== "critical" || guardianConfirmed));

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
            <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-6 text-slate-100 shadow-2xl">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                    <div>
                        <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                            Pre-Transfer Coercion Circuit Breaker
                        </span>
                        <h2 className="mt-1 text-xl font-bold text-white">
                            High-Value Transfer “Cool-Off” Protection Gate
                        </h2>
                    </div>
                    <div className="flex items-center gap-2">
                        <span className="rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-xs text-slate-300">
                            {engineMode === "backend" ? "FastAPI Policy" : "Client Gate"}
                        </span>
                        {onClose && (
                            <button
                                type="button"
                                onClick={onClose}
                                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:bg-slate-800"
                            >
                                Close
                            </button>
                        )}
                    </div>
                </div>

                <form onSubmit={handleAssessTransfer} className="mt-5 space-y-4">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Transfer Amount (INR)
                            </label>
                            <input
                                type="number"
                                min={1}
                                value={amountInr}
                                onChange={(e) => setAmountInr(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Beneficiary Name
                            </label>
                            <input
                                type="text"
                                value={beneficiaryName}
                                onChange={(e) => setBeneficiaryName(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Account / VPA
                            </label>
                            <input
                                type="text"
                                value={beneficiaryAccount}
                                onChange={(e) => setBeneficiaryAccount(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div className="sm:col-span-3">
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Stated Purpose / Caller Instruction
                            </label>
                            <input
                                type="text"
                                value={transferReason}
                                onChange={(e) => setTransferReason(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                            />
                        </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                        {[
                            {
                                label: "First-time beneficiary",
                                checked: isFirstTime,
                                toggle: () => setIsFirstTime((v) => !v),
                            },
                            {
                                label: "Currently on an active call",
                                checked: onActiveCall,
                                toggle: () => setOnActiveCall((v) => !v),
                            },
                            {
                                label: "Caller demanded immediate urgency",
                                checked: instructedUrgency,
                                toggle: () => setInstructedUrgency((v) => !v),
                            },
                            {
                                label: "Told not to inform family/bank",
                                checked: askedSecrecy,
                                toggle: () => setAskedSecrecy((v) => !v),
                            },
                            {
                                label: "Breaking FD / emergency savings",
                                checked: liquidatingFd,
                                toggle: () => setLiquidatingFd((v) => !v),
                            },
                        ].map((item) => (
                            <button
                                key={item.label}
                                type="button"
                                onClick={item.toggle}
                                className={`flex items-center gap-2.5 rounded-xl border p-3 text-left text-xs font-medium transition ${item.checked
                                        ? "border-amber-500/60 bg-amber-950/25 text-amber-100"
                                        : "border-slate-800 bg-slate-950/70 text-slate-400"
                                    }`}
                            >
                                <span
                                    className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border text-[10px] font-bold ${item.checked
                                            ? "border-amber-400 bg-amber-500 text-slate-950"
                                            : "border-slate-600 text-transparent"
                                        }`}
                                >
                                    ✓
                                </span>
                                <span>{item.label}</span>
                            </button>
                        ))}
                    </div>

                    <div className="flex justify-end">
                        <button
                            type="submit"
                            disabled={loading}
                            className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                        >
                            {loading ? "Evaluating..." : "Run Pre-Transfer Safety Check"}
                        </button>
                    </div>
                </form>

                {session && (
                    <div className="mt-6 space-y-5 border-t border-slate-800 pt-5">
                        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-red-500/40 bg-red-950/25 p-5">
                            <div>
                                <div className="text-xs font-bold uppercase tracking-wider text-red-300">
                                    Coercion Risk Score: {session.risk_score}/100 ({session.risk_band})
                                </div>
                                <p className="mt-1 text-sm font-semibold text-white">
                                    {session.advisory}
                                </p>
                            </div>

                            {session.enforce_cooloff && (
                                <div className="rounded-xl border border-amber-400/40 bg-slate-950 px-4 py-2.5 text-center">
                                    <div className="text-[10px] uppercase tracking-wider text-slate-400">
                                        Reflection Timer
                                    </div>
                                    <div className="font-mono text-2xl font-extrabold text-amber-300">
                                        {formatCountdownClock(secondsLeft)}
                                    </div>
                                </div>
                            )}
                        </div>

                        {session.enforce_cooloff && (
                            <>
                                <div className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-950/80 p-4">
                                    <div className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                                        Mandatory 5-Minute Self-Reflection Checklist (Acknowledge All)
                                    </div>
                                    {session.reflection_prompts.map((prompt, idx) => (
                                        <label
                                            key={idx}
                                            className="flex cursor-pointer items-start gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs text-slate-200"
                                        >
                                            <input
                                                type="checkbox"
                                                checked={Boolean(checkedReflections[idx])}
                                                onChange={() =>
                                                    setCheckedReflections((prev) => ({
                                                        ...prev,
                                                        [idx]: !prev[idx],
                                                    }))
                                                }
                                                className="mt-0.5 h-4 w-4 accent-cyan-400"
                                            />
                                            <span>{prompt}</span>
                                        </label>
                                    ))}
                                </div>

                                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-950/80 p-4">
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <span className="text-xs font-bold uppercase tracking-wider text-amber-300">
                                            One-Click Trusted Guardian Verification Check
                                        </span>
                                        <span className="font-mono text-xs text-slate-400">
                                            Status: {session.guardian_check_status}
                                        </span>
                                    </div>

                                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                                        <input
                                            type="text"
                                            value={guardianName}
                                            onChange={(e) => setGuardianName(e.target.value)}
                                            placeholder="Guardian Name"
                                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                                        />
                                        <input
                                            type="text"
                                            value={guardianPhone}
                                            onChange={(e) => setGuardianPhone(e.target.value)}
                                            placeholder="Guardian Phone"
                                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-white"
                                        />
                                        <button
                                            type="button"
                                            onClick={handleOneClickGuardianCheck}
                                            className="rounded-lg bg-amber-400 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-300"
                                        >
                                            Send One-Click Verification Ping
                                        </button>
                                    </div>

                                    {session.guardian_contact && (
                                        <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5 text-xs text-emerald-200">
                                            Ping dispatched to {session.guardian_contact.name} (
                                            {session.guardian_contact.phone}).
                                        </div>
                                    )}

                                    <label className="flex cursor-pointer items-center gap-2.5 text-xs text-slate-200">
                                        <input
                                            type="checkbox"
                                            checked={guardianConfirmed}
                                            onChange={(e) => setGuardianConfirmed(e.target.checked)}
                                            className="h-4 w-4 accent-emerald-400"
                                        />
                                        <span>
                                            I have spoken directly with my trusted guardian and verified this payment is not under call pressure.
                                        </span>
                                    </label>
                                </div>
                            </>
                        )}

                        {error && <p className="text-sm text-red-400">{error}</p>}

                        {session.decision === "aborted_by_user" ? (
                            <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/30 p-4 text-sm font-bold text-emerald-200">
                                Transfer Cancelled — ₹{session.amount_inr.toLocaleString("en-IN")}{" "}
                                protected from potential coercion.
                            </div>
                        ) : session.decision === "released_after_reflection" ? (
                            <div className="rounded-xl border border-cyan-500/40 bg-cyan-950/30 p-4 text-sm font-bold text-cyan-200">
                                Transfer Released after Reflection & Guardian Verification.
                            </div>
                        ) : (
                            <div className="space-y-3">
                                <label className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-950/20 p-3 text-xs text-amber-200 cursor-pointer">
                                    <input
                                        type="checkbox"
                                        checked={notUnderVideoPressure}
                                        onChange={(e) => setNotUnderVideoPressure(e.target.checked)}
                                        className="accent-amber-400"
                                    />
                                    <span>
                                        <strong>Confirm Not Under Video Call Pressure:</strong> I confirm nobody is coercing me on a WhatsApp/Skype/Telegram video call.
                                    </span>
                                </label>
                                <div className="flex flex-wrap items-center justify-between gap-3">
                                    <button
                                        type="button"
                                        onClick={() => handleResolve("abort")}
                                        className="rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-bold text-slate-950 hover:bg-emerald-400"
                                    >
                                        Cancel & Protect Funds (Recommended)
                                    </button>
                                    <button
                                        type="button"
                                        disabled={!canProceed || !notUnderVideoPressure}
                                        onClick={() => handleResolve("proceed")}
                                        className="rounded-xl border border-slate-700 bg-slate-950 px-5 py-2.5 text-xs font-semibold text-slate-200 hover:border-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                        {secondsLeft > 0
                                            ? `Proceed Locked (${formatCountdownClock(secondsLeft)} remaining)`
                                            : "Release Transfer After Checks"}
                                    </button>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>
        </div>
    );
}