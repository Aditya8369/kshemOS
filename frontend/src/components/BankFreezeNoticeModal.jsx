import { useState } from "react";
import {
    BANK_NODAL_DIRECTORY,
    generateFreezeNoticeLocally,
} from "../noticeTemplates";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function triggerDownload(content, filename, mimeType) {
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

export default function BankFreezeNoticeModal({
    isOpen = true,
    onClose,
    initialIncident = {},
}) {
    const [incidentId, setIncidentId] = useState(
        initialIncident.incident_id || "INC-4082"
    );
    const [reportId, setReportId] = useState(
        initialIncident.report_id || "RPT-9914"
    );
    const [complainantName, setComplainantName] = useState(
        initialIncident.complainant_name || "Rohan Kulkarni"
    );
    const [category, setCategory] = useState(
        initialIncident.category || "Digital Arrest / Fake CBI Extortion"
    );
    const [region, setRegion] = useState(initialIncident.region || "Pune");
    const [suspectAccount, setSuspectAccount] = useState(
        initialIncident.suspect_account_id || "ACC-1002"
    );
    const [bankCode, setBankCode] = useState(
        initialIncident.bank_code || "ICICI"
    );
    const [ringId, setRingId] = useState(
        initialIncident.ring_id || "RING-ALPHA-01"
    );
    const [muleProbability, setMuleProbability] = useState(
        initialIncident.mule_probability ?? 0.89
    );
    const [issuingOfficer, setIssuingOfficer] = useState(
        "PI S. Deshmukh — Cyber Crime Cell"
    );
    const [issuingUnit, setIssuingUnit] = useState(
        "Pune City Cyber Police Station"
    );
    const [transactions, setTransactions] = useState([
        {
            utr: "UTR433910294812",
            beneficiary_account: "ACC-1002",
            ifsc: "ICIC0001024",
            amount: 245000,
            channel: "IMPS",
        },
    ]);

    const [generated, setGenerated] = useState(null);
    const [previewTab, setPreviewTab] = useState("markdown");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    if (!isOpen) return null;

    function updateTx(index, field, value) {
        setTransactions((prev) =>
            prev.map((tx, idx) => (idx === index ? { ...tx, [field]: value } : tx))
        );
    }

    function addTxRow() {
        setTransactions((prev) => [
            ...prev,
            {
                utr: "",
                beneficiary_account: suspectAccount,
                ifsc: `${bankCode.slice(0, 4)}0001024`,
                amount: 50000,
                channel: "IMPS",
            },
        ]);
    }

    async function handleGenerate(e) {
        e.preventDefault();
        setError("");
        const requestBody = {
            incident_id: incidentId,
            report_id: reportId,
            complainant_name: complainantName,
            category,
            region,
            suspect_account_id: suspectAccount,
            bank_code: bankCode,
            ring_id: ringId,
            mule_probability: Number(muleProbability),
            issuing_officer: issuingOfficer,
            issuing_unit: issuingUnit,
            transactions: transactions.map((tx) => ({
                ...tx,
                amount: Number(tx.amount) || 0,
            })),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/notices/freeze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(requestBody),
                });
                if (res.ok) {
                    const data = await res.json();
                    setGenerated(data);
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        try {
            const localResult = generateFreezeNoticeLocally(requestBody);
            setGenerated(localResult);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Failed to generate bank freeze notice.");
        }
    }

    const noticeId = generated?.notice?.notice_id || "freeze-notice";

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
            <div className="max-h-[92vh] w-full max-w-5xl overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-6 text-slate-100 shadow-2xl">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                    <div>
                        <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                            Golden-Hour Lien & Freeze Directive
                        </span>
                        <h2 className="mt-1 text-xl font-bold text-white">
                            Bank Nodal Officer Freeze Notice Generator (BNSS Sec. 94 & 106)
                        </h2>
                    </div>
                    <div className="flex items-center gap-2">
                        <span className="rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-xs text-slate-300">
                            {engineMode === "backend" ? "FastAPI Live" : "Client Generator"}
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

                <form onSubmit={handleGenerate} className="mt-5 space-y-5">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Incident ID
                            </label>
                            <input
                                type="text"
                                value={incidentId}
                                onChange={(e) => setIncidentId(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Report Reference
                            </label>
                            <input
                                type="text"
                                value={reportId}
                                onChange={(e) => setReportId(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Beneficiary Bank Nodal Desk
                            </label>
                            <select
                                value={bankCode}
                                onChange={(e) => setBankCode(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                            >
                                {Object.entries(BANK_NODAL_DIRECTORY).map(([code, meta]) => (
                                    <option key={code} value={code}>
                                        {code} — {meta.bank_name}
                                    </option>
                                ))}
                            </select>
                        </div>

                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Suspect Mule Account
                            </label>
                            <input
                                type="text"
                                value={suspectAccount}
                                onChange={(e) => setSuspectAccount(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Fraud Graph Ring ID
                            </label>
                            <input
                                type="text"
                                value={ringId}
                                onChange={(e) => setRingId(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Mule Probability (0.0 – 1.0)
                            </label>
                            <input
                                type="number"
                                step="0.01"
                                min={0}
                                max={1}
                                value={muleProbability}
                                onChange={(e) => setMuleProbability(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
                            />
                        </div>

                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Complainant Name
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
                                Issuing Officer
                            </label>
                            <input
                                type="text"
                                value={issuingOfficer}
                                onChange={(e) => setIssuingOfficer(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] font-semibold uppercase text-slate-400">
                                Cyber Cell Unit / Region
                            </label>
                            <input
                                type="text"
                                value={`${issuingUnit} (${region})`}
                                onChange={(e) => setIssuingUnit(e.target.value)}
                                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                            />
                        </div>
                    </div>

                    <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                        <div className="flex items-center justify-between">
                            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                                Disputed Transactions ({transactions.length})
                            </span>
                            <button
                                type="button"
                                onClick={addTxRow}
                                className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                            >
                                + Add UTR Row
                            </button>
                        </div>

                        {transactions.map((tx, idx) => (
                            <div
                                key={idx}
                                className="grid grid-cols-1 gap-2 sm:grid-cols-5"
                            >
                                <input
                                    type="text"
                                    placeholder="UTR Number"
                                    value={tx.utr}
                                    onChange={(e) => updateTx(idx, "utr", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                                <input
                                    type="text"
                                    placeholder="Beneficiary Account"
                                    value={tx.beneficiary_account}
                                    onChange={(e) =>
                                        updateTx(idx, "beneficiary_account", e.target.value)
                                    }
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                                <input
                                    type="text"
                                    placeholder="IFSC"
                                    value={tx.ifsc}
                                    onChange={(e) => updateTx(idx, "ifsc", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                                <input
                                    type="number"
                                    placeholder="Amount (INR)"
                                    value={tx.amount}
                                    onChange={(e) => updateTx(idx, "amount", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                                <input
                                    type="text"
                                    placeholder="Channel (IMPS/RTGS)"
                                    value={tx.channel}
                                    onChange={(e) => updateTx(idx, "channel", e.target.value)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-white"
                                />
                            </div>
                        ))}
                    </div>

                    {error && <p className="text-sm text-red-400">{error}</p>}

                    <div className="flex justify-end">
                        <button
                            type="submit"
                            disabled={loading}
                            className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                        >
                            {loading ? "Compiling Directive..." : "Generate Legal Freeze Notice"}
                        </button>
                    </div>
                </form>

                {generated && (
                    <div className="mt-6 space-y-4 border-t border-slate-800 pt-5">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="flex gap-2">
                                {["markdown", "html", "json"].map((tab) => (
                                    <button
                                        key={tab}
                                        type="button"
                                        onClick={() => setPreviewTab(tab)}
                                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase ${previewTab === tab
                                                ? "bg-cyan-500 text-slate-950"
                                                : "border border-slate-700 bg-slate-950 text-slate-300"
                                            }`}
                                    >
                                        {tab} Preview
                                    </button>
                                ))}
                            </div>

                            <div className="flex flex-wrap gap-2">
                                <button
                                    type="button"
                                    onClick={() =>
                                        triggerDownload(
                                            JSON.stringify(generated.notice, null, 2),
                                            `${noticeId}.json`,
                                            "application/json"
                                        )
                                    }
                                    className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                                >
                                    Download JSON
                                </button>
                                <button
                                    type="button"
                                    onClick={() =>
                                        triggerDownload(
                                            generated.exports.markdown,
                                            `${noticeId}.md`,
                                            "text/markdown"
                                        )
                                    }
                                    className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400"
                                >
                                    Download Markdown
                                </button>
                                <button
                                    type="button"
                                    onClick={() =>
                                        triggerDownload(
                                            generated.exports.html,
                                            `${noticeId}.html`,
                                            "text/html"
                                        )
                                    }
                                    className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                                >
                                    Download HTML Notice
                                </button>
                            </div>
                        </div>

                        <pre className="max-h-72 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200 whitespace-pre-wrap">
                            {previewTab === "json"
                                ? JSON.stringify(generated.notice, null, 2)
                                : previewTab === "html"
                                    ? generated.exports.html
                                    : generated.exports.markdown}
                        </pre>
                    </div>
                )}
            </div>
        </div>
    );
}