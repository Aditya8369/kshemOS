import { useEffect, useState } from "react";
import { DRILL_SCENARIOS, evaluateDrillChoiceLocally } from "../drillEngine";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function ScamDefenseDrillView() {
    const [scenarios, setScenarios] = useState(DRILL_SCENARIOS);
    const [engineMode, setEngineMode] = useState("local");
    const [activeScenario, setActiveScenario] = useState(null);
    const [currentStepId, setCurrentStepId] = useState(null);
    const [secondsLeft, setSecondsLeft] = useState(0);
    const [totalScore, setTotalScore] = useState(0);
    const [lastFeedback, setLastFeedback] = useState(null);
    const [isComplete, setIsComplete] = useState(false);
    const [weaknessProfile, setWeaknessProfile] = useState({
        weakest_category: "kyc_smishing",
        weakest_accuracy_pct: 33.3,
        recommended_difficulty: "HARD",
        categories: {
            digital_arrest: { attempts: 4, correct: 2, accuracy_pct: 50.0 },
            upi_collect: { attempts: 5, correct: 4, accuracy_pct: 80.0 },
            kyc_smishing: { attempts: 3, correct: 1, accuracy_pct: 33.3 },
        },
    });

    async function handleStartAdaptiveDrill() {
        let targetScenario = scenarios[0];
        if (API_BASE) {
            try {
                const res = await fetch(`${API_BASE}/api/drills/next-adaptive`);
                if (res.ok) {
                    const data = await res.json();
                    if (data.weakness_profile) setWeaknessProfile(data.weakness_profile);
                    const recId = data.recommended_scenario?.scenario_id;
                    const found = scenarios.find((s) => s.scenario_id === recId);
                    if (found) targetScenario = found;
                }
            } catch {
                // Fallback to local
            }
        }
        if (targetScenario) startDrill(targetScenario);
    }

    useEffect(() => {
        let active = true;
        async function loadScenarios() {
            if (!API_BASE) return;
            try {
                const res = await fetch(`${API_BASE}/api/training-drills/scenarios`);
                if (res.ok) {
                    const data = await res.json();
                    if (active && Array.isArray(data.scenarios) && data.scenarios.length > 0) {
                        setScenarios(data.scenarios);
                        setEngineMode("backend");
                    }
                }
            } catch {
                // Keep zero-dependency local scenarios
            }
        }
        loadScenarios();
        return () => {
            active = false;
        };
    }, []);

    useEffect(() => {
        if (!activeScenario || isComplete || lastFeedback) return undefined;
        if (secondsLeft <= 0) {
            handleSelectOption(null, true);
            return undefined;
        }
        const timer = setInterval(() => {
            setSecondsLeft((prev) => Math.max(0, prev - 1));
        }, 1000);
        return () => clearInterval(timer);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [activeScenario, isComplete, lastFeedback, secondsLeft]);

    function startDrill(scenario) {
        setActiveScenario(scenario);
        setCurrentStepId(scenario.steps[0].step_id);
        setSecondsLeft(scenario.panic_timer_seconds);
        setTotalScore(0);
        setLastFeedback(null);
        setIsComplete(false);
    }

    async function handleSelectOption(optionId, timedOut = false) {
        if (!activeScenario || !currentStepId) return;

        let evaluation = null;
        if (API_BASE && engineMode === "backend") {
            try {
                const res = await fetch(`${API_BASE}/api/training-drills/evaluate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        scenario_id: activeScenario.scenario_id,
                        step_id: currentStepId,
                        option_id: optionId || "timeout",
                        timed_out: timedOut,
                    }),
                });
                if (res.ok) {
                    evaluation = await res.json();
                }
            } catch {
                setEngineMode("local");
            }
        }

        if (!evaluation) {
            evaluation = evaluateDrillChoiceLocally({
                scenario: activeScenario,
                stepId: currentStepId,
                optionId,
                timedOut,
            });
        }

        setTotalScore((prev) => prev + evaluation.score_delta);
        setLastFeedback(evaluation);
    }

    function advanceAfterFeedback() {
        if (!lastFeedback?.next_step_id) {
            setIsComplete(true);
            setLastFeedback(null);
            return;
        }
        setCurrentStepId(lastFeedback.next_step_id);
        setSecondsLeft(activeScenario.panic_timer_seconds);
        setLastFeedback(null);
    }

    const currentStep = activeScenario?.steps.find(
        (st) => st.step_id === currentStepId
    );

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Interactive Panic-Timer Defense Drills
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Digital-Arrest & Phishing Defense Drill Trainer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Practice fast, calm responses against Digital Arrest calls, fake RTO APK texts, UPI collect lures, and AnyDesk coercion.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Mode: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            {!activeScenario ? (
                <div className="space-y-4">
                    {/* Weak-Spot Radar Badge & Recommended Next Drill */}
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-500/30 bg-amber-950/20 p-4">
                        <div className="space-y-1">
                            <div className="flex items-center gap-2">
                                <span className="rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-amber-300">
                                    Weak-Spot Radar
                                </span>
                                <span className="font-mono text-xs text-slate-300">
                                    Lowest Category:{" "}
                                    <strong className="text-amber-300">
                                        {weaknessProfile.weakest_category} ({weaknessProfile.weakest_accuracy_pct}%)
                                    </strong>
                                </span>
                            </div>
                            <div className="flex flex-wrap gap-2 text-[11px] font-mono text-slate-400">
                                {Object.entries(weaknessProfile.categories || {}).map(([cat, st]) => (
                                    <span key={cat} className="rounded bg-slate-900/80 px-2 py-0.5 border border-slate-800">
                                        {cat}: {st.accuracy_pct}%
                                    </span>
                                ))}
                            </div>
                        </div>

                        <button
                            type="button"
                            onClick={handleStartAdaptiveDrill}
                            className="rounded-xl bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-amber-400"
                        >
                            Recommended Next Drill ({weaknessProfile.recommended_difficulty})
                        </button>
                    </div>

                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    {scenarios.map((sc) => (
                        <div
                            key={sc.scenario_id}
                            className="flex flex-col justify-between space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
                        >
                            <div className="space-y-2">
                                <div className="flex items-center justify-between">
                                    <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-red-300">
                                        {sc.severity}
                                    </span>
                                    <span className="font-mono text-xs text-amber-300">
                                        {sc.panic_timer_seconds}s timer
                                    </span>
                                </div>
                                <h3 className="text-base font-bold text-white">{sc.title}</h3>
                                <p className="text-xs leading-relaxed text-slate-400">
                                    {sc.opening_prompt}
                                </p>
                            </div>
                            <button
                                type="button"
                                onClick={() => startDrill(sc)}
                                className="w-full rounded-xl bg-cyan-500 py-2 text-xs font-bold text-slate-950 transition hover:bg-cyan-400"
                            >
                                Start Drill
                            </button>
                        </div>
                    ))}
                    </div>
                </div>
            ) : isComplete ? (
                <div className="space-y-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/20 p-6 text-center">
                    <div className="text-xs font-bold uppercase tracking-wider text-emerald-300">
                        Drill Complete — {activeScenario.title}
                    </div>
                    <div className="font-mono text-5xl font-extrabold text-white">
                        {totalScore}
                        <span className="text-xl font-normal text-slate-400">/100</span>
                    </div>
                    <p className="mx-auto max-w-md text-sm text-slate-200">
                        {totalScore >= 85
                            ? "Strong scam-defense instincts! You refused coercion, protected credentials, and preserved reporting evidence."
                            : "Review the feedback steps and retry the drill to build muscle memory for high-pressure calls."}
                    </p>
                    <div className="flex justify-center gap-3 pt-2">
                        <button
                            type="button"
                            onClick={() => startDrill(activeScenario)}
                            className="rounded-xl bg-cyan-500 px-5 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400"
                        >
                            Retry Drill
                        </button>
                        <button
                            type="button"
                            onClick={() => setActiveScenario(null)}
                            className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-2 text-xs font-bold text-slate-200 hover:border-cyan-400"
                        >
                            All Scenarios
                        </button>
                    </div>
                </div>
            ) : (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                        <div>
                            <div className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                                {activeScenario.title}
                            </div>
                            <div className="font-mono text-xs text-slate-400">
                                Score: {totalScore}/100
                            </div>
                        </div>
                        <div
                            className={`rounded-xl border px-3.5 py-1.5 font-mono text-sm font-extrabold ${secondsLeft <= 10
                                    ? "border-red-500/60 bg-red-950/40 text-red-300"
                                    : "border-amber-500/40 bg-amber-950/20 text-amber-300"
                                }`}
                        >
                            Panic Timer: {secondsLeft}s
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {activeScenario.opening_prompt}
                    </div>

                    {currentStep && !lastFeedback && (
                        <div className="space-y-3">
                            <div className="text-sm font-bold text-white">
                                {currentStep.prompt}
                            </div>
                            <div className="space-y-2.5">
                                {currentStep.options.map((opt) => (
                                    <button
                                        key={opt.option_id}
                                        type="button"
                                        onClick={() => handleSelectOption(opt.option_id, false)}
                                        className="w-full rounded-xl border border-slate-700 bg-slate-950/90 p-3.5 text-left text-xs font-medium text-slate-100 transition hover:border-cyan-400 hover:bg-slate-900"
                                    >
                                        <span className="mr-2 font-mono font-bold uppercase text-cyan-400">
                                            [{opt.option_id}]
                                        </span>
                                        {opt.label}
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}

                    {lastFeedback && (
                        <div
                            className={`space-y-3 rounded-xl border p-4 text-sm ${lastFeedback.is_safe
                                    ? "border-emerald-500/40 bg-emerald-950/25 text-emerald-200"
                                    : "border-red-500/40 bg-red-950/25 text-red-200"
                                }`}
                        >
                            <div className="font-bold">
                                {lastFeedback.timed_out
                                    ? "Time Expired!"
                                    : lastFeedback.is_safe
                                        ? `Safe Choice (+${lastFeedback.score_delta} pts)`
                                        : `Risky Choice (+${lastFeedback.score_delta} pts)`}
                            </div>
                            <p className="text-xs text-slate-100">{lastFeedback.feedback}</p>
                            <div className="flex justify-end">
                                <button
                                    type="button"
                                    onClick={advanceAfterFeedback}
                                    className="rounded-lg bg-cyan-500 px-4 py-1.5 text-xs font-bold text-slate-950 hover:bg-cyan-400"
                                >
                                    {lastFeedback.next_step_id ? "Next Step →" : "View Final Score"}
                                </button>
                            </div>
                        </div>
                    )}
                </div>
            )}
        </section>
    );
}