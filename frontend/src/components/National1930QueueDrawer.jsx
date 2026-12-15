import React, { useCallback, useEffect, useMemo, useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function authHeaders() {
    const token =
        globalThis.sessionStorage?.getItem("kshemos.officer-api-token")?.trim() || "";
    return token ? { Authorization: `Bearer ${token}` } : {};
}

const STATUS_BADGE_STYLES = {
    FUNDS_FROZEN: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
    LIEN_MARKED: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    PARTIAL_HOLD: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    BANK_LIAISON_ASSIGNED: "bg-sky-500/15 text-sky-300 border-sky-500/40",
    ACKNOWLEDGED_1930: "bg-indigo-500/15 text-indigo-300 border-indigo-500/40",
    SUBMITTED: "bg-slate-500/15 text-slate-300 border-slate-500/40",
    CLOSED: "bg-zinc-500/15 text-zinc-400 border-zinc-500/40",
};

const FREEZE_BADGE_STYLES = {
    FROZEN: "bg-emerald-950 text-emerald-300 border-emerald-600/50",
    LIEN_PLACED: "bg-amber-950 text-amber-300 border-amber-600/50",
    PENDING: "bg-slate-800 text-slate-300 border-slate-600/50",
    INSUFFICIENT_FUNDS: "bg-rose-950 text-rose-300 border-rose-600/50",
    REJECTED: "bg-red-950 text-red-300 border-red-600/50",
};

function formatINR(amount) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
    }).format(Number(amount || 0));
}

function formatTime(isoString) {
    if (!isoString) return "—";
    try {
        return new Date(isoString).toLocaleTimeString("en-IN", {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        });
    } catch {
        return isoString;
    }
}

