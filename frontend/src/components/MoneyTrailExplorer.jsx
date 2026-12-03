import { useMemo, useState } from "react";
import {
    SEED_TRAIL_ACCOUNTS,
    computeLayeredGraphLayout,
    traceMoneyTrailLocally,
} from "../moneyTrailLayout";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function MoneyTrailExplorer() {
    const [sourceAccount, setSourceAccount] = useState("ACC-1001");
    const [targetAccount, setTargetAccount] = useState("");
    const [maxHops, setMaxHops] = useState(5);
    const [selectedPathId, setSelectedPathId] = useState("PATH-01");
    const [mode, setMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [trailData, setTrailData] = useState(() =>
        traceMoneyTrailLocally("ACC-1001", "", 5)
    );

    async function runTrace(e) {
        e?.preventDefault();
        setError("");
        const src = sourceAccount.trim().toUpperCase();
        const dst = targetAccount.trim().toUpperCase();

        if (API_BASE) {
            setLoading(true);
            try {
                const params = new URLSearchParams({ max_hops: String(maxHops) });
                if (dst) params.set("target_account", dst);
                const res = await fetch(
                    `${API_BASE}/api/trail/trace/${encodeURIComponent(src)}?${params.toString()}`
                );
                if (!res.ok) {
                    const errBody = await res.json().catch(() => ({}));
                    throw new Error(errBody.detail || `Backend returned ${res.status}`);
                }
                const data = await res.json();
                setTrailData(data);
                setSelectedPathId(data.paths?.[0]?.path_id || "");
                setMode("backend");
                setLoading(false);
                return;
            } catch (err) {
                if (String(err.message || "").includes("Unknown")) {
                    setError(err.message);
                    setLoading(false);
                    return;
                }
            }
            setLoading(false);
        }

        try {
            const localData = traceMoneyTrailLocally(src, dst, maxHops);
            setTrailData(localData);
            setSelectedPathId(localData.paths?.[0]?.path_id || "");
            setMode("local");
        } catch (err) {
            setError(err.message || "Unable to trace money trail.");
        }
    }

    const activePath = useMemo(() => {
        if (!trailData?.paths?.length) return null;
        return (
            trailData.paths.find((p) => p.path_id === selectedPathId) ||
            trailData.paths[0]
        );
    }, [trailData, selectedPathId]);

    const highlightedTxIds = useMemo(() => {
        return new Set((activePath?.hops || []).map((h) => h.tx_id));
    }, [activePath]);

    const layout = useMemo(() => {
        if (!trailData) return { nodes: [], width: 760, height: 300 };
        return computeLayeredGraphLayout(
            trailData.graph_nodes,
            trailData.graph_edges,
            trailData.source_account
        );
    }, [trailData]);

    const nodePositions = useMemo(() => {
        const map = new Map();
        for (const node of layout.nodes) {
            map.set(node.account_id, node);
        }
        return map;
    }, [layout]);

    return (
        <section className="mx-auto max-w-6xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Multi-Hop Money Trail & Mule Ring Tracer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Trace rapid fund layering across mule accounts, isolate fastest exit paths, and flag high-velocity pass-through nodes.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Graph Engine: {mode === "backend" ? "NetworkX Live" : "Client Traversal"}
                </span>
            </div>

            <form
                onSubmit={runTrace}
                className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:grid-cols-4"
            >
                <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Origin Account
                    </label>
                    <select
                        value={sourceAccount}
                        onChange={(e) => setSourceAccount(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-500 focus:outline-none"
                    >
                        {Object.entries(SEED_TRAIL_ACCOUNTS).map(([accId, meta]) => (
                            <option key={accId} value={accId}>
                                {accId} ({meta.holder})
                            </option>
                        ))}
                    </select>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Target Sink (Optional)
                    </label>
                    <select
                        value={targetAccount}
                        onChange={(e) => setTargetAccount(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-500 focus:outline-none"
                    >
                        <option value="">All Downstream Cash-Out Sinks</option>
                        {Object.entries(SEED_TRAIL_ACCOUNTS).map(([accId, meta]) => (
                            <option key={accId} value={accId}>
                                {accId} ({meta.bank})
                            </option>
                        ))}
                    </select>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Max Hop Depth ({maxHops})
                    </label>
                    <input
                        type="range"
                        min={1}
                        max={6}
                        value={maxHops}
                        onChange={(e) => setMaxHops(Number(e.target.value))}
                        className="mt-3 w-full accent-cyan-400"
                    />
                </div>

                <div className="flex items-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="w-full rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Tracing..." : "Trace Fund Flow"}
                    </button>
                </div>
            </form>

            {error && (
                <div className="rounded-xl border border-red-500/40 bg-red-950/30 p-4 text-sm text-red-200">
                    {error}
                </div>
            )}

            {trailData && (
                <>
                    <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-950 p-4">
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-2">
                            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Directed Flow Topology ({trailData.graph_nodes.length} Accounts •{" "}
                                {trailData.graph_edges.length} Transfers)
                            </span>
                            {activePath && (
                                <span className="text-xs text-cyan-300">
                                    Highlighting {activePath.path_id} ({activePath.hop_count} hops •{" "}
                                    {activePath.total_latency_seconds}s total latency)
                                </span>
                            )}
                        </div>

                        <svg
                            viewBox={`0 0 ${layout.width} ${layout.height}`}
                            className="h-72 w-full min-w-[720px]"
                        >
                            <defs>
                                <marker
                                    id="arrow-active"
                                    viewBox="0 0 10 10"
                                    refX="26"
                                    refY="5"
                                    markerWidth="6"
                                    markerHeight="6"
                                    orient="auto-start-reverse"
                                >
                                    <path d="M 0 1 L 10 5 L 0 9 z" fill="#22d3ee" />
                                </marker>
                                <marker
                                    id="arrow-muted"
                                    viewBox="0 0 10 10"
                                    refX="26"
                                    refY="5"
                                    markerWidth="6"
                                    markerHeight="6"
                                    orient="auto-start-reverse"
                                >
                                    <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
                                </marker>
                            </defs>

                            {trailData.graph_edges.map((edge) => {
                                const from = nodePositions.get(edge.source);
                                const to = nodePositions.get(edge.target);
                                if (!from || !to) return null;
                                const isHighlighted = highlightedTxIds.has(edge.tx_id);
                                const midX = (from.x + to.x) / 2;
                                const midY = (from.y + to.y) / 2 - 8;

                                return (
                                    <g key={edge.tx_id}>
                                        <line
                                            x1={from.x}
                                            y1={from.y}
                                            x2={to.x}
                                            y2={to.y}
                                            stroke={isHighlighted ? "#22d3ee" : "#334155"}
                                            strokeWidth={isHighlighted ? 3 : 1.5}
                                            markerEnd={
                                                isHighlighted ? "url(#arrow-active)" : "url(#arrow-muted)"
                                            }
                                        />
                                        <text
                                            x={midX}
                                            y={midY}
                                            textAnchor="middle"
                                            className={`text-[10px] font-mono ${isHighlighted ? "fill-cyan-200 font-bold" : "fill-slate-400"
                                                }`}
                                        >
                                            ₹{(edge.amount / 1000).toFixed(0)}k • {edge.latency_seconds}s
                                        </text>
                                    </g>
                                );
                            })}

                            {layout.nodes.map((node) => {
                                const isOrigin = node.account_id === trailData.source_account;
                                const isSink = node.role === "cashout_sink";
                                const strokeColor = isOrigin
                                    ? "#38bdf8"
                                    : isSink
                                        ? "#f87171"
                                        : "#fbbf24";

                                return (
                                    <g key={node.account_id} transform={`translate(${node.x}, ${node.y})`}>
                                        <circle
                                            r="22"
                                            fill="#0f172a"
                                            stroke={strokeColor}
                                            strokeWidth="2.5"
                                        />
                                        <text
                                            y="4"
                                            textAnchor="middle"
                                            className="fill-white font-mono text-[10px] font-bold"
                                        >
                                            {node.account_id.replace("ACC-", "")}
                                        </text>
                                        <text
                                            y="36"
                                            textAnchor="middle"
                                            className="fill-slate-200 text-[10px] font-semibold"
                                        >
                                            {node.account_id}
                                        </text>
                                        <text
                                            y="48"
                                            textAnchor="middle"
                                            className="fill-slate-400 text-[9px]"
                                        >
                                            {node.bank}
                                        </text>
                                    </g>
                                );
                            })}
                        </svg>
                    </div>

                    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                        <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
                                Detected Multi-Hop Chains ({trailData.path_count})
                            </h3>
                            <div className="space-y-2.5">
                                {trailData.paths.map((path) => {
                                    const selected = activePath?.path_id === path.path_id;
                                    return (
                                        <button
                                            key={path.path_id}
                                            type="button"
                                            onClick={() => setSelectedPathId(path.path_id)}
                                            className={`w-full rounded-xl border p-3.5 text-left transition ${selected
                                                    ? "border-cyan-500 bg-cyan-950/30"
                                                    : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                                                }`}
                                        >
                                            <div className="flex flex-wrap items-center justify-between gap-2">
                                                <span className="font-mono text-xs font-bold text-cyan-300">
                                                    {path.path_id} • {path.hop_count} Hops
                                                </span>
                                                <div className="flex items-center gap-2">
                                                    {path.is_fastest_chain && (
                                                        <span className="rounded bg-red-500/20 px-2 py-0.5 text-[10px] font-bold uppercase text-red-300">
                                                            Fastest Exit ({path.total_latency_seconds}s)
                                                        </span>
                                                    )}
                                                    <span className="font-mono text-xs text-slate-300">
                                                        Min ₹{path.bottleneck_amount.toLocaleString("en-IN")}
                                                    </span>
                                                </div>
                                            </div>
                                            <div className="mt-2 font-mono text-xs text-slate-200">
                                                {path.nodes.join(" → ")}
                                            </div>
                                        </button>
                                    );
                                })}
                            </div>
                        </div>

                        <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
                                Rapid Pass-Through Mule Nodes ({trailData.passthrough_nodes.length})
                            </h3>
                            {trailData.passthrough_nodes.length === 0 ? (
                                <p className="text-sm text-slate-400">
                                    No intermediate pass-through nodes in this subgraph.
                                </p>
                            ) : (
                                <div className="space-y-2.5">
                                    {trailData.passthrough_nodes.map((node) => (
                                        <div
                                            key={node.account_id}
                                            className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                        >
                                            <div className="flex items-center justify-between gap-2">
                                                <div>
                                                    <span className="font-mono text-sm font-bold text-white">
                                                        {node.account_id}
                                                    </span>
                                                    <span className="ml-2 text-xs text-slate-400">
                                                        {node.holder} ({node.bank})
                                                    </span>
                                                </div>
                                                <span
                                                    className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${node.rapid_passthrough
                                                            ? "bg-red-500/20 text-red-300"
                                                            : "bg-amber-500/20 text-amber-300"
                                                        }`}
                                                >
                                                    Velocity {node.velocity_score}/100
                                                </span>
                                            </div>
                                            <div className="mt-2 grid grid-cols-3 gap-2 text-xs text-slate-400">
                                                <div>
                                                    Inflow:{" "}
                                                    <span className="font-mono text-slate-200">
                                                        ₹{node.total_inflow.toLocaleString("en-IN")}
                                                    </span>
                                                </div>
                                                <div>
                                                    Pass-Through:{" "}
                                                    <span className="font-mono text-slate-200">
                                                        {(node.pass_through_ratio * 100).toFixed(1)}%
                                                    </span>
                                                </div>
                                                <div>
                                                    Avg Hold:{" "}
                                                    <span className="font-mono text-slate-200">
                                                        {node.avg_exit_latency_sec}s
                                                    </span>
                                                </div>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </>
            )}
        </section>
    );
}