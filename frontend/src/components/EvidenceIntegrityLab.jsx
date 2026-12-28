import { useState } from "react";
import { inspectEvidenceFileLocally } from "../mediaHashUtils";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function EvidenceIntegrityLab() {
    const [selectedFile, setSelectedFile] = useState(null);
    const [claimedSource, setClaimedSource] = useState("payment_screenshot");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(null);
    const [copiedHash, setCopiedHash] = useState(false);

    async function handleInspect(e) {
        e.preventDefault();
        if (!selectedFile) {
            setError("Select a screenshot or image file to inspect.");
            return;
        }
        setError("");
        setLoading(true);

        if (API_BASE) {
            try {
                const form = new FormData();
                form.append("file", selectedFile);
                form.append("claimed_source", claimedSource);
                const res = await fetch(`${API_BASE}/api/evidence-integrity/inspect`, {
                    method: "POST",
                    body: form,
                });
                if (res.ok) {
                    setResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
                const errJson = await res.json().catch(() => ({}));
                if (res.status >= 400 && errJson.detail) {
                    setError(errJson.detail);
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
        }

        try {
            const localRes = await inspectEvidenceFileLocally(selectedFile, claimedSource);
            setResult(localRes);
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Failed to inspect evidence image.");
        }
        setLoading(false);
    }

    async function handleCopySha() {
        if (!result?.hashes?.sha256) return;
        try {
            await navigator.clipboard.writeText(result.hashes.sha256);
            setCopiedHash(true);
            setTimeout(() => setCopiedHash(false), 1800);
        } catch {
            setError("Unable to copy hash automatically.");
        }
    }

    const score = result?.tampering_score ?? 0;
    const badgeClass =
        score >= 60
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 25
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Zero-Dependency Image Forensics
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Evidence Screenshot Integrity & EXIF Lab
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Compute SHA-256 evidentiary hashes, detect editor signatures (Photoshop, Canva, Snapseed, WhatsApp), and flag unusual crop ratios.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Lab: {engineMode === "backend" ? "FastAPI Live" : "Browser Crypto"}
                </span>
            </div>

            <form
                onSubmit={handleInspect}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Evidence Screenshot / Image (PNG, JPEG, WEBP, GIF)
                        </label>
                        <input
                            type="file"
                            accept="image/*"
                            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                            className="mt-1.5 block w-full rounded-xl border border-slate-700 bg-slate-950 p-2 text-xs text-slate-200 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-950"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed Origin Type
                        </label>
                        <select
                            value={claimedSource}
                            onChange={(e) => setClaimedSource(e.target.value)}
                            className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white"
                        >
                            <option value="payment_screenshot">UPI / Bank Payment Screenshot</option>
                            <option value="chat_screenshot">WhatsApp / Telegram Chat Screenshot</option>
                            <option value="original_camera_photo">Claimed Original Camera Photo</option>
                        </select>
                    </div>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Inspecting Image..." : "Verify Evidence Integrity"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Tampering Risk Score ({result.filename})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.tampering_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeClass}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                        <div className="text-right font-mono text-xs text-slate-400">
                            {result.format} • {(result.size_bytes / 1024).toFixed(1)} KB
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-3.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                            <span className="font-bold uppercase tracking-wider text-cyan-300">
                                SHA-256 Evidentiary Hash
                            </span>
                            <button
                                type="button"
                                onClick={handleCopySha}
                                className="rounded border border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:border-cyan-400"
                            >
                                {copiedHash ? "Copied!" : "Copy Hash"}
                            </button>
                        </div>
                        <div className="mt-1 break-all font-mono text-slate-100">
                            {result.hashes.sha256}
                        </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">Dimensions</div>
                            <div className="mt-1 font-mono font-bold text-white">
                                {result.dimensions.width && result.dimensions.height
                                    ? `${result.dimensions.width} × ${result.dimensions.height}`
                                    : "Unavailable"}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">Closest Ratio</div>
                            <div className="mt-1 font-semibold text-slate-200">
                                {result.dimensions.closest_standard}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-3">
                            <div className="text-[10px] uppercase text-slate-500">EXIF / XMP</div>
                            <div className="mt-1 font-mono text-slate-200">
                                EXIF: {result.metadata_markers.has_exif_segment ? "YES" : "NO"} • XMP:{" "}
                                {result.metadata_markers.has_xmp_metadata ? "YES" : "NO"}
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
                                        <span className="font-semibold text-white">{flag.title}</span>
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