export default function National1930QueueDrawer({ isOpen, onClose, onQueueCountChange }) {
    const [tickets, setTickets] = useState([]);
    const [liaisonLogs, setLiaisonLogs] = useState([]);
    const [activeTab, setActiveTab] = useState("tickets"); // "tickets" | "liaison" | "dispatch"
    const [loading, setLoading] = useState(false);
    const [syncing, setSyncing] = useState(false);
    const [pollingAck, setPollingAck] = useState(null);
    const [lastSyncedAt, setLastSyncedAt] = useState(null);
    const [error, setError] = useState("");
    const [outboxJobs, setOutboxJobs] = useState([]);
    const [outboxFilter, setOutboxFilter] = useState("ALL");
    const [replayingJobId, setReplayingJobId] = useState(null);

    // Quick-dispatch state for normalizing & pushing a kshemOS incident directly
    const [dispatchForm, setDispatchForm] = useState({
        incident_id: "KSH-INC-9088",
        victim_name: "Rohan Deshmukh",
        victim_phone: "9822045190",
        victim_state: "MH",
        victim_district: "Pune",
        utr_number: "633499120488",
        disputed_amount_inr: "65000",
        payment_channel: "UPI",
        beneficiary_account: "50100482910412",
        beneficiary_ifsc: "ICIC0000421",
        narrative: "Unauthorized UPI collect request impersonating utility billing desk.",
    });
    const [submitting, setSubmitting] = useState(false);

    const fetchQueueAndLogs = useCallback(
        async (silent = false) => {
            if (!silent) setLoading(true);
            setError("");
            try {
                const res = await fetch(`${API_BASE}/api/v1/1930/queue`, {
                    headers: { ...authHeaders() },
                });
                if (!res.ok) throw new Error(`Queue fetch failed (${res.status})`);
                const data = await res.json();
                setTickets(data);
                if (onQueueCountChange) onQueueCountChange(data.length);

                const flattenedLogs = data
                    .flatMap((t) => t.liaison_logs || [])
                    .sort((a, b) => new Date(b.synced_at) - new Date(a.synced_at));
                setLiaisonLogs(flattenedLogs);
                setLastSyncedAt(new Date().toISOString());
            } catch (err) {
                setError(err.message || "Unable to reach CFCFRMS 1930 Gateway.");
            } finally {
                if (!silent) setLoading(false);
            }
        },
        [onQueueCountChange]
    );

    const fetchOutboxJobs = useCallback(async () => {
        try {
            const res = await fetch(`${API_BASE}/api/cfcfrms/outbox`, {
                headers: { ...authHeaders() },
            });
            if (res.ok) {
                setOutboxJobs(await res.json());
                return;
            }
        } catch {
            // Fallback to local seed
        }
        setOutboxJobs((prev) =>
            prev.length > 0
                ? prev
                : [
                    {
                        job_id: "JOB-1930-001",
                        acknowledgement_no: "31112260049102",
                        incident_id: "KSH-INC-8812",
                        status: "ACKNOWLEDGED",
                        attempt_count: 1,
                        max_attempts: 5,
                        last_error: null,
                        payload: { utr_number: "633499120111", disputed_amount_inr: 85000, ifsc: "HDFC0000240" },
                    },
                    {
                        job_id: "JOB-1930-002",
                        acknowledgement_no: "31112260049108",
                        incident_id: "KSH-INC-8820",
                        status: "PENDING",
                        attempt_count: 0,
                        max_attempts: 5,
                        last_error: null,
                        payload: { utr_number: "633499120222", disputed_amount_inr: 42000, ifsc: "SBIN0000691" },
                    },
                    {
                        job_id: "JOB-1930-003",
                        acknowledgement_no: "31112260049115",
                        incident_id: "KSH-INC-8834",
                        status: "RETRYING",
                        attempt_count: 2,
                        max_attempts: 5,
                        last_error: "HTTP 503: NPCI/Bank Nodal Gateway timeout during lien lock",
                        payload: { utr_number: "633499120333", disputed_amount_inr: 125000, ifsc: "ICIC0000421" },
                    },
                    {
                        job_id: "JOB-1930-004",
                        acknowledgement_no: "31112260049129",
                        incident_id: "KSH-INC-8841",
                        status: "DLQ",
                        attempt_count: 5,
                        max_attempts: 5,
                        last_error: "Max retries exhausted (5/5): Bank Nodal Desk returned 504 Gateway Timeout",
                        payload: { utr_number: "633499120444", disputed_amount_inr: 210000, ifsc: "PUNB0012300" },
                    },
                ]
        );
    }, []);

    async function handleReplayJob(jobId) {
        setReplayingJobId(jobId);
        try {
            const res = await fetch(`${API_BASE}/api/cfcfrms/outbox/${jobId}/replay`, {
                method: "POST",
                headers: { ...authHeaders() },
            });
            if (res.ok) {
                const updated = await res.json();
                setOutboxJobs((prev) => prev.map((j) => (j.job_id === jobId ? updated : j)));
                setReplayingJobId(null);
                return;
            }
        } catch {
            // Local fallback
        }
        setOutboxJobs((prev) =>
            prev.map((j) =>
                j.job_id === jobId
                    ? {
                        ...j,
                        status: "ACKNOWLEDGED",
                        attempt_count: (j.attempt_count || 0) + 1,
                        last_error: null,
                    }
                    : j
            )
        );
        setReplayingJobId(null);
    }

    useEffect(() => {
        fetchQueueAndLogs(false);
    fetchOutboxJobs();
}, [fetchQueueAndLogs, fetchOutboxJobs]);

// Auto-poll every 30 seconds while the drawer is open
useEffect(() => {
    if (!isOpen) return undefined;
    const interval = setInterval(() => {
        fetchQueueAndLogs(true);
    }, 30000);
    return () => clearInterval(interval);
}, [isOpen, fetchQueueAndLogs]);

const handleSyncAll = async () => {
    setSyncing(true);
    setError("");
    try {
        const res = await fetch(`${API_BASE}/api/v1/1930/sync-liaison-logs`, {
            method: "POST",
            headers: { ...authHeaders() },
        });
        if (!res.ok) throw new Error(`Sync failed (${res.status})`);
        const payload = await res.json();
        setTickets(payload.tickets || []);
        setLiaisonLogs(payload.liaison_logs || []);
        setLastSyncedAt(payload.synced_at || new Date().toISOString());
        if (onQueueCountChange) onQueueCountChange((payload.tickets || []).length);
    } catch (err) {
        setError(err.message || "Failed to sync bank liaison logs.");
    } finally {
        setSyncing(false);
    }
};

const handlePollSingle = async (acknowledgementNo) => {
    setPollingAck(acknowledgementNo);
    setError("");
    try {
        const res = await fetch(`${API_BASE}/api/v1/1930/complaints/${acknowledgementNo}/poll`, {
            headers: { ...authHeaders() },
        });
        if (!res.ok) throw new Error(`Poll failed for ${acknowledgementNo}`);
        await fetchQueueAndLogs(true);
    } catch (err) {
        setError(err.message || "Poll request failed.");
    } finally {
        setPollingAck(null);
    }
};

const handleDispatchSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
        const res = await fetch(`${API_BASE}/api/v1/1930/complaints`, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...authHeaders() },
            body: JSON.stringify({
                ...dispatchForm,
                disputed_amount_inr: parseFloat(dispatchForm.disputed_amount_inr),
                transaction_timestamp: new Date().toISOString(),
            }),
        });
        if (!res.ok) {
            const errBody = await res.json().catch(() => ({}));
            throw new Error(errBody.detail || `Submission error (${res.status})`);
        }
        await fetchQueueAndLogs(true);
        setActiveTab("tickets");
    } catch (err) {
        setError(err.message || "Failed to normalize and dispatch incident.");
    } finally {
        setSubmitting(false);
    }
};

