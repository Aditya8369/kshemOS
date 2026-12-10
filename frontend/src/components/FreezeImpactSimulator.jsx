import { useEffect, useState } from "react";
import { simulateFreezeLocally } from "../freezeSimulationEngine";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function FreezeImpactSimulator() {
    const [frozenList, setFrozenList] = useState([]);
    const [engineMode, setEngineMode] = useState("local");
    const [simState, setSimState] = useState(() => simulateFreezeLocally([]));

    useEffect(() => {
        let active = true;
        async function runSimulation() {
            if (API_BASE) {
                try {
                    const res = await fetch(`${API_BASE}/api/graph-sim/simulate`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ frozen_accounts: frozenList }),
                    });
                    if (res.ok) {
                        const payload = await res.json();
                        if (!active) return;
                        setSimState(payload);
                        setEngineMode("backend");
                        return;
                    }
                } catch {
                    // Fall back to local max-flow simulation
                }
            }
            if (!active) return;
            setSimState(simulateFreezeLocally(frozenList));
            setEngineMode("local");
        }
        runSimulation();
        return () => {
            active = false;
        };
    }, [frozenList]);

    function toggleFreeze(accountId) {
        setFrozenList((prev) =>
            prev.includes(accountId)
                ? prev.filter((id) => id !== accountId)
                : [...prev, accountId]
        );
    }

    return (
        <section className="mx-auto max-w-6xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        What-If Graph Cut & Flow Rerouting Sandbox
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Mule Account Network Freeze Impact Simulator
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Toggle simulated bank liens on intermediate mule nodes to measure blocked rupee outflow and remaining cash-out paths before issuing freeze orders.
                    </p>
                </div>
                <div className="flex items-center gap-2">
                    <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                        Solver: {engineMode === "backend" ? "NetworkX Max-Flow" : "Client Max-Flow"}
                    </span>
                    {frozenList.length > 0 && (
                        <button
                            type="button"
                            onClick={() => setFrozenList([])}
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                        >
                            Reset Freezes ({frozenList.length})
                        </button>
                    )}
                </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Blocked Cash-Out Volume
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-emerald-400">
                        ₹{simState.blocked_volume_inr.toLocaleString("en-IN")}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Ring Disruption
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-cyan-300">
                        {simState.disruption_pct}%
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Remaining Exit Capacity
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-amber-300">
                        ₹{simState.remaining_cashout_flow_inr.toLocaleString("en-IN")}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        Active Exit Paths
                    </div>
                    <div className="mt-1 font-mono text-2xl font-extrabold text-white">
                        {simState.remaining_path_count}{" "}
                        <span className="text-sm font-normal text-slate-500">
                            / {simState.baseline_path_count}
                        </span>
                    </div>
                </div>
            </div>

            {simState.recommended_cut_targets.length > 0 && (
                <div className="rounded-2xl border border-amber-500/40 bg-amber-950/20 p-4">
                    <div className="text-xs font-bold uppercase tracking-wider text-amber-300">
                        Highest-Leverage Next Freeze Targets (Min-Cut Bottlenecks)
                    </div>
                    <div className="mt-2.5 flex flex-wrap gap-2">
                        {simState.recommended_cut_targets.map((target) => (
                            <button
                                key={target.account_id}
                                type="button"
                                onClick={() => toggleFreeze(target.account_id)}
                                className="rounded-xl border border-amber-400/40 bg-slate-950/90 px-3.5 py-2 text-left text-xs transition hover:border-cyan-400"
                            >
                                <span className="font-mono font-bold text-white">
                                    Freeze {target.account_id}
                                </span>{" "}
                                <span className="text-slate-400">({target.bank})</span>
                                <span className="ml-2 rounded bg-emerald-500/20 px-2 py-0.5 font-mono font-semibold text-emerald-300">
                                    Blocks +₹{target.flow_reduction_inr.toLocaleString("en-IN")}
                                </span>
                            </button>
                        ))}
                    </div>
                </div>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                        Click Mule Accounts to Toggle Simulated Lien / Freeze
                    </h3>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        {simState.nodes.map((node) => {
                            const isFrozen = node.is_frozen;
                            const isEndpoint =
                                node.tier === "origin" || node.tier === "sink";

                            return (
                                <button
                                    key={node.account_id}
                                    type="button"
                                    disabled={isEndpoint}
                                    onClick={() => toggleFreeze(node.account_id)}
                                    className={`flex items-center justify-between rounded-xl border p-3.5 text-left transition ${isFrozen
                                            ? "border-cyan-400 bg-cyan-950/35"
                                            : isEndpoint
                                                ? "cursor-default border-slate-800/80 bg-slate-950/40 opacity-80"
                                                : "border-slate-800 bg-slate-950/80 hover:border-slate-600"
                                        }`}
                                >
                                    <div>
                                        <div className="flex items-center gap-2">
                                            <span className="font-mono text-sm font-bold text-white">
                                                {node.account_id}
                                            </span>
                                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                                {node.tier}
                                            </span>
                                        </div>
                                        <div className="mt-0.5 text-xs text-slate-400">
                                            {node.holder} • {node.bank}
                                        </div>
                                    </div>
                                    <span
                                        className={`rounded-full px-2.5 py-1 text-[11px] font-bold uppercase ${isFrozen
                                                ? "bg-cyan-500 text-slate-950"
                                                : isEndpoint
                                                    ? "bg-slate-800 text-slate-400"
                                                    : "bg-slate-800 text-slate-200"
                                            }`}
                                    >
                                        {isFrozen
                                            ? "Frozen"
                                            : isEndpoint
                                                ? node.tier
                                                : "Active"}
                                    </span>
                                </button>
                            );
                        })}
                    </div>
                </div>

                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                        Remaining Open Exit Paths ({simState.remaining_path_count})
                    </h3>
                    {simState.remaining_exit_paths.length === 0 ? (
                        <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/25 p-4 text-xs text-emerald-200">
                            All cash-out paths to VASP / Hawala exit sinks are severed.
                        </div>
                    ) : (
                        <ul className="space-y-2.5">
                            {simState.remaining_exit_paths.map((path, idx) => (
                                <li
                                    key={idx}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-xs"
                                >
                                    <div className="flex items-center justify-between">
                                        <span className="font-mono font-bold text-amber-300">
                                            {path.origin} → {path.sink}
                                        </span>
                                        <span className="font-mono text-slate-300">
                                            ₹{path.bottleneck_inr.toLocaleString("en-IN")}
                                        </span>
                                    </div>
                                    <div className="mt-1.5 font-mono text-[11px] text-slate-400">
                                        {path.nodes.join(" → ")}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            </div>
        </section>
    );
}