import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_LOCK_GUIDE = {
    portal_url: "https://myaadhaar.uidai.gov.in",
    m_aadhaar_android: "https://play.google.com/store/apps/details?id=in.gov.uidai.mAadhaarPlus",
    m_aadhaar_ios: "https://apps.apple.com/in/app/maadhaar/id1435469474",
    sms_short_code: "1947",
    sms_steps: [
        "Send SMS: GETOTP <Last 4 digits of Aadhaar> to 1947.",
        "Send SMS: LOCKUID <Last 4 digits of Aadhaar> <6-digit OTP> to 1947.",
        "Unlock temporarily inside mAadhaar only when you genuinely need AePS/e-KYC.",
    ],
    emergency_actions: [
        "Dial 1930 or report on cybercrime.gov.in within the golden hour.",
        "Request your bank branch to disable the AePS / Micro-ATM debit channel.",
        "Save the SMS containing the BC Agent ID, RRN, timestamp, and amount.",
    ],
};

const SAMPLE_CASES = [
    {
        label: "Cloned Silicone Print (Late-Night Cross-State)",
        rrn: "636402889104",
        bc_agent_id: "FINO99104",
        terminal_location: "Jamtara, Jharkhand",
        customer_home_state: "Maharashtra",
        amount_inr: 10000,
        txn_hour_ist: 2,
        failed_biometric_attempts: 4,
        liveness_check_passed: false,
        spoof_score_pct: 82,
        device_type: "L0_LEGACY_UNREGISTERED",
        customer_present_at_terminal: false,
    },
    {
        label: "Verified Local Daytime Withdrawal",
        rrn: "636411220488",
        bc_agent_id: "SBIN20411",
        terminal_location: "Pune, Maharashtra",
        customer_home_state: "Maharashtra",
        amount_inr: 2500,
        txn_hour_ist: 11,
        failed_biometric_attempts: 0,
        liveness_check_passed: true,
        spoof_score_pct: 4,
        device_type: "L1_RD_REGISTERED",
        customer_present_at_terminal: true,
    },
];

