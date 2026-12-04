import { useState } from "react";
import {
    SIMULATOR_SCENARIOS,
    evaluateSimulatorStepLocally,
} from "../simulatorEngine";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function ScamCallSimulator() {
    const scenarioList = Object.values(SIMULATOR_SCENARIOS);
    const [scenarioId, setScenarioId] = useState(scenarioList[0].scenario_id);
    const activeScenario = SIMULATOR_SCENARIOS[scenarioId];

    const [currentNodeId, setCurrentNodeId] = useState(
        activeScenario.start_node_id
    );
    const [riskScore, setRiskScore] = useState(30);
    const [exposedPii, setExposedPii] = useState([]);
    const [missedFlags, setMissedFlags] = useState([]);
    const [history, setHistory] = useState([]);
    const [lastFeedback, setLastFeedback] = useState(null);
    const [engineMode, setEngineMode] = useState("local");
    const [busy, setBusy] = useState(false);

    const currentNode = activeScenario.nodes[currentNodeId];

    function resetSimulation(nextScenarioId = scenarioId) {
        const targetScenario = SIMULATOR_SCENARIOS[nextScenarioId];
        setScenarioId(nextScenarioId);
        setCurrentNodeId(targetScenario.start_node_id);
        setRiskScore(30);
        setExposedPii([]);
        setMissedFlags([]);
        setHistory([]);
        setLastFeedback(null);
    }

    async function handleSelectChoice(choice) {
        if (busy) return;
        setBusy(true);

        let evaluation = null;
        if (API_BASE) {
            try {
                const res = await fetch(`${API_BASE}/api/simulator/evaluate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        scenario_id: scenarioId,
                        node_id: currentNodeId,
                        choice_id: choice.choice_id,
                        current_risk_score: riskScore,
                    }),
                });
                if (res.ok) {
                    evaluation = await res.json();
                    setEngineMode("backend");
                }
            } catch {
                setEngineMode("local");
            }
        }

        if (!evaluation) {
            evaluation = evaluateSimulatorStepLocally({
                scenarioId,
                nodeId: currentNodeId,
                choiceId: choice.choice_id,
                currentRiskScore: riskScore,
            });
            setEngineMode("local");
        }

        setRiskScore(evaluation.updated_risk_score);
        setExposedPii((prev) => [
            ...new Set([...prev, ...evaluation.pii_exposed]),
        ]);
        setMissedFlags((prev) => [
            ...new Set([...prev, ...evaluation.missed_red_flags]),
        ]);
        setHistory((prev) => [
            ...prev,
            {
                stage: currentNode.stage,
                scammerPrompt: currentNode.scammer_prompt,
                userReply: choice.label,
                feedback: evaluation.feedback,
                recommendedResponse: evaluation.recommended_response,
            },
        ]);
        setLastFeedback(evaluation);
        if (evaluation.next_node) {
            setCurrentNodeId(evaluation.next_node.node_id);
        }
        setBusy(false);
    }

    const riskBadgeClass =
        riskScore >= 70
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : riskScore >= 40
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Digital Arrest Call Simulator (Safe Sandbox)
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Practice handling high-pressure coercion scripts and see immediate feedback on red flags missed and PII exposed.
                    </p>
                </div>
                <div className="flex items-center gap-2">
                    <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                        Sandbox: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                    </span>
                    <button
                        type="button"
                        onClick={() => resetSimulation(scenarioId)}
                        className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        Restart Call
                    </button>
                </div>
            </div>

            <div className="flex flex-wrap gap-2">
                {scenarioList.map((sc) => {
                    const active = sc.scenario_id === scenarioId;
                    return (
                        <button
                            key={sc.scenario_id}
                            type="button"
                            onClick={() => resetSimulation(sc.scenario_id)}
                            className={`rounded-xl border px-4 py-2 text-left text-xs transition ${active
                                    ? "border-cyan-500 bg-cyan-950/40 text-cyan-200"
                                    : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
                                }`}
                        >
                            <div className="font-bold">{sc.title}</div>
                            <div className="mt-0.5 text-[11px] text-slate-400">
                                Difficulty: {sc.difficulty}
                            </div>
                        </button>
                    );
                })}
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                <div className="space-y-4 lg:col-span-2">
                    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
                        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                            <div>
                                <div className="text-xs font-semibold text-red-400">
                                    INCOMING CALL • {activeScenario.caller_number}
                                </div>
                                <div className="text-sm font-bold text-white">
                                    {activeScenario.caller_persona}
                                </div>
                            </div>
                            <span className="rounded-full bg-slate-800 px-3 py-1 font-mono text-xs text-slate-300">
                                {currentNode.stage}
                            </span>
                        </div>

                        <div className="mt-4 rounded-xl border border-red-500/30 bg-red-950/20 p-4">
                            <div className="text-[11px] font-semibold uppercase tracking-wider text-red-300">
                                Caller Audio Transcript
                            </div>
                            <p className="mt-1.5 text-sm leading-relaxed text-slate-100">
                                "{currentNode.scammer_prompt}"
                            </p>
                        </div>

                        {!currentNode.is_terminal ? (
                            <div className="mt-5 space-y-2.5">
                                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                    Choose Your Response
                                </div>
                                {currentNode.choices.map((choice) => (
                                    <button
                                        key={choice.choice_id}
                                        type="button"
                                        disabled={busy}
                                        onClick={() => handleSelectChoice(choice)}
                                        className="w-full rounded-xl border border-slate-700 bg-slate-950/90 p-3.5 text-left text-sm text-slate-200 transition hover:border-cyan-400 hover:bg-slate-900 disabled:opacity-50"
                                    >
                                        {choice.label}
                                    </button>
                                ))}
                            </div>
                        ) : (
                            <div
                                className={`mt-5 rounded-xl border p-4 ${currentNode.outcome === "protected"
                                        ? "border-emerald-500/40 bg-emerald-950/30 text-emerald-200"
                                        : "border-red-500/40 bg-red-950/30 text-red-200"
                                    }`}
                            >
                                <div className="text-sm font-bold uppercase">
                                    {currentNode.outcome === "protected"
                                        ? "Outcome: Protected — Scam Defused"
                                        : "Outcome: Compromised — Immediate 1930 Escalation Needed"}
                                </div>
                                <button
                                    type="button"
                                    onClick={() => resetSimulation(scenarioId)}
                                    className="mt-3 rounded-lg bg-white/10 px-4 py-1.5 text-xs font-semibold text-white hover:bg-white/20"
                                >
                                    Replay Scenario
                                </button>
                            </div>
                        )}
                    </div>

                    {lastFeedback && (
                        <div className="space-y-3 rounded-2xl border border-cyan-500/30 bg-cyan-950/20 p-5">
                            <div className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                                Real-Time Coach Debrief
                            </div>
                            <p className="text-sm text-slate-100">{lastFeedback.feedback}</p>
                            <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-xs text-emerald-300">
                                <span className="font-bold">Recommended Counter-Response: </span>
                                {lastFeedback.recommended_response}
                            </div>
                            {lastFeedback.node_red_flags?.length > 0 && (
                                <div>
                                    <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                                        Red Flags Present in That Prompt
                                    </div>
                                    <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-slate-300">
                                        {lastFeedback.node_red_flags.map((rf, idx) => (
                                            <li key={idx}>{rf}</li>
                                        ))}
                                    </ul>
                                </div>
                            )}
                        </div>
                    )}
                </div>

                <aside className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div>
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Live Compromise Risk
                        </div>
                        <div className="mt-2 flex items-center justify-between">
                            <span className="text-3xl font-extrabold text-white">
                                {riskScore}
                                <span className="text-base font-normal text-slate-500">/100</span>
                            </span>
                            <span
                                className={`rounded-full border px-3 py-0.5 text-xs font-semibold uppercase ${riskBadgeClass}`}
                            >
                                {riskScore >= 70
                                    ? "Critical"
                                    : riskScore >= 40
                                        ? "Elevated"
                                        : "Guarded"}
                            </span>
                        </div>
                    </div>

                    <div className="border-t border-slate-800 pt-4">
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                            PII Exposed ({exposedPii.length})
                        </div>
                        {exposedPii.length === 0 ? (
                            <p className="mt-1.5 text-xs text-emerald-400">
                                Zero sensitive details leaked so far.
                            </p>
                        ) : (
                            <div className="mt-2 flex flex-wrap gap-1.5">
                                {exposedPii.map((item) => (
                                    <span
                                        key={item}
                                        className="rounded-md border border-red-500/40 bg-red-500/15 px-2.5 py-1 text-xs font-medium text-red-200"
                                    >
                                        {item}
                                    </span>
                                ))}
                            </div>
                        )}
                    </div>

                    <div className="border-t border-slate-800 pt-4">
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Red Flags Missed ({missedFlags.length})
                        </div>
                        {missedFlags.length === 0 ? (
                            <p className="mt-1.5 text-xs text-slate-400">
                                No red flags missed yet.
                            </p>
                        ) : (
                            <ul className="mt-2 space-y-1.5 text-xs text-amber-200">
                                {missedFlags.map((flag, idx) => (
                                    <li
                                        key={idx}
                                        className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-2"
                                    >
                                        {flag}
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>

                    {history.length > 0 && (
                        <div className="border-t border-slate-800 pt-4">
                            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Turn Log ({history.length})
                            </div>
                            <ol className="mt-2 space-y-2 text-xs text-slate-300">
                                {history.map((item, idx) => (
                                    <li
                                        key={idx}
                                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5"
                                    >
                                        <div className="font-semibold text-cyan-300">
                                            Turn {idx + 1}: {item.stage}
                                        </div>
                                        <div className="mt-0.5 text-slate-400">
                                            You: {item.userReply}
                                        </div>
                                    </li>
                                ))}
                            </ol>
                        </div>
                    )}
                </aside>
            </div>
        </section>
    );
}