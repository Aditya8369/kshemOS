import React, { useState } from "react";
import National1930QueueDrawer from "../components/National1930QueueDrawer";

export default function OfficerCommandCenter() {
    const [is1930DrawerOpen, setIs1930DrawerOpen] = useState(false);
    const [live1930Count, setLive1930Count] = useState(0);

    return (
        <div className="min-h-screen bg-slate-950 text-slate-100">
            {/* Existing Command Center Header / Action Bar */}
            <header className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
                <h1 className="text-xl font-bold tracking-tight">Officer Command Center</h1>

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

            {/* Slide-over National 1930 Live Queue Status Drawer */}
            <National1930QueueDrawer
                isOpen={is1930DrawerOpen}
                onClose={() => setIs1930DrawerOpen(false)}
                onQueueCountChange={setLive1930Count}
            />
        </div>
    );
}