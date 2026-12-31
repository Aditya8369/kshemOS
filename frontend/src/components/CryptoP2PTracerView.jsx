import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const SAMPLE_HOPS = [
    {
        from_address: "TNPeeaaFB7K9cmo4uQpcU32zGK8G1NYqeL",
        to_address: "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb",
        tx_hash: "4e1a8f90d2b44c11a8b90e3f21c07d44e119b2a899410234567890abcdef1234",
        amount_usdt: 4850,
        dwell_minutes: 4,
        exchange_tag: "Offshore P2P Escrow Desk",
    },
    {
        from_address: "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb",
        to_address: "TJDENsfBJs4RFETt1X1W8wMDc8M5XnJhCe",
        tx_hash: "9a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f809",
        amount_usdt: 4820,
        dwell_minutes: 7,
        exchange_tag: "Binance Hot Wallet 2 (TRC-20)",
    },
];

function downloadFile(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function traceLocally({ indianMuleAccount, indianMuleIfsc, ncrpAck, asset, hops }) {
    let taint = 20;
    const annotated = hops.map((h, idx) => {
        const net = h.to_address.startsWith("T")
            ? "TRON_TRC20"
            : h.to_address.startsWith("0x")
                ? "ETH_ERC20"
                : "UNKNOWN";
        const isOffshore = h.to_address === "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb";
        const isExchange = h.to_address === "TJDENsfBJs4RFETt1X1W8wMDc8M5XnJhCe";
        let delta = 10 + (Number(h.dwell_minutes) <= 10 ? 14 : 0);
        if (isOffshore) delta += 27;
        if (isExchange) delta += 13;
        taint = Math.min(100, Number((taint * 0.96 + delta).toFixed(1)));
        return {
            hop_index: idx + 1,
            network: net,
            from_address: h.from_address,
            to_address: h.to_address,
            tx_hash: h.tx_hash || null,
            amount_usdt: Number(h.amount_usdt) || 0,
            dwell_minutes: Number(h.dwell_minutes) || 0,
            exchange_label: h.exchange_tag || (isOffshore ? "Offshore P2P Escrow" : isExchange ? "Binance Hot Wallet 2" : "Unknown Wallet"),
            fiu_registered: isExchange,
            hop_taint_score: taint,
            flags: isOffshore ? ["offshore_unregistered_vasp"] : isExchange ? ["fiu_reporting_exchange_deposit"] : [],
        };
    });

    const total = annotated.reduce((s, h) => s + h.amount_usdt, 0);
    return {
        trace_id: `VDA-LOCAL-${Date.now().toString().slice(-6)}`,
        traced_at: new Date().toISOString(),
        ncrp_ack_number: ncrpAck,
        indian_mule_account: indianMuleAccount,
        indian_mule_ifsc: indianMuleIfsc,
        asset,
        hop_count: annotated.length,
        total_usdt_volume: total,
        terminal_taint_score: taint,
        risk_band: taint >= 70 ? "critical" : taint >= 45 ? "high" : "medium",
        hops: annotated,
    };
}

export default function CryptoP2PTracerView() {
    const [indianMuleAccount, setIndianMuleAccount] = useState("918020045112890");
    const [indianMuleIfsc, setIndianMuleIfsc] = useState("ICIC0001024");
    const [ncrpAck, setNcrpAck] = useState("3261230001945");
    const [asset, setAsset] = useState("USDT");
    const [hops, setHops] = useState(SAMPLE_HOPS);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [traceResult, setTraceResult] = useState(() =>
        traceLocally({
            indianMuleAccount: "918020045112890",
            indianMuleIfsc: "ICIC0001024",
            ncrpAck: "3261230001945",
            asset: "USDT",
            hops: SAMPLE_HOPS,
        })
    );
    const [freezeNotice, setFreezeNotice] = useState(null);
    const [targetVaspName, setTargetVaspName] = useState("Binance Law Enforcement Desk");
    const [targetVaspEmail, setTargetVaspEmail] = useState("lawenforcement@binance.com");

    function updateHop(idx, field, val) {
        setHops((prev) => prev.map((h, i) => (i === idx ? { ...h, [field]: val } : h)));
    }

    function addHop() {
        const lastTo = hops[hops.length - 1]?.to_address || "";
        setHops((prev) => [
            ...prev,
            { from_address: lastTo, to_address: "", tx_hash: "", amount_usdt: 1000, dwell_minutes: 5, exchange_tag: "" },
        ]);
    }

    async function handleTrace(e) {
        e.preventDefault();
        setFreezeNotice(null);
        const payload = {
            indian_mule_account: indianMuleAccount,
            indian_mule_ifsc: indianMuleIfsc,
            ncrp_ack_number: ncrpAck,
            asset,
            hops: hops.map((h) => ({
                ...h,
                amount_usdt: Number(h.amount_usdt) || 0,
                dwell_minutes: Number(h.dwell_minutes) || 0,
            })),
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/crypto/trace`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setTraceResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setTraceResult(
            traceLocally({ indianMuleAccount, indianMuleIfsc, ncrpAck, asset, hops: payload.hops })
        );
        setEngineMode("local");
    }

    async function handleGenerateFreezeNotice() {
        if (!traceResult) return;
        if (API_BASE) {
            try {
                const res = await fetch(`${API_BASE}/api/crypto/freeze-notice`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        trace_result: traceResult,
                        target_vasp_name: targetVaspName,
                        target_vasp_email: targetVaspEmail,
                    }),
                });
                if (res.ok) {
                    setFreezeNotice(await res.json());
                    return;
                }
            } catch {
                // Fallback below
            }
        }

        const plainLines = [
            `URGENT VDA FREEZE NOTICE — ${traceResult.trace_id}`,
            `TO: ${targetVaspName} (${targetVaspEmail})`,
            `NCRP / 1930 ACK: ${traceResult.ncrp_ack_number}`,
            `ORIGINATING INR MULE: ${traceResult.indian_mule_account} (${traceResult.indian_mule_ifsc})`,
            `TOTAL VOLUME: ${traceResult.asset} ${traceResult.total_usdt_volume.toLocaleString("en-IN")}`,
            `TERMINAL TAINT: ${traceResult.terminal_taint_score}/100`,
            "",
            ...traceResult.hops.map(
                (h) => `Hop #${h.hop_index} [${h.network}] ${h.from_address} -> ${h.to_address} (${h.amount_usdt} ${traceResult.asset}) | Taint: ${h.hop_taint_score}`
            ),
        ];
        setFreezeNotice({
            notice_id: `VDA-FRZ-LOCAL-${Date.now().toString().slice(-6)}`,
            plain_text: plainLines.join("\n"),
            html: `<pre>${plainLines.join("\n")}</pre>`,
        });
    }

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        FIU-IND VDA & TRC-20 / ERC-20 Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Crypto P2P Off-Ramp Tracer & VDA Freeze Notice
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Trace TRON (TRC-20) and Ethereum (ERC-20) USDT hops from Indian mule accounts into offshore P2P escrow wallets and generate VDA freeze requests.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Tracer: {engineMode === "backend" ? "FastAPI Live" : "Local Engine"}
                </span>
            </div>

            <form onSubmit={handleTrace} className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <input
                        type="text"
                        value={indianMuleAccount}
                        onChange={(e) => setIndianMuleAccount(e.target.value)}
                        placeholder="Originating Mule A/C"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={indianMuleIfsc}
                        onChange={(e) => setIndianMuleIfsc(e.target.value.toUpperCase())}
                        placeholder="IFSC Code"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={ncrpAck}
                        onChange={(e) => setNcrpAck(e.target.value)}
                        placeholder="NCRP / 1930 Ack"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <select
                        value={asset}
                        onChange={(e) => setAsset(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    >
                        <option value="USDT">USDT (Tether)</option>
                        <option value="USDC">USDC</option>
                        <option value="TRX">TRX</option>
                        <option value="ETH">ETH</option>
                    </select>
                </div>

                <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            On-Chain Wallet Hops ({hops.length})
                        </span>
                        <button
                            type="button"
                            onClick={addHop}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                        >
                            + Add Hop
                        </button>
                    </div>
                    {hops.map((hop, idx) => (
                        <div key={idx} className="grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3 sm:grid-cols-6">
                            <input
                                type="text"
                                placeholder="From Wallet"
                                value={hop.from_address}
                                onChange={(e) => updateHop(idx, "from_address", e.target.value)}
                                className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-[11px] text-white sm:col-span-2"
                            />
                            <input
                                type="text"
                                placeholder="To Wallet"
                                value={hop.to_address}
                                onChange={(e) => updateHop(idx, "to_address", e.target.value)}
                                className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-[11px] text-white sm:col-span-2"
                            />
                            <input
                                type="number"
                                placeholder="Amount"
                                value={hop.amount_usdt}
                                onChange={(e) => updateHop(idx, "amount_usdt", e.target.value)}
                                className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-[11px] text-white"
                            />
                            <input
                                type="number"
                                placeholder="Dwell (min)"
                                value={hop.dwell_minutes}
                                onChange={(e) => updateHop(idx, "dwell_minutes", e.target.value)}
                                className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-[11px] text-white"
                            />
                        </div>
                    ))}
                </div>

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Tracing Hops..." : "Compute Hop-by-Hop Taint"}
                    </button>
                </div>
            </form>

            {traceResult && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="font-mono text-xs text-cyan-300">{traceResult.trace_id}</div>
                            <div className="mt-1 text-3xl font-extrabold text-white">
                                Taint Score: {traceResult.terminal_taint_score}
                                <span className="text-base font-normal text-slate-500">/100</span>
                            </div>
                        </div>
                        <div className="text-right font-mono text-xs text-slate-300">
                            Volume: <strong>{traceResult.asset} {traceResult.total_usdt_volume.toLocaleString("en-IN")}</strong> • {traceResult.hop_count} Hop(s)
                        </div>
                    </div>

                    <div className="space-y-2.5">
                        {traceResult.hops.map((h) => (
                            <div key={h.hop_index} className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono font-bold text-cyan-300">
                                        Hop #{h.hop_index} [{h.network}] → {h.exchange_label}
                                    </span>
                                    <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono font-bold text-red-300">
                                        Taint: {h.hop_taint_score}/100
                                    </span>
                                </div>
                                <div className="mt-1 break-all font-mono text-[11px] text-slate-400">
                                    {h.from_address} → {h.to_address} ({h.amount_usdt} {traceResult.asset}, {h.dwell_minutes} min dwell)
                                </div>
                            </div>
                        ))}
                    </div>

                    <div className="space-y-3 border-t border-slate-800 pt-4">
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                            <input
                                type="text"
                                value={targetVaspName}
                                onChange={(e) => setTargetVaspName(e.target.value)}
                                placeholder="Target VASP Name"
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                            />
                            <input
                                type="text"
                                value={targetVaspEmail}
                                onChange={(e) => setTargetVaspEmail(e.target.value)}
                                placeholder="Compliance Email"
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                            />
                            <button
                                type="button"
                                onClick={handleGenerateFreezeNotice}
                                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                            >
                                Generate FIU-IND VDA Freeze Notice
                            </button>
                        </div>

                        {freezeNotice && (
                            <div className="space-y-2 rounded-xl border border-emerald-500/40 bg-emerald-950/15 p-4">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono text-xs font-bold text-emerald-300">
                                        {freezeNotice.notice_id}
                                    </span>
                                    <div className="flex gap-2">
                                        <button
                                            type="button"
                                            onClick={() =>
                                                downloadFile(freezeNotice.plain_text, `${freezeNotice.notice_id}.txt`, "text/plain")
                                            }
                                            className="rounded border border-slate-600 bg-slate-900 px-3 py-1 text-xs font-semibold text-white"
                                        >
                                            Download .TXT
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() =>
                                                downloadFile(freezeNotice.html, `${freezeNotice.notice_id}.html`, "text/html")
                                            }
                                            className="rounded bg-emerald-500 px-3 py-1 text-xs font-semibold text-slate-950"
                                        >
                                            Download HTML
                                        </button>
                                    </div>
                                </div>
                                <pre className="max-h-60 overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-200">
                                    {freezeNotice.plain_text}
                                </pre>
                            </div>
                        )}
                    </div>
                </div>
            )}
        </section>
    );
}