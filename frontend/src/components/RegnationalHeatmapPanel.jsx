import { useEffect, useState } from "react";
import {
    REGION_COORDS,
    TYPOLOGY_LABELS,
    computeHeatmapLocally,
} from "../surgeMetrics";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const WINDOWS = [2, 6, 12, 24];

export default function RegionalHeatmapPanel() {
    const [windowHours, setWindowHours] = useState(6);
    const [selectedTypology, setSelectedTypology] = useState("all");
    const [localExtraEvents, setLocalExtraEvents] = useState([]);
    const [engineMode, setEngineMode] = useState("local");
    const [heatmap, setHeatmap] = useState(() => computeHeatmapLocally(6, []));

    const [simRegion, setSimRegion] = useState("Pune");
    const [simTypology, setSimTypology] = useState("digital_arrest");

    useEffect(() => {
        let active = true;
        async function load() {
            if (API_BASE) {
                try {
                    const res = await fetch(
                        `${API_BASE}/api/analytics/heatmap?window_hours=${windowHours}`
                    );
                    if (res.ok) {
                        const data = await res.json();
                        if (!active) return;
                        setHeatmap(data);
                        setEngineMode("backend");
                        return;
                    }
                } catch {
                    // Fall back to local computation
                }
            }
            if (!active) return;
            setHeatmap(computeHeatmapLocally(windowHours, localExtraEvents));
            setEngineMode("local");
        }
        load();
        return () => {
            active = false;
        };
    }, [windowHours, localExtraEvents]);

    async function handleInjectSpike() {
        if (API_BASE) {
            try {
                const res = await fetch(`${API_BASE}/api/analytics/telemetry`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        region: simRegion,
                        typology: simTypology,
                        loss_inr: 175000,
                    }),
                });
                if (res.ok) {
                    const refreshed = await fetch(
                        `${API_BASE}/api/analytics/heatmap?window_hours=${windowHours}`
                    );
                    if (refreshed.ok) {
                        setHeatmap(await refreshed.json());
                        setEngineMode("backend");
                        return;
                    }
                }
            } catch {
                // Fall back to local state update
            }
        }

        setLocalExtraEvents((prev) => [
            ...prev,
            {
                region: simRegion,
                typology: simTypology,
                hours_ago: 0.05,
                loss_inr: 175000,
            },
        ]);
    }

    const visibleClusters = heatmap.clusters.filter((cluster) => {
        if (selectedTypology === "all") return true;
        return (cluster.typology_breakdown?.[selectedTypology] || 0) > 0;
    });

    return (
        <section className="mx-auto max-w-6xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Regional Scam Heatmap & Early Warning Feed
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Rolling-window clustering of incident velocity and scam typologies to detect regional outbreaks before SLA breaches.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Telemetry: {engineMode === "backend" ? "FastAPI Live" : "Local Stream"}
                </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs uppercase tracking-wider text-slate-400">
                        Active Incidents ({windowHours}h Window)
                    </div>
                    <div className="mt-1 font-mono text-3xl font-extrabold text-white">
                        {heatmap.total_active_incidents}
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs uppercase tracking-wider text-slate-400">
                        At-Risk Disputed Volume
                    </div>
                    <div className="mt-1 font-mono text-3xl font-extrabold text-cyan-300">
                        ₹{(heatmap.total_window_loss_inr / 100000).toFixed(2)}L
                    </div>
                </div>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs uppercase tracking-wider text-slate-400">
                        Active Surge Alerts
                    </div>
                    <div className="mt-1 font-mono text-3xl font-extrabold text-red-400">
                        {heatmap.surge_alert_count}
                    </div>
                </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold uppercase text-slate-400">
                        Rolling Window:
                    </span>
                    {WINDOWS.map((hrs) => (
                        <button
                            key={hrs}
                            type="button"
                            onClick={() => setWindowHours(hrs)}
                            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${windowHours === hrs
                                    ? "bg-cyan-500 text-slate-950"
                                    : "border border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600"
                                }`}
                        >
                            Last {hrs}h
                        </button>
                    ))}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold uppercase text-slate-400">
                        Typology Filter:
                    </span>
                    <select
                        value={selectedTypology}
                        onChange={(e) => setSelectedTypology(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    >
                        <option value="all">All Scam Vectors</option>
                        {Object.entries(TYPOLOGY_LABELS).map(([key, label]) => (
                            <option key={key} value={key}>
                                {label}
                            </option>
                        ))}
                    </select>
                </div>
            </div>

            {heatmap.surge_alerts.length > 0 && (
                <div className="space-y-2.5 rounded-2xl border border-red-500/40 bg-red-950/20 p-5">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-red-300">
                        Automated Surge Alerts ({heatmap.surge_alerts.length})
                    </h3>
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                        {heatmap.surge_alerts.map((alert) => (
                            <div
                                key={alert.alert_id}
                                className="rounded-xl border border-red-500/30 bg-slate-950/80 p-3.5"
                            >
                                <div className="flex items-center justify-between gap-2">
                                    <span className="font-bold text-white">
                                        {alert.region} —{" "}
                                        {TYPOLOGY_LABELS[alert.dominant_typology] ||
                                            alert.dominant_typology}
                                    </span>
                                    <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono text-xs font-bold text-red-300">
                                        {alert.surge_multiplier}x Baseline
                                    </span>
                                </div>
                                <p className="mt-1.5 text-xs text-slate-300">
                                    {alert.recommended_action}
                                </p>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                {visibleClusters.map((cluster) => {
                    const isCritical = cluster.alert_level === "critical_surge";
                    const isElevated = cluster.alert_level === "elevated_spike";
                    const borderClass = isCritical
                        ? "border-red-500/60 bg-red-950/15"
                        : isElevated
                            ? "border-amber-500/50 bg-amber-950/15"
                            : "border-slate-800 bg-slate-900/60";

                    return (
                        <div
                            key={cluster.region}
                            className={`space-y-3 rounded-2xl border p-5 ${borderClass}`}
                        >
                            <div className="flex items-start justify-between gap-2">
                                <div>
                                    <h4 className="text-lg font-bold text-white">
                                        {cluster.region}
                                    </h4>
                                    <div className="text-xs text-slate-400">
                                        {cluster.state} • {cluster.officers_on_duty} officers on duty
                                    </div>
                                </div>
                                <span
                                    className={`rounded-full px-2.5 py-0.5 font-mono text-xs font-bold ${isCritical
                                            ? "bg-red-500/20 text-red-300"
                                            : isElevated
                                                ? "bg-amber-500/20 text-amber-300"
                                                : "bg-emerald-500/15 text-emerald-300"
                                        }`}
                                >
                                    Heat {cluster.heat_intensity}
                                </span>
                            </div>

                            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                                <div
                                    className={`h-full ${isCritical
                                            ? "bg-red-500"
                                            : isElevated
                                                ? "bg-amber-400"
                                                : "bg-cyan-400"
                                        }`}
                                    style={{ width: `${cluster.heat_intensity}%` }}
                                />
                            </div>

                            <div className="grid grid-cols-3 gap-2 text-xs">
                                <div className="rounded-lg bg-slate-950/70 p-2">
                                    <div className="text-[10px] uppercase text-slate-500">
                                        Incidents
                                    </div>
                                    <div className="font-mono font-bold text-white">
                                        {cluster.active_incidents}
                                    </div>
                                </div>
                                <div className="rounded-lg bg-slate-950/70 p-2">
                                    <div className="text-[10px] uppercase text-slate-500">
                                        Velocity
                                    </div>
                                    <div className="font-mono font-bold text-cyan-300">
                                        {cluster.velocity_per_hour}/hr
                                    </div>
                                </div>
                                <div className="rounded-lg bg-slate-950/70 p-2">
                                    <div className="text-[10px] uppercase text-slate-500">
                                        Surge
                                    </div>
                                    <div className="font-mono font-bold text-amber-300">
                                        {cluster.surge_multiplier}x
                                    </div>
                                </div>
                            </div>

                            <div className="space-y-1.5 pt-1">
                                <div className="text-[11px] font-semibold uppercase text-slate-400">
                                    Typology Breakdown
                                </div>
                                <div className="flex flex-wrap gap-1.5">
                                    {Object.entries(cluster.typology_breakdown)
                                        .filter(([, count]) => count > 0)
                                        .map(([typ, count]) => (
                                            <span
                                                key={typ}
                                                className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-200"
                                            >
                                                {TYPOLOGY_LABELS[typ] || typ}:{" "}
                                                <strong className="text-cyan-300">{count}</strong>
                                            </span>
                                        ))}
                                </div>
                            </div>
                        </div>
                    );
                })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
                <div className="text-xs text-slate-300">
                    <strong className="text-white">Live Outbreak Drill:</strong> Simulate an incoming report burst to test surge alert thresholds.
                </div>
                <div className="flex flex-wrap items-center gap-2">
                    <select
                        value={simRegion}
                        onChange={(e) => setSimRegion(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    >
                        {Object.keys(REGION_COORDS).map((r) => (
                            <option key={r} value={r}>
                                {r}
                            </option>
                        ))}
                    </select>
                    <select
                        value={simTypology}
                        onChange={(e) => setSimTypology(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    >
                        {Object.entries(TYPOLOGY_LABELS).map(([k, v]) => (
                            <option key={k} value={k}>
                                {v}
                            </option>
                        ))}
                    </select>
                    <button
                        type="button"
                        onClick={handleInjectSpike}
                        className="rounded-lg bg-cyan-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
                    >
                        + Inject Incident Spike
                    </button>
                </div>
            </div>
        </section>
    );
}