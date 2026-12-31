import { useState } from "react";
import {
    compileComplaintPacketLocally,
    validateIfscCode,
    validateUtrNumber,
} from "../packetValidators";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function downloadBlob(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
}

function defaultRecentIso(minutesAgo) {
    return new Date(Date.now() - minutesAgo * 60000).toISOString().slice(0, 16);
}

export default function CyberComplaintPacketView() {
    const [complainantName, setComplainantName] = useState("Siddharth Joshi");
    const [mobile, setMobile] = useState("+91-9822011445");
    const [stateName, setStateName] = useState("Maharashtra");
    const [district, setDistrict] = useState("Pune");
    const [scamCategory, setScamCategory] = useState(
        "Digital Arrest / Fake CBI Extortion"
    );
    const [suspectContact, setSuspectContact] = useState(
        "+91-9820441190 / customs.refund.desk@okicici"
    );
    const [narrative, setNarrative] = useState(
        "Caller impersonated Mumbai Cyber Crime officer claiming a seized parcel and coerced immediate UPI/IMPS transfers under threat of arrest."
    );

    const [transfers, setTransfers] = useState([
        {
            timestamp_utc: defaultRecentIso(25),
            utr: "433918274612",
            channel: "UPI",
            amount: 95000,
            remitter_bank: "State Bank of India",
            beneficiary_account: "918020045112890",
            beneficiary_ifsc: "ICIC0001024",
        },
        {
            timestamp_utc: defaultRecentIso(12),
            utr: "433918992310",
            channel: "IMPS",
            amount: 150000,
            remitter_bank: "State Bank of India",
            beneficiary_account: "50200078123411",
            beneficiary_ifsc: "HDFC0000499",
        },
    ]);

    const [compiledResult, setCompiledResult] = useState(null);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    function updateTransfer(index, field, value) {
        setTransfers((prev) =>
            prev.map((tx, idx) => (idx === index ? { ...tx, [field]: value } : tx))
        );
    }

    function addTransferRow() {
        setTransfers((prev) => [
            ...prev,
            {
                timestamp_utc: defaultRecentIso(5),
                utr: "",
                channel: "UPI",
                amount: 25000,
                remitter_bank: "State Bank of India",
                beneficiary_account: "",
                beneficiary_ifsc: "SBIN0000300",
            },
        ]);
    }

    function removeTransferRow(index) {
        if (transfers.length <= 1) return;
        setTransfers((prev) => prev.filter((_, idx) => idx !== index));
    }

    async function handleCompile(e) {
        e.preventDefault();
        setError("");

        const payload = {
            complainant_name: complainantName,
            mobile,
            state: stateName,
            district,
            scam_category: scamCategory,
            suspect_contact: suspectContact,
            narrative,
            transfers: transfers.map((tx) => ({
                ...tx,
                timestamp_utc: tx.timestamp_utc
                    ? new Date(tx.timestamp_utc).toISOString()
                    : new Date().toISOString(),
                amount: Number(tx.amount) || 0,
            })),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/packet/compile`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setCompiledResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
                const errJson = await res.json().catch(() => ({}));
                if (res.status === 400 && errJson.detail) {
                    setError(errJson.detail);
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        try {
            const localRes = compileComplaintPacketLocally(payload);
            setCompiledResult(localRes);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Could not compile 1930 complaint packet.");
        }
    }

    const packetId = compiledResult?.packet?.packet_id || "ncrp-1930-packet";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Golden-Hour Recovery Rail • Dial 1930
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        1930 / CFCFRMS Complaint Packet Builder
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate UTR and IFSC codes, calculate bank-level lien hold windows, and export a ready-to-submit cybercrime.gov.in dossier.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Compiler: {engineMode === "backend" ? "FastAPI Live" : "Client Validator"}
                </span>
            </div>

            <form onSubmit={handleCompile} className="space-y-5">
                <div className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Complainant Full Name
                        </label>
                        <input
                            type="text"
                            value={complainantName}
                            onChange={(e) => setComplainantName(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Registered Mobile
                        </label>
                        <input
                            type="text"
                            value={mobile}
                            onChange={(e) => setMobile(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            State / District
                        </label>
                        <div className="mt-1 grid grid-cols-2 gap-2">
                            <input
                                type="text"
                                value={stateName}
                                onChange={(e) => setStateName(e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
                            />
                            <input
                                type="text"
                                value={district}
                                onChange={(e) => setDistrict(e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Fraud Category
                        </label>
                        <input
                            type="text"
                            value={scamCategory}
                            onChange={(e) => setScamCategory(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Suspect Caller Numbers / UPI VPAs
                        </label>
                        <input
                            type="text"
                            value={suspectContact}
                            onChange={(e) => setSuspectContact(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                        />
                    </div>

                    <div className="sm:col-span-3">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Incident Sequence Narrative
                        </label>
                        <textarea
                            rows={2}
                            value={narrative}
                            onChange={(e) => setNarrative(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 text-sm text-white"
                        />
                    </div>
                </div>

                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Disputed Financial Transfers ({transfers.length})
                        </h3>
                        <button
                            type="button"
                            onClick={addTransferRow}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                        >
                            + Add Transfer Hop
                        </button>
                    </div>

                    {transfers.map((tx, idx) => {
                        const utrStatus = validateUtrNumber(tx.utr, tx.channel);
                        const ifscStatus = validateIfscCode(tx.beneficiary_ifsc);

                        return (
                            <div
                                key={idx}
                                className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/80 p-4"
                            >
                                <div className="flex items-center justify-between">
                                    <span className="font-mono text-xs font-bold text-cyan-300">
                                        Transfer #{idx + 1} • {ifscStatus.bank_name}
                                    </span>
                                    {transfers.length > 1 && (
                                        <button
                                            type="button"
                                            onClick={() => removeTransferRow(idx)}
                                            className="text-xs text-slate-400 hover:text-red-400"
                                        >
                                            Remove
                                        </button>
                                    )}
                                </div>

                                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-6">
                                    <input
                                        type="datetime-local"
                                        value={tx.timestamp_utc}
                                        onChange={(e) =>
                                            updateTransfer(idx, "timestamp_utc", e.target.value)
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white sm:col-span-2"
                                    />
                                    <select
                                        value={tx.channel}
                                        onChange={(e) =>
                                            updateTransfer(idx, "channel", e.target.value)
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                                    >
                                        <option value="UPI">UPI</option>
                                        <option value="IMPS">IMPS</option>
                                        <option value="NEFT">NEFT</option>
                                        <option value="RTGS">RTGS</option>
                                    </select>
                                    <input
                                        type="text"
                                        placeholder="12-digit UTR / RRN"
                                        value={tx.utr}
                                        onChange={(e) => updateTransfer(idx, "utr", e.target.value)}
                                        className={`rounded-lg border px-2.5 py-1.5 font-mono text-xs text-white sm:col-span-2 ${utrStatus.is_valid
                                                ? "border-emerald-500/50 bg-slate-900"
                                                : "border-amber-500/60 bg-slate-900"
                                            }`}
                                    />
                                    <input
                                        type="number"
                                        placeholder="Amount INR"
                                        value={tx.amount}
                                        onChange={(e) =>
                                            updateTransfer(idx, "amount", e.target.value)
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                    />
                                </div>

                                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                                    <input
                                        type="text"
                                        placeholder="Your Remitter Bank"
                                        value={tx.remitter_bank}
                                        onChange={(e) =>
                                            updateTransfer(idx, "remitter_bank", e.target.value)
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                                    />
                                    <input
                                        type="text"
                                        placeholder="Beneficiary Account / VPA"
                                        value={tx.beneficiary_account}
                                        onChange={(e) =>
                                            updateTransfer(idx, "beneficiary_account", e.target.value)
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                    />
                                    <input
                                        type="text"
                                        placeholder="Beneficiary IFSC (e.g. ICIC0001024)"
                                        value={tx.beneficiary_ifsc}
                                        onChange={(e) =>
                                            updateTransfer(
                                                idx,
                                                "beneficiary_ifsc",
                                                e.target.value.toUpperCase()
                                            )
                                        }
                                        className={`rounded-lg border px-2.5 py-1.5 font-mono text-xs text-white ${ifscStatus.is_valid
                                                ? "border-emerald-500/50 bg-slate-900"
                                                : "border-amber-500/60 bg-slate-900"
                                            }`}
                                    />
                                </div>
                            </div>
                        );
                    })}
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-6 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Compiling 1930 Dossier..." : "Compile 1930 Complaint Packet"}
                    </button>
                </div>
            </form>

            {compiledResult && (
                <div className="space-y-5 rounded-2xl border border-emerald-500/40 bg-emerald-950/15 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                                {compiledResult.packet.packet_id}
                            </span>
                            <h3 className="mt-1.5 text-lg font-bold text-white">
                                Total Disputed Loss: ₹
                                {compiledResult.packet.summary.total_disputed_inr.toLocaleString(
                                    "en-IN"
                                )}{" "}
                                • {compiledResult.packet.summary.overall_priority_tier}
                            </h3>
                        </div>

                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadBlob(
                                        JSON.stringify(compiledResult.packet, null, 2),
                                        `${packetId}.json`,
                                        "application/json"
                                    )
                                }
                                className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-100 hover:border-cyan-400"
                            >
                                Download CFCFRMS JSON
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadBlob(
                                        compiledResult.html,
                                        `${packetId}.html`,
                                        "text/html"
                                    )
                                }
                                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                Download Printable HTML Dossier
                            </button>
                        </div>
                    </div>

                    <div className="space-y-2.5">
                        {compiledResult.packet.transfers.map((tx) => (
                            <div
                                key={tx.hop_order}
                                className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono font-bold text-white">
                                        #{tx.hop_order} • UTR {tx.utr} ({tx.channel}) →{" "}
                                        {tx.beneficiary_bank}
                                    </span>
                                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 font-mono font-bold text-amber-300">
                                        {tx.lien_window.priority_tier} (SLA{" "}
                                        {tx.lien_window.target_freeze_sla_min}m)
                                    </span>
                                </div>
                                <p className="mt-1 text-slate-300">
                                    ₹{tx.amount.toLocaleString("en-IN")} •{" "}
                                    {tx.lien_window.recovery_outlook} —{" "}
                                    <span className="text-slate-400">
                                        {tx.lien_window.rail_advisory}
                                    </span>
                                </p>
                            </div>
                        ))}
                    </div>

                    {/* Completeness Checklist Bar & Download 1930 Complaint Packet */}
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-4 space-y-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                                <div className="font-mono text-[11px] font-bold uppercase text-emerald-300">
                                    I4C / NCRB 1930 Completeness Checklist
                                </div>
                                <div className="mt-1 flex flex-wrap gap-2 text-[11px] text-slate-200">
                                    <span className="rounded bg-slate-900 px-2 py-0.5 border border-slate-700">
                                        {narrative.trim() ? "✓" : "○"} Incident Narrative
                                    </span>
                                    <span className="rounded bg-slate-900 px-2 py-0.5 border border-slate-700">
                                        {transfers.some((t) => t.utr) ? "✓" : "○"} Transaction UTRs
                                    </span>
                                    <span className="rounded bg-slate-900 px-2 py-0.5 border border-slate-700">
                                        {suspectContact.trim() ? "✓" : "○"} Suspect Handle / VPA
                                    </span>
                                </div>
                            </div>

                            <button
                                type="button"
                                onClick={() =>
                                    downloadBlob(
                                        JSON.stringify(compiledResult.packet, null, 2),
                                        `I4C_1930_Complaint_Packet_${compiledResult.packet.packet_id || "DRAFT"}.json`,
                                        "application/json"
                                    )
                                }
                                className="rounded-xl bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-500 transition"
                            >
                                Download 1930 Complaint Packet
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}