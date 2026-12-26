import { useState } from "react";
import {
    buildNodalNoticeLocally,
    resolveBankNodalInfo,
} from "../nodalBankDirectory";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function downloadOutput(content, filename, mimeType) {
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

export default function FreezeNoticeComposer() {
    const [ncrpAck, setNcrpAck] = useState("3261226001945");
    const [policeStation, setPoliceStation] = useState("Cyber Crime Police Station, Shivajinagar");
    const [district, setDistrict] = useState("Pune");
    const [stateName, setStateName] = useState("Maharashtra");
    const [officerName, setOfficerName] = useState("PI S. Deshmukh");
    const [officerContact, setOfficerContact] = useState("cybercell.pune@mahapolice.gov.in");
    const [scamCategory, setScamCategory] = useState("Digital Arrest / Fake Authority Extortion");
    const [transfers, setTransfers] = useState([
        {
            utr: "433918274612",
            channel: "UPI",
            beneficiary_account: "918020045112890",
            beneficiary_ifsc: "ICIC0001024",
            amount: 95000,
        },
        {
            utr: "433918992310",
            channel: "IMPS",
            beneficiary_account: "50200078123411",
            beneficiary_ifsc: "HDFC0000499",
            amount: 150000,
        },
    ]);

    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [copied, setCopied] = useState(false);
    const [bundle, setBundle] = useState(null);

    function updateHop(index, field, value) {
        setTransfers((prev) =>
            prev.map((tx, idx) => (idx === index ? { ...tx, [field]: value } : tx))
        );
    }

    function addHop() {
        setTransfers((prev) => [
            ...prev,
            {
                utr: "",
                channel: "IMPS",
                beneficiary_account: "",
                beneficiary_ifsc: "SBIN0000300",
                amount: 25000,
            },
        ]);
    }

    function removeHop(index) {
        if (transfers.length <= 1) return;
        setTransfers((prev) => prev.filter((_, idx) => idx !== index));
    }

    async function handleGenerate(e) {
        e.preventDefault();
        setError("");
        const payload = {
            ncrp_ack_number: ncrpAck,
            police_station: policeStation,
            district,
            state: stateName,
            investigating_officer: officerName,
            officer_contact: officerContact,
            scam_category: scamCategory,
            transfers: transfers.map((t) => ({ ...t, amount: Number(t.amount) || 0 })),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/freeze-notice/generate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setBundle(await res.json());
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
            setBundle(buildNodalNoticeLocally(payload));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Could not generate nodal freeze notice.");
        }
    }

    async function handleCopyText() {
        if (!bundle?.plain_text) return;
        try {
            await navigator.clipboard.writeText(bundle.plain_text);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        } catch {
            setError("Clipboard copy failed; download plain-text notice instead.");
        }
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        BNSS Sec 106 / 94 • Golden-Hour Lien
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Bank Nodal Officer Freeze-Notice Composer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Resolve beneficiary IFSC prefixes to standardized nodal escalation desks, populate statutory citations, and export plain-text or printable HTML freeze notices.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Composer: {engineMode === "backend" ? "FastAPI Live" : "Local Directory"}
                </span>
            </div>

            <form onSubmit={handleGenerate} className="space-y-5">
                <div className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            NCRP / 1930 Ack Number
                        </label>
                        <input
                            type="text"
                            value={ncrpAck}
                            onChange={(e) => setNcrpAck(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Police Station / Unit
                        </label>
                        <input
                            type="text"
                            value={policeStation}
                            onChange={(e) => setPoliceStation(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                District
                            </label>
                            <input
                                type="text"
                                value={district}
                                onChange={(e) => setDistrict(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                State
                            </label>
                            <input
                                type="text"
                                value={stateName}
                                onChange={(e) => setStateName(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
                            />
                        </div>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Investigating Officer
                        </label>
                        <input
                            type="text"
                            value={officerName}
                            onChange={(e) => setOfficerName(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Official Contact / Email
                        </label>
                        <input
                            type="text"
                            value={officerContact}
                            onChange={(e) => setOfficerContact(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Scam Category
                        </label>
                        <input
                            type="text"
                            value={scamCategory}
                            onChange={(e) => setScamCategory(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                    <div className="flex items-center justify-between">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Beneficiary Transfer Hops ({transfers.length})
                        </h3>
                        <button
                            type="button"
                            onClick={addHop}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                        >
                            + Add Hop
                        </button>
                    </div>

                    {transfers.map((tx, idx) => {
                        const bankMeta = resolveBankNodalInfo(tx.beneficiary_ifsc);
                        return (
                            <div
                                key={idx}
                                className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                            >
                                <div className="flex items-center justify-between text-xs">
                                    <span className="font-mono font-bold text-cyan-300">
                                        Hop #{idx + 1} • {bankMeta.bank_name} ({bankMeta.email})
                                    </span>
                                    {transfers.length > 1 && (
                                        <button
                                            type="button"
                                            onClick={() => removeHop(idx)}
                                            className="text-slate-400 hover:text-red-400"
                                        >
                                            Remove
                                        </button>
                                    )}
                                </div>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-5">
                                    <input
                                        type="text"
                                        placeholder="UTR / RRN"
                                        value={tx.utr}
                                        onChange={(e) => updateHop(idx, "utr", e.target.value)}
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                    />
                                    <select
                                        value={tx.channel}
                                        onChange={(e) => updateHop(idx, "channel", e.target.value)}
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                                    >
                                        <option value="UPI">UPI</option>
                                        <option value="IMPS">IMPS</option>
                                        <option value="NEFT">NEFT</option>
                                        <option value="RTGS">RTGS</option>
                                    </select>
                                    <input
                                        type="text"
                                        placeholder="Beneficiary Account"
                                        value={tx.beneficiary_account}
                                        onChange={(e) => updateHop(idx, "beneficiary_account", e.target.value)}
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                    />
                                    <input
                                        type="text"
                                        placeholder="IFSC Code"
                                        value={tx.beneficiary_ifsc}
                                        onChange={(e) =>
                                            updateHop(idx, "beneficiary_ifsc", e.target.value.toUpperCase())
                                        }
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                    />
                                    <input
                                        type="number"
                                        placeholder="Amount INR"
                                        value={tx.amount}
                                        onChange={(e) => updateHop(idx, "amount", e.target.value)}
                                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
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
                        className="rounded-xl bg-cyan-500 px-6 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Generating Notice..." : "Generate Nodal Freeze Notice"}
                    </button>
                </div>
            </form>

            {bundle && (
                <div className="space-y-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/15 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                                {bundle.notice.notice_id}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                {bundle.notice.primary_bank.bank_name} • INR{" "}
                                {bundle.notice.summary.total_disputed_inr.toLocaleString("en-IN")}
                            </h3>
                        </div>
                        <div className="flex flex-wrap gap-2">
                            <button
                                type="button"
                                onClick={handleCopyText}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-100 hover:border-cyan-400"
                            >
                                {copied ? "Copied Plain Text!" : "Copy Plain Text"}
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadOutput(
                                        bundle.plain_text,
                                        `${bundle.notice.notice_id}.txt`,
                                        "text/plain"
                                    )
                                }
                                className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-100 hover:border-cyan-400"
                            >
                                Download .TXT
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadOutput(
                                        bundle.html,
                                        `${bundle.notice.notice_id}.html`,
                                        "text/html"
                                    )
                                }
                                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                                Download Printable HTML
                            </button>
                        </div>
                    </div>

                    <pre className="max-h-80 overflow-x-auto rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {bundle.plain_text}
                    </pre>
                </div>
            )}
        </section>
    );
}