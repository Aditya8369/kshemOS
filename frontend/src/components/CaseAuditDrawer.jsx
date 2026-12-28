import { useEffect, useState } from "react";
import {
    appendLocalAuditEvent,
    buildLocalDossierExport,
    getLocalAuditBundle,
    verifyAuditChainLocally,
} from "../auditVerifier";
import { recordAuditEvent } from "../recordAuditEvent";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function triggerDownload(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
}

export default function CaseAuditDrawer({
    isOpen = true,
    onClose,
    initialIncidentId = "INC-4082",
}) {
    const [incidentId, setIncidentId] = useState(initialIncidentId);
    const [bundle, setBundle] = useState({
        incident_id: initialIncidentId,
        verification: {
            is_valid: true,
            entry_count: 0,
            head_hash: "",
            broken_at_sequence: null,
            reason: "",
        },
        entries: [],
    });
    const [engineMode, setEngineMode] = useState("local");

    const [actor, setActor] = useState("PI S. Deshmukh");
    const [action, setAction] = useState("interagency_handoff_staged");
    const [toState, setToState] = useState("ready_for_i4c_transfer");
    const [targetAgency, setTargetAgency] = useState(
        "I4C / State Cyber Crime Nodal Cell"
    );
    const [caseNotes, setCaseNotes] = useState(
        "Verified mule chain ACC-1002 -> ACC-1004; bank lien notice dispatched."
    );
    const [busy, setBusy] = useState(false);
    const [actorFilter, setActorFilter] = useState("");
    const [actionFilter, setActionFilter] = useState("");
    const [resourceFilter, setResourceFilter] = useState("");
    const [startDate, setStartDate] = useState("");
    const [endDate, setEndDate] = useState("");
    const [sortOrder, setSortOrder] = useState("newest");

    const [saveError, setSaveError] = useState("");
    const [auditSearch, setAuditSearch] = useState("");
    const [roleFilter, setRoleFilter] = useState("all");
    const [dateFrom, setDateFrom] = useState("");
    const [dateTo, setDateTo] = useState("");
    const [auditPage, setAuditPage] = useState(1);
    const AUDIT_PAGE_SIZE = 10;


    useEffect(() => {
        let active = true;
        async function loadChain() {
            const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
            if (API_BASE) {
                try {
                    const res = await fetch(
                        `${API_BASE}/api/audit/${encodeURIComponent(cleanId)}`
                    );
                    if (res.ok) {
                        const data = await res.json();
                        if (!active) return;
                        setBundle(data);
                        setEngineMode("backend");
                        return;
                    }
                } catch {
                    // Fall back to browser chain
                }
            }
            const localBundle = await getLocalAuditBundle(cleanId);
            if (!active) return;
            setBundle(localBundle);
            setEngineMode("local");
        }
        loadChain();
        return () => {
            active = false;
        };
    }, [incidentId]);

    if (!isOpen) return null;

    async function handleRecordTransition(e) {
        e.preventDefault();
        if (busy) return;
        setBusy(true);

        const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
        const lastState =
            bundle.entries[bundle.entries.length - 1]?.to_state || "open";

        setSaveError("");
        const result = await recordAuditEvent({
            apiBase: API_BASE,
            incidentId: cleanId,
            event: {
                actor,
                actor_role: "officer",
                action,
                from_state: lastState,
                to_state: toState,
                metadata: { target_agency: targetAgency },
            },
            appendLocal: appendLocalAuditEvent,
        });
        if (result.error) {
            setSaveError(result.error);
        } else {
            setBundle(result.bundle);
            setEngineMode(result.engineMode);
        }
        setBusy(false);
    }

    async function handleSimulateTamperCheck() {
        if (bundle.entries.length === 0) return;
        const tampered = bundle.entries.map((entry, idx) =>
            idx === 0
                ? {
                    ...entry,
                    metadata: { ...entry.metadata, disputed_inr: 1 },
                }
                : entry
        );
        const verification = await verifyAuditChainLocally(tampered);
        setBundle((prev) => ({
            ...prev,
            entries: tampered,
            verification,
        }));
    }

    async function handleReloadVerified() {
        const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
        const fresh = await getLocalAuditBundle(cleanId);
        setBundle(fresh);
    }

    async function handleExport(format) {
        const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
        if (API_BASE) {
            try {
                const res = await fetch(
                    `${API_BASE}/api/audit/${encodeURIComponent(cleanId)}/export`,
                    {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            target_agency: targetAgency,
                            exported_by: actor,
                            case_notes: caseNotes,
                        }),
                    }
                );
                if (res.ok) {
                    const payload = await res.json();
                    if (format === "json") {
                        triggerDownload(
                            JSON.stringify(payload.dossier, null, 2),
                            `${cleanId}-audit-dossier.json`,
                            "application/json"
                        );
                    } else {
                        triggerDownload(
                            payload.html,
                            `${cleanId}-audit-dossier.html`,
                            "text/html"
                        );
                    }
                    return;
                }
            } catch {
                // Fall back to local dossier build
            }
        }

        const localExport = await buildLocalDossierExport({
            incidentId: cleanId,
            entries: bundle.entries,
            targetAgency,
            exportedBy: actor,
            caseNotes,
        });

        if (format === "json") {
            triggerDownload(
                JSON.stringify(localExport.dossier, null, 2),
                `${cleanId}-audit-dossier.json`,
                "application/json"
            );
        } else {
            triggerDownload(
                localExport.html,
                `${cleanId}-audit-dossier.html`,
                "text/html"
            );
        }
    }


    function handleExportCSV() {
        const columns = [
            "sequence", "incident_id", "timestamp", "actor",
            "actor_id", "actor_role", "action", "resource_type",
            "from_state", "to_state", "metadata",
            "previous_hash", "entry_hash",
        ];

        const escapeCSV = (value) => {
            const text = typeof value === "object" && value !== null
                ? JSON.stringify(value)
                : String(value ?? "");
            return `"${text.replace(/"/g, '""')}"`;
        };

        const rows = [
            columns.join(","),
            ...filteredEntries.map((entry) =>
                columns.map((column) => {
                    if (column === "resource_type") {
                        return escapeCSV(
                            entry.resource_type ??
                            entry.resourceType ??
                            entry.metadata?.resource_type ??
                            entry.metadata?.resourceType ??
                            entry.metadata?.resource ??
                            entry.metadata?.entity_type ??
                            ""
                        );
                    }
                    return escapeCSV(entry[column]);
                }).join(",")
            ),
        ];

        const cleanId = String(incidentId || "INC-4082")
            .trim().toUpperCase();

        triggerDownload(
            "\uFEFF" + rows.join("\r\n"),
            `${cleanId}-filtered-audit-logs.csv`,
            "text/csv;charset=utf-8;"
        );
    }

    const filteredEntries = [...bundle.entries]
        .filter((entry) => {
            const actorId = String(
                entry.actor_id ?? entry.actorId ?? entry.actor ?? ""
            ).toLowerCase();

            const actionType = String(entry.action || "").toLowerCase();
            const metadata = entry.metadata || {};

            const resourceType = String(
                entry.resource_type ??
                entry.resourceType ??
                metadata.resource_type ??
                metadata.resourceType ??
                metadata.resource ??
                metadata.entity_type ??
                ""
            ).toLowerCase();

            const timestamp = new Date(entry.timestamp);
            const start = startDate ? new Date(`${startDate}T00:00:00`) : null;
            const end = endDate ? new Date(`${endDate}T23:59:59.999`) : null;

            return (
                actorId.includes(actorFilter.trim().toLowerCase()) &&
                actionType.includes(actionFilter.trim().toLowerCase()) &&
                resourceType.includes(resourceFilter.trim().toLowerCase()) &&
                (!start || timestamp >= start) &&
                (!end || timestamp <= end)
            );
        })
        .sort((a, b) => {
            const difference =
                new Date(a.timestamp).getTime() -
                new Date(b.timestamp).getTime();
            return sortOrder === "newest" ? -difference : difference;
        });

    const isValid = bundle.verification?.is_valid;

    const actionTypes = [...new Set(bundle.entries.map((entry) => entry.action).filter(Boolean))];
    const roles = [...new Set(bundle.entries.map((entry) => entry.actor_role).filter(Boolean))];

    const filteredEntries = bundle.entries
        .filter((entry) => {
            const query = auditSearch.trim().toLowerCase();
            const searchable = [
                entry.actor,
                entry.action,
                entry.actor_role,
                entry.from_state,
                entry.to_state,
                JSON.stringify(entry.metadata || {}),
                incidentId,
            ].join(" ").toLowerCase();

            const timestamp = new Date(entry.timestamp);
            const from = dateFrom ? new Date(`${dateFrom}T00:00:00`) : null;
            const to = dateTo ? new Date(`${dateTo}T23:59:59.999`) : null;

            return (
                (!query || searchable.includes(query)) &&
                (actionFilter === "all" || entry.action === actionFilter) &&
                (roleFilter === "all" || entry.actor_role === roleFilter) &&
                (!from || (!Number.isNaN(timestamp.getTime()) && timestamp >= from)) &&
                (!to || (!Number.isNaN(timestamp.getTime()) && timestamp <= to))
            );
        })
        .sort((a, b) => {
            const difference = new Date(a.timestamp) - new Date(b.timestamp);
            return sortOrder === "newest" ? -difference : difference;
        });

    const totalAuditPages = Math.max(1, Math.ceil(filteredEntries.length / AUDIT_PAGE_SIZE));
    const paginatedEntries = filteredEntries.slice(
        (auditPage - 1) * AUDIT_PAGE_SIZE,
        auditPage * AUDIT_PAGE_SIZE
    );

    return (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-sm">
            <aside className="flex h-full w-full max-w-2xl flex-col overflow-y-auto border-l border-slate-800 bg-slate-900 p-6 text-slate-100 shadow-2xl">
                <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
                    <div>
                        <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 font-mono text-[11px] font-bold uppercase text-cyan-300">
                            Tamper-Evident SHA-256 Chain
                        </span>
                        <h2 className="mt-1 text-xl font-bold text-white">
                            Inter-Agency Audit Trail & Case Dossier
                        </h2>
                    </div>
                    <div className="flex items-center gap-2">
                        <span className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300">
                            {engineMode === "backend" ? "FastAPI Ledger" : "WebCrypto Chain"}
                        </span>
                        {onClose && (
                            <button
                                type="button"
                                onClick={onClose}
                                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:bg-slate-800"
                            >
                                Close
                            </button>
                        )}
                    </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold uppercase text-slate-400">
                            Incident ID:
                        </label>
                        <input
                            type="text"
                            value={incidentId}
                            onChange={(e) => {
                                setIncidentId(e.target.value);
                                setSaveError("");
                            }}
                            className="w-32 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-xs text-white"
                        />
                    </div>

                    <div className="flex items-center gap-2">
                        <span
                            className={`rounded-full border px-3 py-0.5 text-xs font-bold ${isValid
                                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                                    : "border-red-500/40 bg-red-500/15 text-red-300"
                                }`}
                        >
                            {isValid
                                ? `CHAIN INTACT (${bundle.verification.entry_count} blocks)`
                                : `TAMPER ALERT AT #${bundle.verification.broken_at_sequence}`}
                        </span>
                    </div>
                </div>

                {!isValid && (
                    <div className="mt-3 flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/30 p-3 text-xs text-red-200">
                        <span>{bundle.verification.reason}</span>
                        <button
                            type="button"
                            onClick={handleReloadVerified}
                            className="rounded bg-red-500/30 px-2.5 py-1 font-semibold text-white hover:bg-red-500/50"
                        >
                            Restore Canonical Chain
                        </button>
                    </div>
                )}

                <div className="mt-5 space-y-3">
                    <div className="flex items-center justify-between">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                            Cryptographic State Transitions ({bundle.entries.length})
                        </h3>
                        {bundle.entries.length > 0 && isValid && (
                            <button
                                type="button"
                                onClick={handleSimulateTamperCheck}
                                className="text-[11px] text-amber-300 underline hover:text-amber-200"
                            >
                                Test Tamper Detection
                            </button>
                        )}
                    </div>

                                        <div className="grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3 sm:grid-cols-2">
                        <input
                            type="text"
                            value={actorFilter}
                            onChange={(e) => setActorFilter(e.target.value)}
                            placeholder="Filter by actor ID"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        />

                        <select
                            value={actionFilter}
                            onChange={(e) => setActionFilter(e.target.value)}
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        >
                            <option value="">All action types</option>
                            {[...new Set(bundle.entries.map((entry) => entry.action).filter(Boolean))]
                                .sort()
                                .map((value) => (
                                    <option key={value} value={value}>{value}</option>
                                ))}
                        </select>

                        <input
                            type="text"
                            value={resourceFilter}
                            onChange={(e) => setResourceFilter(e.target.value)}
                            placeholder="Filter by resource type"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        />

                        <select
                            value={sortOrder}
                            onChange={(e) => setSortOrder(e.target.value)}
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        >
                            <option value="newest">Newest first</option>
                            <option value="oldest">Oldest first</option>
                        </select>

                        <label className="text-[11px] text-slate-400">
                            Start date
                            <input type="date" value={startDate}
                                onChange={(e) => setStartDate(e.target.value)}
                                className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white" />
                        </label>

                        <label className="text-[11px] text-slate-400">
                            End date
                            <input type="date" value={endDate}
                                onChange={(e) => setEndDate(e.target.value)}
                                className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white" />
                        </label>

                        <div className="flex flex-wrap items-center justify-between gap-2 sm:col-span-2">
                            <span className="text-xs text-slate-400">
                                Showing {filteredEntries.length} of {bundle.entries.length} entries
                            </span>
                            <div className="flex gap-2">
                                <button type="button"
                                    onClick={() => {
                                        setActorFilter("");
                                        setActionFilter("");
                                        setResourceFilter("");
                                        setStartDate("");
                                        setEndDate("");
                                        setSortOrder("newest");
                                    }}
                                    className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800">
                                    Clear filters
                                </button>
                                <button type="button"
                                    onClick={handleExportCSV}
                                    disabled={filteredEntries.length === 0}
                                    className="rounded-lg bg-emerald-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40">
                                    Export filtered CSV
                                </button>
                            </div>
                        </div>
                    </div>
<div className="mb-3 space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                        <input
                            type="search"
                            value={auditSearch}
                            onChange={(e) => {
                                setAuditSearch(e.target.value);
                                setAuditPage(1);
                            }}
                            placeholder="Search actor, action, metadata or resource..."
                            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        />
                        <div className="grid grid-cols-2 gap-2">
                            <select
                                value={actionFilter}
                                onChange={(e) => {
                                    setActionFilter(e.target.value);
                                    setAuditPage(1);
                                }}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs text-white"
                            >
                                <option value="all">All actions</option>
                                {actionTypes.map((type) => (
                                    <option key={type} value={type}>{type}</option>
                                ))}
                            </select>
                            <select
                                value={roleFilter}
                                onChange={(e) => {
                                    setRoleFilter(e.target.value);
                                    setAuditPage(1);
                                }}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs text-white"
                            >
                                <option value="all">All roles</option>
                                {roles.map((role) => (
                                    <option key={role} value={role}>{role}</option>
                                ))}
                            </select>
                            <input
                                type="date"
                                value={dateFrom}
                                onChange={(e) => {
                                    setDateFrom(e.target.value);
                                    setAuditPage(1);
                                }}
                                aria-label="Start date"
                                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs text-white"
                            />
                            <input
                                type="date"
                                value={dateTo}
                                onChange={(e) => {
                                    setDateTo(e.target.value);
                                    setAuditPage(1);
                                }}
                                aria-label="End date"
                                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs text-white"
                            />
                        </div>
                        <div className="flex items-center justify-between gap-2">
                            <span className="text-[11px] text-slate-400">
                                {filteredEntries.length} matching records
                            </span>
                            <select
                                value={sortOrder}
                                onChange={(e) => {
                                    setSortOrder(e.target.value);
                                    setAuditPage(1);
                                }}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
                            >
                                <option value="newest">Newest first</option>
                                <option value="oldest">Oldest first</option>
                            </select>
                        </div>
                        <button
                            type="button"
                            onClick={() => {
                                setAuditSearch("");
                                setActionFilter("all");
                                setRoleFilter("all");
                                setDateFrom("");
                                setDateTo("");
                                setSortOrder("newest");
                                setAuditPage(1);
                            }}
                            className="text-[11px] text-cyan-300 underline"
                        >
                            Clear filters
                        </button>
                    </div>

                    <ol className="space-y-2.5">
                        {paginatedEntries.map((entry) => (

                            <li
                                key={entry.sequence}
                                className="rounded-xl border border-slate-800 bg-slate-950/90 p-3.5 text-xs"
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono font-bold text-cyan-300">
                                        #{entry.sequence} â€¢ {entry.action}
                                    </span>
                                    <span className="font-mono text-[11px] text-slate-400">
                                        {entry.timestamp}
                                    </span>
                                </div>
                                <div className="mt-1 text-slate-200">
                                    <strong>{entry.actor}</strong> ({entry.actor_role}) â€¢{" "}
                                    <span className="font-mono text-slate-300">
                                        {entry.from_state} â†’ {entry.to_state}
                                    </span>
                                </div>
                                {entry.metadata?.target_agency && (
                                    <div className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] text-cyan-200">
                                        <span className="font-semibold">Receiving Agency:</span>
                                        <span>{entry.metadata.target_agency}</span>
                                    </div>
                                )}                                {entry.metadata && Object.keys(entry.metadata).length > 0 && (
                                    <div className="mt-1.5 rounded bg-slate-900 px-2.5 py-1 font-mono text-[11px] text-slate-300">
                                        {JSON.stringify(entry.metadata)}
                                    </div>
                                )}
                                <div className="mt-2 space-y-0.5 border-t border-slate-800/80 pt-1.5 font-mono text-[10px] text-slate-500">
                                    <div>PREV: {entry.previous_hash}</div>
                                    <div className="text-emerald-400/90">
                                        HASH: {entry.entry_hash}
                                    </div>
                                </div>
                            </li>
                        ))}
                    </ol>
                    {filteredEntries.length === 0 && (
                        <p className="rounded-lg border border-slate-800 bg-slate-950 p-4 text-center text-xs text-slate-400">
                            No audit entries match the selected filters.
                        </p>
                    )}


                    {filteredEntries.length === 0 && (
                        <p className="rounded-lg border border-slate-800 p-4 text-center text-xs text-slate-400">
                            No audit records match these filters.
                        </p>
                    )}

                    <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
                        <button
                            type="button"
                            disabled={auditPage <= 1}
                            onClick={() => setAuditPage((page) => Math.max(1, page - 1))}
                            className="rounded border border-slate-700 px-3 py-1.5 disabled:opacity-40"
                        >
                            Previous
                        </button>
                        <span>Page {Math.min(auditPage, totalAuditPages)} of {totalAuditPages}</span>
                        <button
                            type="button"
                            disabled={auditPage >= totalAuditPages}
                            onClick={() => setAuditPage((page) => Math.min(totalAuditPages, page + 1))}
                            className="rounded border border-slate-700 px-3 py-1.5 disabled:opacity-40"
                        >
                            Next
                        </button>
                    </div>

                </div>

                <form
                    onSubmit={handleRecordTransition}
                    className="mt-5 space-y-3 rounded-2xl border border-slate-800 bg-slate-950/70 p-4"
                >
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                        Append Signed State Transition
                    </div>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                        <input
                            type="text"
                            value={actor}
                            onChange={(e) => setActor(e.target.value)}
                            placeholder="Officer Name"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
                        />
                        <input
                            type="text"
                            value={action}
                            onChange={(e) => setAction(e.target.value)}
                            placeholder="Action Key"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-white"
                        />
                        <input
                            type="text"
                            value={toState}
                            onChange={(e) => setToState(e.target.value)}
                            placeholder="Target State"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-400">
                            Receiving Agency
                        </label>
                        <input
                            type="text"
                            value={targetAgency}
                            onChange={(e) => setTargetAgency(e.target.value)}
                            placeholder="Receiving Agency / Nodal Unit"
                            required
                            aria-label="Receiving agency"
                            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
                        />
                    </div>

                    {saveError && (
                        <p role="alert" className="text-xs text-red-300">
                            {saveError}
                        </p>
                    )}

                    <div className="flex justify-end">
                        <button
                            type="submit"
                            disabled={busy}
                            className="rounded-lg bg-cyan-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                        >
                            {busy ? "Hashing..." : "+ Append Block to Chain"}
                        </button>
                    </div>
                </form>

                <div className="mt-5 space-y-3 rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                        Export Verifiable Inter-Agency Dossier
                    </div>
                    
                    <textarea
                        rows={2}
                        value={caseNotes}
                        onChange={(e) => setCaseNotes(e.target.value)}
                        placeholder="Handoff remarks for receiving cyber cell or bank nodal team..."
                        className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-xs text-white"
                    />
                    <div className="flex flex-wrap justify-end gap-2">
                        <button
                            type="button"
                            onClick={() => handleExport("json")}
                            className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                        >
                            Download Verifiable JSON
                        </button>
                        <button
                            type="button"
                            onClick={() => handleExport("html")}
                            className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                        >
                            Download Signed HTML Dossier
                        </button>
                    </div>
                </div>
            </aside>
        </div>
    );
}
