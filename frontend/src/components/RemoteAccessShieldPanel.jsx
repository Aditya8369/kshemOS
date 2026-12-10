import { useState } from "react";
import {
    SAMPLE_RAT_SCENARIOS,
    evaluateRatSessionLocally,
} from "../ratDetectionRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const CHECKLIST_ITEMS = [
    {
        key: "active_phone_call",
        label: "Currently on an active voice / WhatsApp / Skype call",
        hint: "Scammers keep victims on live audio to coach them through permissions.",
    },
    {
        key: "screen_share_prompt_visible",
        label: "Screen-share or 'Start recording or casting' prompt appeared",
        hint: "Exposes live screen pixels including incoming SMS notifications.",
    },
    {
        key: "banking_app_open",
        label: "Banking, UPI, or wallet app is open simultaneously",
        hint: "High concurrency risk for unauthorized debit or PIN capture.",
    },
    {
        key: "remote_app_installed",
        label: "AnyDesk, QuickSupport, RustDesk, or AirDroid is installed",
        hint: "Provides remote viewing or control IDs to external operators.",
    },
    {
        key: "accessibility_granted",
        label: "Granted Accessibility or 'Install unknown apps' permission",
        hint: "Allows automated click injection and overlay attacks.",
    },
];

export default function RemoteAccessShieldPanel() {
    const initialSample = SAMPLE_RAT_SCENARIOS[0];
    const [transcript, setTranscript] = useState(initialSample.transcript);
    const [checks, setChecks] = useState(initialSample.flags);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [result, setResult] = useState(() =>
        evaluateRatSessionLocally({
            callTranscript: initialSample.transcript,
            activePhoneCall: initialSample.flags.active_phone_call,
            screenSharePromptVisible: initialSample.flags.screen_share_prompt_visible,
            bankingAppOpen: initialSample.flags.banking_app_open,
            remoteAppInstalled: initialSample.flags.remote_app_installed,
            accessibilityGranted: initialSample.flags.accessibility_granted,
        })
    );

    function toggleCheck(key) {
        setChecks((prev) => ({ ...prev, [key]: !prev[key] }));
    }

    function applySample(sample) {
        setTranscript(sample.transcript);
        setChecks({ ...sample.flags });
        setResult(
            evaluateRatSessionLocally({
                callTranscript: sample.transcript,
                activePhoneCall: sample.flags.active_phone_call,
                screenSharePromptVisible: sample.flags.screen_share_prompt_visible,
                bankingAppOpen: sample.flags.banking_app_open,
                remoteAppInstalled: sample.flags.remote_app_installed,
                accessibilityGranted: sample.flags.accessibility_granted,
            })
        );
        setEngineMode("local");
    }

    async function handleEvaluate(e) {
        e.preventDefault();
        const requestPayload = {
            call_transcript: transcript,
            ...checks,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/rat-shield/evaluate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(requestPayload),
                });
                if (res.ok) {
                    setResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setResult(
            evaluateRatSessionLocally({
                callTranscript: transcript,
                activePhoneCall: checks.active_phone_call,
                screenSharePromptVisible: checks.screen_share_prompt_visible,
                bankingAppOpen: checks.banking_app_open,
                remoteAppInstalled: checks.remote_app_installed,
                accessibilityGranted: checks.accessibility_granted,
            })
        );
        setEngineMode("local");
    }

    const band = result?.risk_band || "low";
    const bannerClass =
        band === "critical"
            ? "border-red-500/50 bg-red-950/35 text-red-200"
            : band === "high"
                ? "border-orange-500/50 bg-orange-950/30 text-orange-200"
                : band === "medium"
                    ? "border-amber-500/50 bg-amber-950/25 text-amber-200"
                    : "border-emerald-500/40 bg-emerald-950/20 text-emerald-200";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        Session Takeover Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Screen-Share & Remote Access (RAT) Coercion Shield
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Detect AnyDesk/QuickSupport coercion, screen-casting prompts, and active call-plus-banking concurrency with immediate revocation steps.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Shield: {engineMode === "backend" ? "FastAPI Live" : "Local Heuristics"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_RAT_SCENARIOS.map((sample) => (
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
                onSubmit={handleEvaluate}
                className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        What the Caller or Support Agent Asked You to Do
                    </label>
                    <textarea
                        rows={3}
                        value={transcript}
                        onChange={(e) => setTranscript(e.target.value)}
                        placeholder="e.g. Caller asked me to install AnyDesk and share the 9-digit address while opening my bank app..."
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                <div className="space-y-2.5">
                    <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Live Device & Session State Checklist
                    </div>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        {CHECKLIST_ITEMS.map((item) => {
                            const active = Boolean(checks[item.key]);
                            return (
                                <button
                                    key={item.key}
                                    type="button"
                                    onClick={() => toggleCheck(item.key)}
                                    className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition ${active
                                            ? "border-red-500/60 bg-red-950/25"
                                            : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                                        }`}
                                >
                                    <span
                                        className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border text-[11px] font-bold ${active
                                                ? "border-red-400 bg-red-500 text-white"
                                                : "border-slate-600 bg-slate-900 text-transparent"
                                            }`}
                                    >
                                        ✓
                                    </span>
                                    <div>
                                        <div className="text-xs font-semibold text-slate-100">
                                            {item.label}
                                        </div>
                                        <div className="mt-0.5 text-[11px] text-slate-400">
                                            {item.hint}
                                        </div>
                                    </div>
                                </button>
                            );
                        })}
                    </div>
                </div>

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Assessing Session..." : "Evaluate Session Risk"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Remote Takeover Risk Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span className="rounded-full border border-slate-700 bg-slate-950 px-3 py-0.5 font-mono text-xs font-semibold uppercase text-slate-200">
                                    {result.risk_band} risk
                                </span>
                            </div>
                        </div>

                        {result.detected_apps.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                                {result.detected_apps.map((app) => (
                                    <span
                                        key={app}
                                        className="rounded-lg border border-red-500/40 bg-red-500/15 px-3 py-1 font-mono text-xs font-bold text-red-300"
                                    >
                                        RAT: {app}
                                    </span>
                                ))}
                            </div>
                        )}
                    </div>

                    <div className={`rounded-xl border p-4 text-sm font-bold ${bannerClass}`}>
                        {result.headline}
                    </div>

                    <div className="space-y-2.5 rounded-xl border border-cyan-500/30 bg-cyan-950/15 p-4">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                            Immediate Disconnection & Session-Revocation Protocol
                        </h3>
                        <ol className="list-decimal space-y-1.5 pl-5 text-xs text-slate-100">
                            {result.revocation_steps.map((step, idx) => (
                                <li key={idx} className="leading-relaxed">
                                    {step}
                                </li>
                            ))}
                        </ol>
                    </div>

                    {result.signals.length > 0 && (
                        <div>
                            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Triggered Coercion Signals ({result.signals.length})
                            </h3>
                            <ul className="space-y-2.5">
                                {result.signals.map((sig) => (
                                    <li
                                        key={sig.code}
                                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                    >
                                        <div className="flex items-center justify-between gap-2">
                                            <span className="font-semibold text-slate-100">
                                                {sig.title}
                                            </span>
                                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                                {sig.severity}
                                            </span>
                                        </div>
                                        <p className="mt-1 text-xs text-slate-400">{sig.detail}</p>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}
                </div>
            )}
        </section>
    );
}