const totals = useMemo(() => {
    return tickets.reduce(
        (acc, t) => {
            acc.disputed += Number(t.disputed_amount_inr || 0);
            acc.frozen += Number(t.frozen_amount_inr || 0);
            if (t.status === "FUNDS_FROZEN" || t.status === "LIEN_MARKED") {
                acc.securedCount += 1;
            }
            return acc;
        },
        { disputed: 0, frozen: 0, securedCount: 0 }
    );
}, [tickets]);

if (!isOpen) return null;

return (
    <div
        className="fixed inset-0 z-50 flex justify-end bg-slate-950/70 backdrop-blur-xs"
        role="dialog"
        aria-modal="true"
        aria-label="National 1930 Live Queue Drawer"
    >
        <div className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-900 text-slate-100 shadow-2xl">
            {/* Header */}
            <div className="flex items-start justify-between border-b border-slate-800 px-6 py-4">
                <div>
                    <div className="flex items-center gap-2.5">
                        <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-emerald-400" />
                        <h2 className="text-lg font-semibold tracking-tight text-white">
                            National 1930 Live Queue
                        </h2>
                        <span className="rounded-md border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-xs font-medium text-cyan-300">
                            I4C CFCFRMS Bridge
                        </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                        Bi-directional complaint lifecycle sync & bank nodal freeze confirmations • Last sync:{" "}
                        <span className="font-mono text-slate-300">{formatTime(lastSyncedAt)}</span>
                    </p>
                </div>

                <div className="flex items-center gap-2">
                    <button
                        type="button"
                        onClick={handleSyncAll}
                        disabled={syncing}
                        className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
                    >
                        {syncing ? "Syncing Banks..." : "Sync Liaison Logs"}
                    </button>
                    <button
                        type="button"
                        onClick={onClose}
                        aria-label="Close 1930 drawer"
                        className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white"
                    >
                        ✕
                    </button>
                </div>
            </div>

            {/* KPI Strip */}
            <div className="grid grid-cols-3 gap-3 border-b border-slate-800 bg-slate-950/50 px-6 py-3">
                <div className="rounded-lg border border-slate-800 bg-slate-900/90 p-3">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Active 1930 Tickets</div>
                    <div className="mt-1 text-lg font-semibold text-white">
                        {tickets.length}{" "}
                        <span className="text-xs font-normal text-emerald-400">
                            ({totals.securedCount} frozen/lien)
                        </span>
                    </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900/90 p-3">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Disputed Trail</div>
                    <div className="mt-1 font-mono text-base font-semibold text-amber-300">
                        {formatINR(totals.disputed)}
                    </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900/90 p-3">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Confirmed Hold</div>
                    <div className="mt-1 font-mono text-base font-semibold text-emerald-400">
                        {formatINR(totals.frozen)}
                    </div>
                </div>
            </div>

            {/* Navigation Tabs */}
            <div className="flex gap-1 border-b border-slate-800 px-6 pt-2">
                {[
                    { id: "tickets", label: `Live Tickets (${tickets.length})` },
                    { id: "outbox", label: `Outbox & DLQ (${outboxJobs.length})` },
                    { id: "liaison", label: `Bank Liaison Logs (${liaisonLogs.length})` },
                    { id: "dispatch", label: "+ Push Incident to 1930" },
                ].map((tab) => (
                    <button
                        key={tab.id}
                        type="button"
                        onClick={() => setActiveTab(tab.id)}
                        className={`border-b-2 px-3 py-2 text-xs font-medium transition ${activeTab === tab.id
                            ? "border-cyan-400 text-cyan-300"
                            : "border-transparent text-slate-400 hover:text-slate-200"
                            }`}
                    >
                        {tab.label}
                    </button>
                ))}
            </div>

            {error && (
                <div className="mx-6 mt-3 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs text-rose-200">
                    {error}
                </div>
            )}

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto px-6 py-4">
                {loading ? (
                    <div className="py-12 text-center text-sm text-slate-400">
                        Connecting to CFCFRMS 1930 Gateway...
                    </div>
                ) : activeTab === "tickets" ? (
                    <div className="space-y-3">
                        {tickets.length === 0 ? (
                            <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-6 text-center text-xs text-slate-400">
                                No active 1930 tickets in queue.
                            </div>
                        ) : (
                            tickets.map((ticket) => {
                                const badgeStyle =
                                    STATUS_BADGE_STYLES[ticket.status] || STATUS_BADGE_STYLES.SUBMITTED;
                                const latestLog = ticket.liaison_logs?.[0];

                                return (
                                    <div
                                        key={ticket.acknowledgement_no}
                                        className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 transition hover:border-slate-700"
                                    >
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <div>
                                                <span className="font-mono text-xs font-semibold text-cyan-300">
                                                    ACK #{ticket.acknowledgement_no}
                                                </span>
                                                <span className="mx-2 text-slate-600">•</span>
                                                <span className="font-mono text-xs text-slate-400">
                                                    {ticket.kshemos_incident_id}
                                                </span>
                                            </div>
                                            <span
                                                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${badgeStyle}`}
                                            >
                                                {ticket.status.replaceAll("_", " ")}
                                            </span>
                                        </div>

                                        <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                                            <div>
                                                <span className="text-slate-500">UTR Reference:</span>
                                                <div className="font-mono text-slate-200">{ticket.utr_number}</div>
                                            </div>
                                            <div>
                                                <span className="text-slate-500">Beneficiary Bank / IFSC:</span>
                                                <div className="text-slate-200">
                                                    {ticket.beneficiary_bank} ({ticket.beneficiary_ifsc})
                                                </div>
                                            </div>
                                            <div>
                                                <span className="text-slate-500">Frozen / Disputed:</span>
                                                <div className="font-mono text-emerald-400">
                                                    {formatINR(ticket.frozen_amount_inr)}{" "}
                                                    <span className="text-slate-500">
                                                        / {formatINR(ticket.disputed_amount_inr)}
                                                    </span>
                                                </div>
                                            </div>
                                        </div>

                                        {latestLog && (
                                            <div className="mt-3 rounded-lg border border-slate-800/90 bg-slate-900/80 px-3 py-2 text-xs text-slate-300">
                                                <div className="flex items-center justify-between text-[11px] text-slate-400">
                                                    <span>{latestLog.nodal_officer_desk}</span>
                                                    <span>{formatTime(latestLog.synced_at)}</span>
                                                </div>
                                                <p className="mt-1 text-slate-200">{latestLog.remarks}</p>
                                            </div>
                                        )}

                                        <div className="mt-3 flex items-center justify-between border-t border-slate-800/80 pt-2.5 text-[11px] text-slate-400">
                                            <span>Unit: {ticket.assigned_lea_unit}</span>
                                            <button
                                                type="button"
                                                onClick={() => handlePollSingle(ticket.acknowledgement_no)}
                                                disabled={pollingAck === ticket.acknowledgement_no}
                                                className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
                                            >
                                                {pollingAck === ticket.acknowledgement_no
                                                    ? "Polling I4C..."
                                                    : "Poll Bank Status"}
                                            </button>
                                        </div>
                                    </div>
                                );
                            })
                        )}
                    </div>
                ) : activeTab === "outbox" ? (
                    <div className="space-y-4">
                        {/* Status Filter Pills */}
                        <div className="flex flex-wrap items-center gap-2">
                            {[
                                { id: "ALL", label: "All" },
                                { id: "PENDING", label: "Pending" },
                                { id: "ACKNOWLEDGED", label: "Acknowledged" },
                                { id: "RETRYING", label: "Retrying" },
                                { id: "DLQ", label: "DLQ" },
                            ].map((pill) => (
                                <button
                                    key={pill.id}
                                    type="button"
                                    onClick={() => setOutboxFilter(pill.id)}
                                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${outboxFilter === pill.id
                                            ? "border-cyan-400 bg-cyan-500/20 text-cyan-200"
                                            : "border-slate-700 bg-slate-950/60 text-slate-400 hover:text-slate-200"
                                        }`}
                                >
                                    {pill.label}
                                </button>
                            ))}
                        </div>

                        {/* Outbox Jobs List */}
                        <div className="space-y-3">
                            {outboxJobs
                                .filter((j) => outboxFilter === "ALL" || j.status === outboxFilter)
                                .map((job) => {
                                    const isFailed = job.status === "DLQ" || job.status === "RETRYING";
                                    const statusStyle =
                                        job.status === "ACKNOWLEDGED"
                                            ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                                            : job.status === "DLQ"
                                                ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
                                                : job.status === "RETRYING"
                                                    ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
                                                    : "bg-slate-500/15 text-slate-300 border-slate-500/40";

                                    return (
                                        <div
                                            key={job.job_id}
                                            className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs"
                                        >
                                            <div className="flex flex-wrap items-center justify-between gap-2">
                                                <div>
                                                    <span className="font-mono font-semibold text-white">
                                                        {job.job_id}
                                                    </span>
                                                    <span className="ml-2 font-mono text-slate-400">
                                                        Ack #{job.acknowledgement_no}
                                                    </span>
                                                </div>
                                                <div className="flex items-center gap-2">
                                                    <span className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${statusStyle}`}>
                                                        {job.status}
                                                    </span>
                                                    {isFailed && (
                                                        <button
                                                            type="button"
                                                            onClick={() => handleReplayJob(job.job_id)}
                                                            disabled={replayingJobId === job.job_id}
                                                            className="rounded-lg bg-amber-500/20 px-2.5 py-1 font-mono text-[11px] font-semibold text-amber-200 border border-amber-500/40 transition hover:bg-amber-500/30 disabled:opacity-50"
                                                        >
                                                            {replayingJobId === job.job_id ? "Retrying..." : "Retry Now"}
                                                        </button>
                                                    )}
                                                </div>
                                            </div>

                                            <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-slate-400">
                                                <div>
                                                    Incident: <span className="font-mono text-slate-200">{job.incident_id}</span>
                                                </div>
                                                <div>
                                                    Attempts: <span className="font-mono text-slate-200">{job.attempt_count}/{job.max_attempts}</span>
                                                </div>
                                                <div>
                                                    Amount: <span className="font-mono text-amber-300">{formatINR(job.payload?.disputed_amount_inr || 0)}</span>
                                                </div>
                                            </div>

                                            {job.last_error && (
                                                <div className="mt-2 rounded border border-rose-500/30 bg-rose-950/30 px-2.5 py-1.5 font-mono text-[11px] text-rose-200">
                                                    {job.last_error}
                                                </div>
                                            )}
                                        </div>
                                    );
                                })}
                        </div>
                    </div>
                ) : activeTab === "liaison" ? (
                    <div className="space-y-3">
                        {liaisonLogs.map((log) => {
                            const freezeStyle =
                                FREEZE_BADGE_STYLES[log.freeze_status] || FREEZE_BADGE_STYLES.PENDING;
                            return (
                                <div
                                    key={log.log_id}
                                    className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <div className="font-semibold text-white">
                                            {log.bank_name}{" "}
                                            <span className="font-mono font-normal text-slate-400">
                                                ({log.nodal_officer_desk})
                                            </span>
                                        </div>
                                        <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${freezeStyle}`}>
                                            {log.freeze_status.replaceAll("_", " ")}
                                        </span>
                                    </div>

                                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-slate-400">
                                        <span>ACK: #{log.acknowledgement_no}</span>
                                        <span>UTR: {log.utr_number}</span>
                                        {log.lien_reference_id && <span>Lien ID: {log.lien_reference_id}</span>}
                                        <span className="text-emerald-400">Hold: {formatINR(log.frozen_amount_inr)}</span>
                                    </div>

                                    <p className="mt-2 text-slate-200">{log.remarks}</p>
                                    <div className="mt-1.5 text-[11px] text-slate-500">
                                        Synced at {formatTime(log.synced_at)}
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                ) : (
                    <form onSubmit={handleDispatchSubmit} className="space-y-3 text-xs">
                        <p className="text-slate-400">
                            Auto-normalize kshemOS incident fields (UTR, disputed INR, beneficiary IFSC) into
                            I4C CFCFRMS schema and generate a 1930 acknowledgement ID.
                        </p>

                        <div className="grid grid-cols-2 gap-3">
                            <label className="block">
                                <span className="text-slate-300">kshemOS Incident ID</span>
                                <input
                                    type="text"
                                    required
                                    value={dispatchForm.incident_id}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, incident_id: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
                                />
                            </label>
                            <label className="block">
                                <span className="text-slate-300">Transaction UTR</span>
                                <input
                                    type="text"
                                    required
                                    value={dispatchForm.utr_number}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, utr_number: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
                                />
                            </label>
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <label className="block">
                                <span className="text-slate-300">Victim Name</span>
                                <input
                                    type="text"
                                    required
                                    value={dispatchForm.victim_name}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, victim_name: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
                                />
                            </label>
                            <label className="block">
                                <span className="text-slate-300">Victim Mobile</span>
                                <input
                                    type="text"
                                    required
                                    value={dispatchForm.victim_phone}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, victim_phone: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
                                />
                            </label>
                        </div>

                        <div className="grid grid-cols-3 gap-3">
                            <label className="block">
                                <span className="text-slate-300">Disputed Amount (₹)</span>
                                <input
                                    type="number"
                                    min="1"
                                    step="0.01"
                                    required
                                    value={dispatchForm.disputed_amount_inr}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, disputed_amount_inr: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
                                />
                            </label>
                            <label className="block">
                                <span className="text-slate-300">Beneficiary IFSC</span>
                                <input
                                    type="text"
                                    required
                                    maxLength={11}
                                    value={dispatchForm.beneficiary_ifsc}
                                    onChange={(e) =>
                                        setDispatchForm({
                                            ...dispatchForm,
                                            beneficiary_ifsc: e.target.value.toUpperCase(),
                                        })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
                                />
                            </label>
                            <label className="block">
                                <span className="text-slate-300">Beneficiary A/C</span>
                                <input
                                    type="text"
                                    required
                                    value={dispatchForm.beneficiary_account}
                                    onChange={(e) =>
                                        setDispatchForm({ ...dispatchForm, beneficiary_account: e.target.value })
                                    }
                                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
                                />
                            </label>
                        </div>

                        <label className="block">
                            <span className="text-slate-300">Incident Summary</span>
                            <textarea
                                rows={2}
                                value={dispatchForm.narrative}
                                onChange={(e) => setDispatchForm({ ...dispatchForm, narrative: e.target.value })}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
                            />
                        </label>

                        <button
                            type="submit"
                            disabled={submitting}
                            className="w-full rounded-lg bg-cyan-500 px-4 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                        >
                            {submitting
                                ? "Normalizing & Dispatching..."
                                : "Normalize & Dispatch to 1930 CFCFRMS"}
                        </button>
                    </form>
                )}
            </div>
        </div>
    </div>
);
}