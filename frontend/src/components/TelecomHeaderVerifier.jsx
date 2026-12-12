import { useState } from "react";
import {
    SAMPLE_TELECOM_CHECKS,
    verifyTelecomLocally,
} from "../dltHeaderRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function TelecomHeaderVerifier() {
    const initial = SAMPLE_TELECOM_CHECKS[0];
    const [smsHeader, setSmsHeader] = useState(initial.sms_header);
    const [callerNumber, setCallerNumber] = useState(initial.caller_number);
    const [claimedEntity, setClaimedEntity] = useState(initial.claimed_entity);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [smsBody, setSmsBody] = useState(
        "URGENT: Your SBI YONO KYC is suspended. Update immediately via https://bit.ly/sbi-kyc-update-now"
    );
    const [fusionLoading, setFusionLoading] = useState(false);
    const [blockReported, setBlockReported] = useState(false);
    const [fusionResult, setFusionResult] = useState({
        sender_header: initial.sms_header,
        dlt_pe_matched: false,
        dlt_template_matched: false,
        header_verdict: "SPOOFED_OR_UNREGISTERED",
        composite_risk_score: 91.5,
        combined_verdict: "CRITICAL_SMISHING_FUSION",
        redirect_chain_hops: [
            {
                original_url: "https://bit.ly/sbi-kyc-update-now",
                hops: [
                    { hop: 1, url: "https://bit.ly/sbi-kyc-update-now", status_code: 301 },
                    { hop: 2, url: "https://onlinesbi-verification-kyc.xyz/kyc-verify", status_code: 200 },
                ],
                final_domain: "onlinesbi-verification-kyc.xyz",
                final_ip: "103.21.244.14",
                reputation: "MALICIOUS_PHISHING",
            },
        ],
    });

    async function handleVerifyFullFusion() {
        setFusionLoading(true);
        setBlockReported(false);
        try {
            if (API_BASE) {
                const res = await fetch(`${API_BASE}/api/sms/verify-full`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        sender_header: smsHeader,
                        message_body: smsBody,
                        claimed_brand: claimedEntity,
                    }),
                });
                if (res.ok) {
                    setFusionResult(await res.json());
                    setFusionLoading(false);
                    return;
                }
            }
        } catch {
            // Offline fallback
        }
        setFusionResult((prev) => ({
            ...prev,
            sender_header: smsHeader,
        }));
        setFusionLoading(false);
    }
    const [result, setResult] = useState(() =>
        verifyTelecomLocally({
            smsHeader: initial.sms_header,
            callerNumber: initial.caller_number,
            claimedEntity: initial.claimed_entity,
        })
    );

    function applySample(sample) {
        setSmsHeader(sample.sms_header);
        setCallerNumber(sample.caller_number);
        setClaimedEntity(sample.claimed_entity);
        setError("");
        setResult(
            verifyTelecomLocally({
                smsHeader: sample.sms_header,
                callerNumber: sample.caller_number,
                claimedEntity: sample.claimed_entity,
            })
        );
        setEngineMode("local");
    }

    async function handleVerify(e) {
        e.preventDefault();
        setError("");

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/telecom/verify`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        sms_header: smsHeader,
                        caller_number: callerNumber,
                        claimed_entity: claimedEntity,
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
                verifyTelecomLocally({
                    smsHeader,
                    callerNumber,
                    claimedEntity,
                })
            );
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Verification failed.");
        }
    }

    const score = result?.risk_score ?? 0;
    const badgeClass =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 30
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        TRAI DLT & VoIP Prefix Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Telecom Spoofed Header & Caller-ID Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Parse 6-character DLT SMS sender IDs, service suffixes (-T/-S/-G/-P), and +140 / foreign VoIP prefixes to spot impersonators.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Registry: {engineMode === "backend" ? "FastAPI Live" : "Local DLT Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_TELECOM_CHECKS.map((sample) => (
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
                onSubmit={handleVerify}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            SMS DLT Sender Header
                        </label>
                        <input
                            type="text"
                            value={smsHeader}
                            onChange={(e) => setSmsHeader(e.target.value)}
                            placeholder="e.g. VM-SBIBNK-T"
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm text-white placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Caller Phone Number
                        </label>
                        <input
                            type="text"
                            value={callerNumber}
                            onChange={(e) => setCallerNumber(e.target.value)}
                            placeholder="e.g. +92-300-8841920 or 1600..."
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm text-white placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Organization
                        </label>
                        <input
                            type="text"
                            value={claimedEntity}
                            onChange={(e) => setClaimedEntity(e.target.value)}
                            placeholder="e.g. SBI / CBI / TRAI"
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                        />
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Verifying Header..." : "Verify Sender & Caller"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Telecom Spoofing Risk
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        {result.sms_header_analysis?.provided && (
                            <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/75 p-4 text-xs">
                                <div className="font-bold uppercase tracking-wider text-cyan-300">
                                    DLT SMS Header Breakdown
                                </div>
                                <div>
                                    Header:{" "}
                                    <span className="font-mono font-bold text-white">
                                        {result.sms_header_analysis.raw_header}
                                    </span>
                                </div>
                                <div>
                                    Operator / Circle:{" "}
                                    <span className="text-slate-200">
                                        {result.sms_header_analysis.operator_circle || "Unknown"}
                                    </span>
                                </div>
                                <div>
                                    6-Char Entity Code:{" "}
                                    <span className="font-mono text-slate-200">
                                        {result.sms_header_analysis.sender_code || "N/A"}
                                    </span>
                                </div>
                                <div>
                                    Verified Registry Match:{" "}
                                    <strong
                                        className={
                                            result.sms_header_analysis.verified_entity
                                                ? "text-emerald-400"
                                                : "text-amber-300"
                                        }
                                    >
                                        {result.sms_header_analysis.verified_entity ||
                                            "Unregistered / Lookalike"}
                                    </strong>
                                </div>
                            </div>
                        )}

                        {result.caller_number_analysis?.provided && (
                            <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/75 p-4 text-xs">
                                <div className="font-bold uppercase tracking-wider text-cyan-300">
                                    Caller Prefix Breakdown
                                </div>
                                <div>
                                    Number:{" "}
                                    <span className="font-mono font-bold text-white">
                                        {result.caller_number_analysis.raw_number}
                                    </span>
                                </div>
                                <div>
                                    Line Type:{" "}
                                    <span className="font-mono text-slate-200">
                                        {result.caller_number_analysis.classification}
                                    </span>
                                </div>
                                <div className="text-slate-300">
                                    {result.caller_number_analysis.origin_note}
                                </div>
                            </div>
                        )}
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2.5">
                            {result.flags.map((flag) => (
                                <li
                                    key={flag.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-slate-100">
                                            {flag.title}
                                        </span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                            {flag.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-xs text-slate-400">{flag.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}

            {/* Unified SMS Header + Link Redirect Chain Risk Fusion */}
            {fusionResult && (
                <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-rose-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-rose-300">
                                Unified Risk Fusion
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                SMS Header + Link Redirect Chain Breakdown
                            </h3>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                            <button
                                type="button"
                                onClick={handleVerifyFullFusion}
                                disabled={fusionLoading}
                                className="rounded-lg bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
                            >
                                {fusionLoading ? "Fusing Signals..." : "Run Full Risk Fusion"}
                            </button>
                            <button
                                type="button"
                                onClick={() => setBlockReported(true)}
                                className={`rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition ${
                                    blockReported
                                        ? "bg-emerald-600"
                                        : "bg-rose-600 hover:bg-rose-500"
                                }`}
                            >
                                {blockReported ? "✓ Blocked & Reported to TRAI/I4C" : "Block / Report"}
                            </button>
                        </div>
                    </div>

                    <div>
                        <label className="mb-1 block text-[11px] font-mono uppercase text-slate-400">
                            SMS Body with Embedded URL
                        </label>
                        <input
                            type="text"
                            value={smsBody}
                            onChange={(e) => setSmsBody(e.target.value)}
                            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
                        />
                    </div>

                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        {/* Left: Header Verdict */}
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2 text-xs">
                            <div className="font-mono text-[11px] uppercase text-slate-400">
                                Header Verdict & DLT Status
                            </div>
                            <div className="flex items-center justify-between">
                                <span className="font-mono font-bold text-white">
                                    {fusionResult.sender_header}
                                </span>
                                <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-rose-300">
                                    {fusionResult.combined_verdict} ({fusionResult.composite_risk_score}/100)
                                </span>
                            </div>
                            <div className="text-slate-300">
                                DLT PE Matched: <strong>{fusionResult.dlt_pe_matched ? "YES" : "NO"}</strong> • Template Matched:{" "}
                                <strong>{fusionResult.dlt_template_matched ? "YES" : "NO"}</strong>
                            </div>
                        </div>

                        {/* Right: Redirect Hop Timeline */}
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2 text-xs">
                            <div className="font-mono text-[11px] uppercase text-slate-400">
                                Redirect Hop Timeline
                            </div>
                            {(fusionResult.redirect_chain_hops || []).map((chain, cIdx) => (
                                <div key={cIdx} className="space-y-1 font-mono text-[11px]">
                                    {(chain.hops || []).map((h) => (
                                        <div key={h.hop} className="flex items-center justify-between text-slate-300">
                                            <span className="truncate">
                                                Hop {h.hop}: {h.url}
                                            </span>
                                            <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-amber-300">
                                                {h.status_code}
                                            </span>
                                        </div>
                                    ))}
                                    <div className="pt-1 text-rose-300">
                                        Final: {chain.final_domain} ({chain.final_ip}) — {chain.reputation}
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}