function evaluateLocally(input) {
    let score = 0;
    const flags = [];
    const bc = String(input.bc_agent_id || "").trim().toUpperCase();

    if (["FINO99104", "AIRP88210", "IPPB77402"].includes(bc)) {
        score += 45;
        flags.push({
            code: "WATCHLIST_BC_AGENT_HIT",
            severity: "critical",
            title: `Flagged Micro-ATM BC Agent (${bc})`,
            detail: "Matched known high-risk AePS cash-out watchlist.",
        });
    }
    if (!input.liveness_check_passed) {
        score += 40;
        flags.push({
            code: "BIOMETRIC_LIVENESS_FAILED",
            severity: "critical",
            title: "Biometric Liveness Verification Failed",
            detail: "Sensor did not confirm live finger pulse/texture — silicone clone indicator.",
        });
    }
    if (Number(input.spoof_score_pct) >= 65) {
        score += 35;
        flags.push({
            code: "HIGH_SILICONE_SPOOF_SCORE",
            severity: "critical",
            title: `Elevated Fingerprint Spoof Probability (${input.spoof_score_pct}%)`,
            detail: "Ridge uniformity matches synthetic mold patterns.",
        });
    }
    if (input.device_type === "L0_LEGACY_UNREGISTERED") {
        score += 22;
        flags.push({
            code: "LEGACY_L0_BIOMETRIC_DEVICE",
            severity: "high",
            title: "Legacy L0 / Unregistered Biometric Device",
            detail: "L0 devices lack hardware TEE encryption present on L1 RD devices.",
        });
    }
    if (Number(input.failed_biometric_attempts) >= 3) {
        score += 25;
        flags.push({
            code: "REPEATED_BIOMETRIC_RETRIES",
            severity: "high",
            title: `${input.failed_biometric_attempts} Consecutive Failed Biometric Attempts`,
            detail: "Repeated retries indicate synthetic mold pressing.",
        });
    }
    if (
        input.terminal_location &&
        input.customer_home_state &&
        !input.terminal_location.toLowerCase().includes(input.customer_home_state.toLowerCase()) &&
        !input.customer_present_at_terminal
    ) {
        score += 30;
        flags.push({
            code: "CROSS_STATE_REMOTE_CASHOUT",
            severity: "critical",
            title: `Cross-State AePS Withdrawal (${input.customer_home_state} → ${input.terminal_location})`,
            detail: "Account holder reports not being present at the remote terminal.",
        });
    }
    if (Number(input.amount_inr) >= 9500 && Number(input.amount_inr) <= 10000) {
        score += 15;
        flags.push({
            code: "MAX_CAP_AEPS_WITHDRAWAL",
            severity: "medium",
            title: `Near-Cap Withdrawal (INR ${Number(input.amount_inr).toLocaleString("en-IN")})`,
            detail: "Matches typical single-hit AePS limit drain.",
        });
    }
    if (Number(input.txn_hour_ist) >= 22 || Number(input.txn_hour_ist) < 6) {
        score += 18;
        flags.push({
            code: "OFF_HOURS_MICRO_ATM_TXN",
            severity: "high",
            title: `Off-Hours Withdrawal (${String(input.txn_hour_ist).padStart(2, "0")}:00 IST)`,
            detail: "Late-night micro-ATM cash-out is anomalous.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        rrn: input.rrn || "N/A",
        bc_agent_id: bc || "UNKNOWN",
        amount_inr: Number(input.amount_inr) || 0,
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "low",
        verdict:
            clamped >= 65
                ? "unauthorized_aeps_cashout_suspected"
                : clamped >= 35
                    ? "anomalous_bc_transaction"
                    : "standard_aeps_profile",
        recommendation:
            clamped >= 65
                ? "Lock Aadhaar biometrics immediately via myAadhaar / SMS 1947, disable AePS channel at your bank, and report on 1930."
                : "Keep Aadhaar biometrics locked when not actively needed.",
        flags,
        lock_guide: LOCAL_LOCK_GUIDE,
    };
}

export default function AepsFraudShieldView() {
    const [form, setForm] = useState(SAMPLE_CASES[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => evaluateLocally(SAMPLE_CASES[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(evaluateLocally(sample));
        setEngineMode("local");
    }

    async function handleAnalyze(e) {
        e.preventDefault();
        setError("");

        const payload = {
            ...form,
            amount_inr: Number(form.amount_inr) || 0,
            txn_hour_ist: Number(form.txn_hour_ist) || 0,
            failed_biometric_attempts: Number(form.failed_biometric_attempts) || 0,
            spoof_score_pct: Number(form.spoof_score_pct) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/aeps/analyze`, {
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

        setResult(evaluateLocally(payload));
        setEngineMode("local");
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Biometric & Micro-ATM Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        AePS Fraud Shield & Biometric Lock Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Audit unauthorized AePS cash withdrawals, cloned silicone fingerprint indicators, and anomalous BC agent terminals with one-click UIDAI lock links.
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
                onSubmit={handleAnalyze}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            BC Agent ID
                        </label>
                        <input
                            type="text"
                            value={form.bc_agent_id}
                            onChange={(e) => updateField("bc_agent_id", e.target.value.toUpperCase())}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            RRN / STAN Reference
                        </label>
                        <input
                            type="text"
                            value={form.rrn}
                            onChange={(e) => updateField("rrn", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Amount (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.amount_inr}
                            onChange={(e) => updateField("amount_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Terminal Location
                        </label>
                        <input
                            type="text"
                            value={form.terminal_location}
                            onChange={(e) => updateField("terminal_location", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Customer Home State
                        </label>
                        <input
                            type="text"
                            value={form.customer_home_state}
                            onChange={(e) => updateField("customer_home_state", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Capture Device Class
                        </label>
                        <select
                            value={form.device_type}
                            onChange={(e) => updateField("device_type", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        >
                            <option value="L1_RD_REGISTERED">L1 RD Registered (Secure)</option>
                            <option value="L0_LEGACY_UNREGISTERED">L0 Legacy / Unregistered</option>
                        </select>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Hour (IST 0–23)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={23}
                            value={form.txn_hour_ist}
                            onChange={(e) => updateField("txn_hour_ist", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Failed Biometric Retries
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={20}
                            value={form.failed_biometric_attempts}
                            onChange={(e) => updateField("failed_biometric_attempts", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Silicone Spoof Score (%)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={100}
                            value={form.spoof_score_pct}
                            onChange={(e) => updateField("spoof_score_pct", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.liveness_check_passed)}
                            onChange={(e) => updateField("liveness_check_passed", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Biometric Liveness Passed
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.customer_present_at_terminal)}
                            onChange={(e) => updateField("customer_present_at_terminal", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Account Holder Present at Terminal
                    </label>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Auditing AePS..." : "Audit AePS Transaction"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                AePS Fraud Risk ({result.bc_agent_id} • RRN {result.rrn})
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
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold uppercase tracking-wider text-emerald-300">
                                One-Click UIDAI Biometric Lock Actions
                            </span>
                            <div className="flex flex-wrap gap-2">
                                <a
                                    href={result.lock_guide.portal_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400"
                                >
                                    Open myAadhaar Portal
                                </a>
                                <a
                                    href={result.lock_guide.m_aadhaar_android}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="rounded-lg border border-emerald-500/40 bg-slate-950 px-3 py-1.5 font-semibold text-emerald-200 hover:border-emerald-400"
                                >
                                    mAadhaar (Android)
                                </a>
                                <a
                                    href={result.lock_guide.m_aadhaar_ios}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="rounded-lg border border-emerald-500/40 bg-slate-950 px-3 py-1.5 font-semibold text-emerald-200 hover:border-emerald-400"
                                >
                                    mAadhaar (iOS)
                                </a>
                            </div>
                        </div>
                        <ol className="list-decimal space-y-1 pl-4 text-slate-200">
                            {result.lock_guide.sms_steps.map((step, i) => (
                                <li key={i}>{step}</li>
                            ))}
                        </ol>
                    </div>
                </div>
            )}
        </section>
    );
}