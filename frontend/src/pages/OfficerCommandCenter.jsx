import React, { useState } from "react";
import National1930QueueDrawer from "../components/National1930QueueDrawer";
import useIncidentFeed from "../components/incidentDashboard/useIncidentFeed";

export default function OfficerCommandCenter() {
    const [is1930DrawerOpen, setIs1930DrawerOpen] = useState(false);
    const [live1930Count, setLive1930Count] = useState(0);
    const { wsConnected, latestAlert } = useIncidentFeed({ enabled: true });

    return (
        <div className="min-h-screen bg-slate-950 text-slate-100">
            {/* Existing Command Center Header / Action Bar */}
            <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-6 py-4">
                <div className="flex items-center gap-3">
                    <h1 className="text-xl font-bold tracking-tight">Officer Command Center</h1>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-300">
                        <span className={`h-2 w-2 rounded-full ${wsConnected ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
                        {wsConnected ? "Connected (Real-Time)" : "Connected (Polling Fallback)"}
                    </span>
                </div>

                {/* National 1930 Live Queue Trigger Button */}
                <button
                    type="button"
                    onClick={() => setIs1930DrawerOpen(true)}
                    className="inline-flex items-center gap-2 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25"
                >
                    <span className="h-2 w-2 rounded-full bg-emerald-400" />
                    <span>National 1930 Live Queue</span>
                    <span className="rounded-full bg-cyan-500/30 px-2 py-0.5 font-mono text-[11px] text-white">
                        {live1930Count}
                    </span>
                </button>
            </header>

            {/* ...Existing OfficerCommandCenter fraud-graph & agent panels... */}
            {latestAlert && (
                <div className="fixed bottom-4 right-4 z-50 max-w-sm rounded-xl border border-rose-500/50 bg-slate-900 p-4 text-xs shadow-2xl">
                    <div className="font-mono font-bold uppercase text-rose-300">
                        🚨 {latestAlert.event_type} (P0/P1 Alert)
                    </div>
                    <div className="mt-1 text-slate-200">
                        {latestAlert.incident?.category || latestAlert.ack?.status || "New high-priority event"} — {latestAlert.region || "National"}
                    </div>
                </div>
            )}

            {/* Slide-over National 1930 Live Queue Status Drawer */}
            <National1930QueueDrawer
                isOpen={is1930DrawerOpen}
                onClose={() => setIs1930DrawerOpen(false)}
                onQueueCountChange={setLive1930Count}
            />
        </div>
    );
}