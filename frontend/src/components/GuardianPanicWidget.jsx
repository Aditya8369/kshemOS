import { useEffect, useState } from "react";
import {
    addGuardianContact,
    deleteGuardianContact,
    dispatchSilentSosAlert,
    fetchGuardians,
    loadLocalSosHistory,
} from "../guardianStore";

export default function GuardianPanicWidget({
    activeScamScore = 88,
    defaultCallerClaims = "Caller claims to be CBI / TRAI officer threatening digital arrest",
    defaultRegion = "Pune",
}) {
    const [guardians, setGuardians] = useState([]);
    const [syncMode, setSyncMode] = useState("local");
    const [name, setName] = useState("");
    const [relation, setRelation] = useState("Family");
    const [phone, setPhone] = useState("");
    const [channel, setChannel] = useState("SMS + WhatsApp");

    const [scamScore, setScamScore] = useState(activeScamScore);
    const [callerClaims, setCallerClaims] = useState(defaultCallerClaims);
    const [callerNumber, setCallerNumber] = useState("+91-9800001122");
    const [region, setRegion] = useState(defaultRegion);
    const [notes, setNotes] = useState("");

    const [dispatching, setDispatching] = useState(false);
    const [lastAlert, setLastAlert] = useState(() => loadLocalSosHistory()[0] || null);
    const [error, setError] = useState("");

    useEffect(() => {
        setScamScore(activeScamScore);
    }, [activeScamScore]);

    useEffect(() => {
        let active = true;
        fetchGuardians().then(({ guardians: list, mode }) => {
            if (!active) return;
            setGuardians(list);
            setSyncMode(mode);
        });
        return () => {
            active = false;
        };
    }, []);

    async function handleAddGuardian(e) {
        e.preventDefault();
        setError("");
        try {
            const { guardian, mode } = await addGuardianContact({
                name,
                relation,
                phone,
                channel,
            });
            setGuardians((prev) => [...prev, guardian]);
            setSyncMode(mode);
            setName("");
            setPhone("");
        } catch (err) {
            setError(err.message || "Could not add guardian.");
        }
    }

    async function handleRemoveGuardian(guardianId) {
        await deleteGuardianContact(guardianId);
        setGuardians((prev) => prev.filter((g) => g.guardian_id !== guardianId));
    }

    async function handleSilentSos() {
        setError("");
        setDispatching(true);
        try {
            const { alert, mode } = await dispatchSilentSosAlert({
                scamScore,
                callerClaims,
                callerNumber,
                region,
                notes,
            });
            setLastAlert(alert);
            setSyncMode(mode);
        } catch (err) {
            setError(err.message || "SOS dispatch failed.");
        } finally {
            setDispatching(false);
        }
    }

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Suraksha Circle — Silent Guardian SOS
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Silently alert trusted family contacts and escalate an elevated-priority incident to officers without tipping off the caller.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Sync: {syncMode === "backend" ? "FastAPI Live" : "Local Fallback"}
                </span>
            </div>

            <div className="rounded-2xl border border-red-500/40 bg-red-950/20 p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="max-w-xl space-y-1">
                        <span className="inline-block rounded bg-red-500/20 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-red-300">
                            Silent Trigger — Zero Audio Cue
                        </span>
                        <h3 className="text-lg font-bold text-white">
                            Discreetly Dispatch Live Scam Snapshot
                        </h3>
                        <p className="text-xs text-slate-300">
                            Sends your current scam risk score, caller claims, and timestamp to {guardians.length}{" "}
                            {guardians.length === 1 ? "guardian" : "guardians"} and opens a priority officer callback ticket.
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={handleSilentSos}
                        disabled={dispatching}
                        className="rounded-xl bg-red-600 px-6 py-3 text-sm font-bold uppercase tracking-wide text-white shadow-lg shadow-red-950/60 transition hover:bg-red-500 disabled:opacity-50"
                    >
                        {dispatching ? "Dispatching..." : "Trigger Silent SOS"}
                    </button>
                </div>

                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Active Scam Risk Score (0–100)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={100}
                            value={scamScore}
                            onChange={(e) => setScamScore(Number(e.target.value))}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-red-400 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Caller Number / Handle
                        </label>
                        <input
                            type="text"
                            value={callerNumber}
                            onChange={(e) => setCallerNumber(e.target.value)}
                            placeholder="+91-98XXXXXXXX"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-red-400 focus:outline-none"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Caller Claims / Coercion Script
                        </label>
                        <input
                            type="text"
                            value={callerClaims}
                            onChange={(e) => setCallerClaims(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-red-400 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Region / City
                        </label>
                        <input
                            type="text"
                            value={region}
                            onChange={(e) => setRegion(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-red-400 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Silent Context Note (Optional)
                        </label>
                        <input
                            type="text"
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            placeholder="e.g. Asking me to stay on Skype video"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-red-400 focus:outline-none"
                        />
                    </div>
                </div>
            </div>

            {lastAlert && (
                <div className="space-y-3 rounded-2xl border border-emerald-500/40 bg-emerald-950/20 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
                            <span className="text-sm font-bold text-emerald-200">
                                SOS Dispatched — {lastAlert.alert_id} (Incident {lastAlert.incident_id})
                            </span>
                        </div>
                        <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-xs font-semibold uppercase text-amber-300">
                            Officer Priority: {lastAlert.triage_priority}
                        </span>
                    </div>
                    <p className="text-xs text-slate-300">
                        Timestamp: <span className="font-mono">{lastAlert.timestamp}</span> • Risk Score:{" "}
                        <span className="font-mono font-bold text-white">
                            {lastAlert.snapshot.active_scam_score}/100
                        </span>{" "}
                        • Claim: {lastAlert.snapshot.caller_claims}
                    </p>
                    <div className="flex flex-wrap gap-2 pt-1">
                        {lastAlert.guardians_notified.map((g) => (
                            <span
                                key={g.guardian_id}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-slate-200"
                            >
                                Notified {g.name} ({g.channel})
                            </span>
                        ))}
                    </div>
                </div>
            )}

            <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                <h3 className="text-base font-bold text-white">
                    Trusted Guardian Registry ({guardians.length})
                </h3>

                <form onSubmit={handleAddGuardian} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <input
                        type="text"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Guardian Name"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                    />
                    <input
                        type="text"
                        value={relation}
                        onChange={(e) => setRelation(e.target.value)}
                        placeholder="Relation (e.g. Parent)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                    />
                    <input
                        type="text"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+91-98XXXXXXXX"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                    />
                    <button
                        type="submit"
                        className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
                    >
                        Add Guardian
                    </button>
                </form>

                {error && <p className="text-xs text-red-400">{error}</p>}

                <ul className="divide-y divide-slate-800">
                    {guardians.map((g) => (
                        <li
                            key={g.guardian_id}
                            className="flex flex-wrap items-center justify-between gap-3 py-3"
                        >
                            <div>
                                <div className="font-semibold text-slate-100">
                                    {g.name}{" "}
                                    <span className="ml-2 rounded bg-slate-800 px-2 py-0.5 text-xs font-normal text-slate-300">
                                        {g.relation}
                                    </span>
                                </div>
                                <div className="mt-0.5 font-mono text-xs text-slate-400">
                                    {g.phone} • {g.channel}
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => handleRemoveGuardian(g.guardian_id)}
                                className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 transition hover:border-red-500/60 hover:text-red-300"
                            >
                                Remove
                            </button>
                        </li>
                    ))}
                </ul>
            </div>
        </section>
    );
}