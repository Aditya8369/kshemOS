import { useState } from "react";
import {
    SAMPLE_NOTICES,
    analyzeImageLayoutInBrowser,
    extractTextFromPdfBytes,
    verifyWarrantLocally,
} from "../warrantRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function WarrantVerifierView() {
    const [selectedFile, setSelectedFile] = useState(null);
    const [noticeText, setNoticeText] = useState(SAMPLE_NOTICES[0].text);
    const [activeFilename, setActiveFilename] = useState(
        SAMPLE_NOTICES[0].filename
    );
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [report, setReport] = useState(() =>
        verifyWarrantLocally({
            filename: SAMPLE_NOTICES[0].filename,
            text: SAMPLE_NOTICES[0].text,
            documentType: "pdf_document",
        })
    );

    function loadSample(sample) {
        setSelectedFile(null);
        setActiveFilename(sample.filename);
        setNoticeText(sample.text);
        setError("");
        setReport(
            verifyWarrantLocally({
                filename: sample.filename,
                text: sample.text,
                documentType: sample.filename.endsWith(".pdf")
                    ? "pdf_document"
                    : "scanned_image",
            })
        );
        setEngineMode("local");
    }

    async function handleVerify(e) {
        e.preventDefault();
        setError("");
        const fname = selectedFile?.name || activeFilename || "notice_upload.txt";

        if (API_BASE) {
            setLoading(true);
            try {
                if (selectedFile) {
                    const formData = new FormData();
                    formData.append("file", selectedFile);
                    if (noticeText.trim()) {
                        formData.append("extracted_text", noticeText.trim());
                    }
                    const res = await fetch(`${API_BASE}/api/documents/verify`, {
                        method: "POST",
                        body: formData,
                    });
                    if (res.ok) {
                        setReport(await res.json());
                        setEngineMode("backend");
                        setLoading(false);
                        return;
                    }
                } else if (noticeText.trim()) {
                    const res = await fetch(`${API_BASE}/api/documents/verify-text`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            filename: fname,
                            text: noticeText.trim(),
                        }),
                    });
                    if (res.ok) {
                        setReport(await res.json());
                        setEngineMode("backend");
                        setLoading(false);
                        return;
                    }
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        try {
            let combinedText = noticeText.trim();
            let layoutMetrics = null;
            let docType = "text_submission";

            if (selectedFile) {
                const lower = selectedFile.name.toLowerCase();
                if (lower.endsWith(".pdf")) {
                    docType = "pdf_document";
                    const buf = await selectedFile.arrayBuffer();
                    const pdfText = extractTextFromPdfBytes(buf);
                    combinedText = [combinedText, pdfText].filter(Boolean).join("\n");
                } else if (selectedFile.type.startsWith("image/")) {
                    docType = "scanned_image";
                    layoutMetrics = await analyzeImageLayoutInBrowser(selectedFile);
                }
            }

            const localResult = verifyWarrantLocally({
                filename: fname,
                text: combinedText,
                layoutMetrics,
                documentType: docType,
            });
            setReport(localResult);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Unable to verify document.");
        }
    }

    const score = report?.forgery_score ?? 0;
    const verdictBadge =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Fake Warrant & Legal Notice Forensics Verifier
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Inspect suspicious CBI/ED/RBI notices (PDF, PNG/JPG, or pasted text) for forged emblems, invalid docket numbers, and unlawful UPI/RTGS bail demands.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Forensics: {engineMode === "backend" ? "FastAPI Live" : "Browser Engine"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_NOTICES.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => loadSample(sample)}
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
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Upload Notice File (PDF, PNG, JPEG)
                    </label>
                    <input
                        type="file"
                        accept=".pdf,image/png,image/jpeg,image/webp"
                        onChange={(e) => {
                            const f = e.target.files?.[0] || null;
                            setSelectedFile(f);
                            if (f) setActiveFilename(f.name);
                        }}
                        className="mt-2 block w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 text-sm text-slate-300 file:mr-4 file:rounded-lg file:border-0 file:bg-cyan-500 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-950 hover:file:bg-cyan-400"
                    />
                </div>

                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Extracted / Pasted Notice Text
                    </label>
                    <textarea
                        rows={5}
                        value={noticeText}
                        onChange={(e) => setNoticeText(e.target.value)}
                        placeholder="Paste text from the WhatsApp warrant, seizure order, or freeze letter..."
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3.5 font-mono text-xs text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting Document..." : "Verify Authenticity"}
                    </button>
                </div>
            </form>

            {report && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Forgery Likelihood ({report.filename})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {report.forgery_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${verdictBadge}`}
                                >
                                    {report.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>

                        <div className="text-right text-xs text-slate-400">
                            <div>
                                Court Docket Syntax:{" "}
                                <strong
                                    className={
                                        report.has_valid_court_docket
                                            ? "text-emerald-400"
                                            : "text-amber-300"
                                    }
                                >
                                    {report.has_valid_court_docket ? "Standard CNR/FIR" : "Missing / Unverified"}
                                </strong>
                            </div>
                            {report.detected_dockets?.length > 0 && (
                                <div className="mt-1 font-mono text-red-300">
                                    Fake IDs: {report.detected_dockets.join(", ")}
                                </div>
                            )}
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {report.recommendation}
                    </div>

                    {report.layout_metrics && (
                        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                                <div className="text-[11px] uppercase text-slate-500">Aspect Ratio</div>
                                <div className="mt-1 font-mono text-sm font-bold text-white">
                                    {report.layout_metrics.aspect_ratio}
                                </div>
                            </div>
                            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                                <div className="text-[11px] uppercase text-slate-500">Paper Brightness</div>
                                <div className="mt-1 font-mono text-sm font-bold text-white">
                                    {(report.layout_metrics.white_background_ratio * 100).toFixed(0)}%
                                </div>
                            </div>
                            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                                <div className="text-[11px] uppercase text-slate-500">Header Emblem</div>
                                <div className="mt-1 font-mono text-sm font-bold text-white">
                                    {(report.layout_metrics.header_emblem_gold_ratio * 100).toFixed(2)}%
                                </div>
                            </div>
                            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                                <div className="text-[11px] uppercase text-slate-500">Red Seal Ink</div>
                                <div className="mt-1 font-mono text-sm font-bold text-white">
                                    {(report.layout_metrics.stamp_red_ink_ratio * 100).toFixed(2)}%
                                </div>
                            </div>
                        </div>
                    )}

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Forensic Findings ({report.findings.length})
                        </h3>
                        {report.findings.length === 0 ? (
                            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm text-slate-400">
                                No fake warrant clauses, synthetic docket IDs, or emblem overlay anomalies detected.
                            </p>
                        ) : (
                            <ul className="space-y-2.5">
                                {report.findings.map((item) => (
                                    <li
                                        key={item.code}
                                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                    >
                                        <div className="flex items-center justify-between gap-2">
                                            <span className="font-semibold text-slate-100">
                                                {item.title}
                                            </span>
                                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                                {item.severity}
                                            </span>
                                        </div>
                                        <p className="mt-1 text-xs text-slate-400">{item.detail}</p>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>

                    {/* Statutory Validity Stamp & BNSS § 35 Citizen Rights */}
                    {(() => {
                        const isForged =
                            report.verdict === "forged_scam_document" ||
                            (report.forgery_score ?? 0) >= 50 ||
                            /digital arrest|skype|whatsapp video|online custody|rbi safe account/i.test(noticeText);
                        const stamp = isForged ? "FORGED_EXTORTION_DOCUMENT" : "FORMAT_PLAUSIBLE";
                        const hasCnr = /\b[A-Z]{4}\d{12}\b/.test(noticeText.toUpperCase());

                        return (
                            <div
                                className={`rounded-xl border-2 p-4 space-y-3 text-xs ${
                                    isForged
                                        ? "border-rose-500/60 bg-rose-950/30 text-rose-100"
                                        : "border-emerald-500/50 bg-emerald-950/20 text-emerald-100"
                                }`}
                            >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span className="font-mono font-bold uppercase tracking-wider">
                                        Statutory Validity Stamp
                                    </span>
                                    <span
                                        className={`rounded-full px-3 py-1 font-mono text-[11px] font-extrabold ${
                                            isForged
                                                ? "bg-rose-600 text-white"
                                                : "bg-emerald-600 text-white"
                                        }`}
                                    >
                                        {stamp}
                                    </span>
                                </div>

                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[11px]">
                                    <div className="rounded bg-slate-950/60 p-2 border border-white/10">
                                        16-Char CNR Format: <strong>{hasCnr ? "PRESENT" : "MISSING"}</strong>
                                    </div>
                                    <div className="rounded bg-slate-950/60 p-2 border border-white/10">
                                        Online Custody Clause: <strong>{isForged ? "ILLEGAL DETECTED" : "NONE"}</strong>
                                    </div>
                                    <div className="rounded bg-slate-950/60 p-2 border border-white/10">
                                        eCourts / ICJS Seal: <strong>{hasCnr ? "PLAUSIBLE" : "UNVERIFIED"}</strong>
                                    </div>
                                </div>

                                <div className="rounded-lg bg-amber-500/15 border border-amber-500/40 p-3 text-amber-200">
                                    <strong>BNSS § 35 &amp; § 36 Citizen Rights:</strong> Indian criminal procedure does NOT recognize &ldquo;digital arrest&rdquo; or Skype/WhatsApp judicial custody. Every valid arrest requires physical officer presence, a written arrest memo, and family notification.
                                </div>
                            </div>
                        );
                    })()}
                </div>
            )}
        </section>
    );
}