import { useEffect, useState } from "react";
import {
    addGuardianContact,
    deleteGuardianContact,
    dispatchSilentSosAlert,
    exchangeCitizenToken,
    fetchGuardians,
    fetchSosHistory,
    getGuardianToken,
    refreshSosAlert,
    setGuardianToken,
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
    const [alerts, setAlerts] = useState([]);
    const [tokenInput, setTokenInput] = useState("");
    const [connected, setConnected] = useState(() => Boolean(getGuardianToken()));
    const [updatingAlert, setUpdatingAlert] = useState(null);
    const [error, setError] = useState("");

    useEffect(() => {
        setScamScore(activeScamScore);
    }, [activeScamScore]);

    useEffect(() => {
        let active = true;
        Promise.all([fetchGuardians(), fetchSosHistory()]).then(([{ guardians: list, mode }, history]) => {
            if (!active) return;
            setGuardians(list);
            setSyncMode(mode);
            setAlerts(history);
        }).catch((err) => {
            if (active) setError(err.message);
        });
        return () => {
            active = false;
        };
    }, [connected]);

    async function changeConnection(token) {
        const entered = String(token || "").trim();
        if (entered) {
            try {
                // Prefer a minted citizen JWT; fall back to the pasted
                // credential itself (valid if it already is a citizen token).
                await exchangeCitizenToken(entered);
            } catch {
                setGuardianToken(entered);
            }
        } else {
            setGuardianToken("");
        }
        setConnected(Boolean(getGuardianToken()));
        setTokenInput("");
        setGuardians([]);
        setAlerts([]);
        setError("");
    }

    async function updateAlert(alertId, retry) {
        setUpdatingAlert(alertId);
        setError("");
        try {
            const updated = await refreshSosAlert(alertId, retry);
            setAlerts((current) => current.map((alert) => alert.alert_id === alertId ? updated : alert));
        } catch (err) {
            setError(err.message);
        } finally {
            setUpdatingAlert(null);
        }
    }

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
        try {
            await deleteGuardianContact(guardianId);
            setGuardians((prev) => prev.filter((g) => g.guardian_id !== guardianId));
        } catch (err) {
            setError(err.message);
        }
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
            setAlerts((current) => [alert, ...current].slice(0, 25));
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
                        Send a silent safety alert to trusted contacts and check their delivery status.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    {syncMode === "backend" ? "Connected to Guardian service" : "Simulation"}
                </span>
            </div>

            {connected ? (
                <button type="button" disabled={dispatching || Boolean(updatingAlert)} onClick={() => changeConnection("")}>Disconnect citizen account</button>
            ) : (
                <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
                    event.preventDefault();
                    changeConnection(tokenInput.trim());
                }}>
                    <label className="text-sm">
                        Citizen access token
                        <input type="password" autoComplete="off" value={tokenInput} onChange={(event) => setTokenInput(event.target.value)}
                            className="ml-2 rounded border border-slate-700 bg-slate-950 p-2" />
                    </label>
                    <button type="submit" disabled={!tokenInput.trim() || dispatching}>Connect</button>
                </form>
            )}

            <div className="rounded-2xl border border-red-500/40 bg-red-950/20 p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="max-w-xl space-y-1">
                        <span className="inline-block rounded bg-red-500/20 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-red-300">
                            Silent Trigger — Zero Audio Cue
                        </span>
                        <h3 className="text-lg font-bold text-white">
                            Trigger a silent Guardian SOS
                        </h3>
                        <p className="text-xs text-slate-300">
                            {connected ? "Check delivery outcomes in SOS history." : "Simulation alerts stay on this device."}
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

            <section className="space-y-3 rounded-2xl border border-slate-800 p-5">
                <h3 className="font-bold text-white">SOS delivery history</h3>
                {!alerts.length && <p className="text-sm text-slate-400">No SOS alerts yet.</p>}
                {alerts.map((alert) => {
                    const contacts = alert.guardians_notified;
                    const failed = contacts.some((contact) => contact.delivery_status === "failed");
                    const inProgress = contacts.some((contact) => ["queued", "sent"].includes(contact.delivery_status));
                    return (
                        <details key={alert.alert_id} className="rounded-lg border border-slate-700 p-3">
                            <summary className="cursor-pointer text-sm">
                                {new Date(alert.timestamp).toLocaleString()} · {contacts.length} contacts
                                {alert.mode === "simulation" && " · Simulation"}
                            </summary>
                            {alert.officer_queue_status === "incident_created" && alert.incident_id && (
                                <p className="mt-2 text-sm">Officer incident {alert.incident_id} created.</p>
                            )}
                            {alert.officer_queue_status === "failed" && (
                                <p className="mt-2 text-sm" role="status">Officer incident could not be created.</p>
                            )}
                            <ul className="mt-2 space-y-1 text-sm">
                                {contacts.map((contact) => (
                                    <li key={contact.guardian_id}>
                                        {contact.name} ({contact.channel}) · <span className="capitalize">{contact.delivery_status}</span>
                                    </li>
                                ))}
                            </ul>
                            <div className="mt-2 flex flex-wrap gap-4 text-sm">
                                {connected && inProgress && (
                                    <button type="button" disabled={Boolean(updatingAlert)} onClick={() => updateAlert(alert.alert_id, false)}>
                                        Refresh delivery status
                                    </button>
                                )}
                                {connected && failed && (
                                    <button type="button" disabled={Boolean(updatingAlert)} onClick={() => updateAlert(alert.alert_id, true)}>
                                        Retry failed deliveries
                                    </button>
                                )}
                            </div>
                        </details>
                    );
                })}
            </section>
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
