import { useState } from "react";
import {
    SAMPLE_WALLET_SCANS,
    screenCryptoWalletLocally,
} from "../cryptoWalletRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function CryptoWalletScreener() {
    const initial = SAMPLE_WALLET_SCANS[0];
    const [walletAddress, setWalletAddress] = useState(initial.wallet_address);
    const [contextNotes, setContextNotes] = useState(initial.context_notes);
    const [txHash, setTxHash] = useState(initial.tx_hash);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        screenCryptoWalletLocally({
            walletAddress: initial.wallet_address,
            contextNotes: initial.context_notes,
            txHash: initial.tx_hash,
        })
    );

    function applySample(sample) {
        setWalletAddress(sample.wallet_address);
        setContextNotes(sample.context_notes);
        setTxHash(sample.tx_hash);
        setError("");
        setResult(
            screenCryptoWalletLocally({
                walletAddress: sample.wallet_address,
                contextNotes: sample.context_notes,
                txHash: sample.tx_hash,
            })
        );
        setEngineMode("local");
    }

    async function handleScreen(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/crypto/screen`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        wallet_address: walletAddress,
                        context_notes: contextNotes,
                        tx_hash: txHash,
                    }),
                });
                if (res.ok) {
                    setResult(await res.json());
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
            setResult(
                screenCryptoWalletLocally({
                    walletAddress,
                    contextNotes,
                    txHash,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Screening failed.");
        }
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Zero-API Blockchain Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Crypto Wallet Address & P2P Cash-Out Screener
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate EVM, TRON TRC-20, and Bitcoin Bech32/Base58 checksums, screen local mule watchlists, and flag cross-chain hops for VASP subpoena packets.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Screener: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_WALLET_SCANS.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleScreen}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Blockchain Wallet Address
                        </label>
                        <input
                            type="text"
                            value={walletAddress}
                            onChange={(e) => setWalletAddress(e.target.value)}
                            placeholder="T9yD14... or 0x... or bc1q..."
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Optional Transaction Hash (TXID)
                        </label>
                        <input
                            type="text"
                            value={txHash}
                            onChange={(e) => setTxHash(e.target.value)}
                            placeholder="0x... or hex TXID"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        P2P Escrow / Chat Instructions
                    </label>
                    <textarea
                        rows={3}
                        value={contextNotes}
                        onChange={(e) => setContextNotes(e.target.value)}
                        placeholder="Paste USDT purchase instructions, bridge details, or chat notes..."
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Screening..." : "Screen Wallet & P2P Context"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Crypto Laundering Risk Score
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {result.risk_band} risk
                                </span>
                            </div>
                        </div>

                        {result.subpoena_priority && (
                            <span className="rounded-lg border border-red-500/40 bg-red-500/15 px-3 py-1.5 font-mono text-xs font-bold uppercase text-red-300">
                                VASP Subpoena Priority
                            </span>
                        )}
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">Chain</div>
                            <div className="mt-1 font-bold text-cyan-300">
                                {result.chain_analysis.chain}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Format / Checksum
                            </div>
                            <div className="mt-1 font-mono text-slate-200">
                                {result.chain_analysis.checksum_status}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 text-xs">
                            <div className="text-[10px] uppercase text-slate-500">
                                Watchlist Hit
                            </div>
                            <div
                                className={`mt-1 font-bold ${result.watchlist_match ? "text-red-300" : "text-emerald-400"
                                    }`}
                            >
                                {result.watchlist_match
                                    ? result.watchlist_match.cluster
                                    : "No Match"}
                            </div>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2.5">
                            {result.flags.map((flag) => (
                                <li
                                    key={flag.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-white">
                                            {flag.title}
                                        </span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {flag.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-slate-400">{flag.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}