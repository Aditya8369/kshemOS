import { useState } from "react";
import {
    analyzeWavLocally,
    generateSyntheticSampleWavBuffer,
} from "../audioWaveHelpers";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function AudioForensicsPanel() {
    const [transcript, setTranscript] = useState(
        "This is TRAI automated vigilance. Your mobile number will be disconnected in two hours. Press 1 to speak with CBI officer."
    );
    const [selectedFile, setSelectedFile] = useState(null);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [analysis, setAnalysis] = useState(() => {
        const sampleBuf = generateSyntheticSampleWavBuffer("synthetic_ivr");
        return {
            filename: "sample_trai_robocall.wav",
            ...analyzeWavLocally(
                sampleBuf,
                "This is TRAI automated vigilance. Press 1 to speak with CBI officer."
            ),
        };
    });

    async function processBuffer(buffer, filename) {
        setError("");
        if (API_BASE) {
            setLoading(true);
            try {
                const formData = new FormData();
                formData.append(
                    "file",
                    new Blob([buffer], { type: "audio/wav" }),
                    filename
                );
                if (transcript.trim()) {
                    formData.append("transcript", transcript.trim());
                }
                const res = await fetch(`${API_BASE}/api/audio/analyze`, {
                    method: "POST",
                    body: formData,
                });
                if (!res.ok) {
                    const errJson = await res.json().catch(() => ({}));
                    throw new Error(errJson.detail || `Backend returned ${res.status}`);
                }
                const data = await res.json();
                setAnalysis(data);
                setEngineMode("backend");
                setLoading(false);
                return;
            } catch (err) {
                if (String(err.message || "").includes("Unsupported")) {
                    setError(err.message);
                    setLoading(false);
                    return;
                }
            }
            setLoading(false);
        }

        try {
            const localRes = analyzeWavLocally(buffer, transcript);
            setAnalysis({ filename, ...localRes });
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Failed to inspect WAV recording.");
        }
    }

    async function handleFileSubmit(e) {
        e.preventDefault();
        if (!selectedFile) {
            setError("Select a .wav recording or test with one of the built-in samples.");
            return;
        }
        const buffer = await selectedFile.arrayBuffer();
        await processBuffer(buffer, selectedFile.name);
    }

    async function runBuiltInSample(sampleType) {
        const isSynthetic = sampleType === "synthetic_ivr";
        const sampleTranscript = isSynthetic
            ? "This is TRAI automated vigilance. Your mobile number will be disconnected in two hours. Press 1 to speak with CBI officer."
            : "Hi, calling from the clinic reception to confirm your appointment tomorrow at 4 PM.";
        setTranscript(sampleTranscript);
        const buffer = generateSyntheticSampleWavBuffer(sampleType);
        const fname = isSynthetic
            ? "sample_trai_robocall.wav"
            : "sample_organic_caller.wav";
        await processBuffer(buffer, fname);
    }

    const score = analysis?.synthetic_likelihood ?? 0;
    const scoreColor =
        score >= 65
            ? "text-red-400"
            : score >= 35
                ? "text-amber-300"
                : "text-emerald-400";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <h2 className="text-2xl font-bold tracking-tight text-white">
                        Voice & Deepfake Audio Cadence Analyzer
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Inspect call recordings (.wav) for monotone synthetic pitch contours, metronomic TTS pauses, and spoofed IVR DTMF tones.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    DSP Engine: {engineMode === "backend" ? "SciPy / NumPy Live" : "Browser DSP"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                <button
                    type="button"
                    onClick={() => runBuiltInSample("synthetic_ivr")}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                >
                    Load Synthetic TRAI IVR Sample (.wav)
                </button>
                <button
                    type="button"
                    onClick={() => runBuiltInSample("organic_voice")}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                >
                    Load Organic Speech Sample (.wav)
                </button>
            </div>

            <form
                onSubmit={handleFileSubmit}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Upload Call Recording (PCM .WAV)
                    </label>
                    <input
                        type="file"
                        accept=".wav,audio/wav"
                        onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                        className="mt-2 block w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 text-sm text-slate-300 file:mr-4 file:rounded-lg file:border-0 file:bg-cyan-500 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-950 hover:file:bg-cyan-400"
                    />
                </div>

                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Optional Call Transcript Snippet (Correlated with Audio Cadence)
                    </label>
                    <textarea
                        rows={2}
                        value={transcript}
                        onChange={(e) => setTranscript(e.target.value)}
                        placeholder="Paste what the caller or automated IVR said..."
                        className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Analyzing Waveform..." : "Analyze Recording"}
                    </button>
                </div>
            </form>

            {analysis && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Synthetic / IVR Likelihood ({analysis.filename})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className={`text-4xl font-extrabold ${scoreColor}`}>
                                    {analysis.synthetic_likelihood}%
                                </span>
                                <span className="rounded-full border border-slate-700 bg-slate-950 px-3 py-0.5 font-mono text-xs uppercase text-slate-200">
                                    {analysis.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>

                        <div className="flex h-14 items-end gap-0.5 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2">
                            {analysis.waveform_envelope.map((amp, idx) => (
                                <div
                                    key={idx}
                                    className="w-1 rounded-t bg-cyan-400/80"
                                    style={{ height: `${Math.max(10, Math.round(amp * 100))}%` }}
                                />
                            ))}
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {analysis.recommendation}
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                            <div className="text-[11px] uppercase text-slate-500">Pitch Flatness</div>
                            <div className="mt-1 font-mono text-base font-bold text-white">
                                {analysis.acoustic_metrics.pitch_flatness_index}
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                            <div className="text-[11px] uppercase text-slate-500">Mean Pitch / Std</div>
                            <div className="mt-1 font-mono text-base font-bold text-white">
                                {analysis.acoustic_metrics.mean_pitch_hz} ±{" "}
                                {analysis.acoustic_metrics.pitch_std_hz} Hz
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                            <div className="text-[11px] uppercase text-slate-500">Pause Uniformity</div>
                            <div className="mt-1 font-mono text-base font-bold text-white">
                                {(analysis.acoustic_metrics.pause_uniformity * 100).toFixed(0)}% (
                                {analysis.acoustic_metrics.pause_count})
                            </div>
                        </div>
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                            <div className="text-[11px] uppercase text-slate-500">DTMF Carrier</div>
                            <div className="mt-1 truncate font-mono text-sm font-bold text-white">
                                {analysis.acoustic_metrics.dtmf_tones_detected.length > 0
                                    ? analysis.acoustic_metrics.dtmf_tones_detected.join(", ")
                                    : "None"}
                            </div>
                        </div>
                    </div>

                    <div>
                        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                            Acoustic & Script Indicators ({analysis.signals.length})
                        </h3>
                        {analysis.signals.length === 0 ? (
                            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm text-slate-400">
                                No synthetic cadence or IVR carrier anomalies detected.
                            </p>
                        ) : (
                            <ul className="space-y-2.5">
                                {analysis.signals.map((sig) => (
                                    <li
                                        key={sig.code}
                                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                                    >
                                        <div className="flex items-center justify-between gap-2">
                                            <span className="font-semibold text-slate-100">
                                                {sig.title}
                                            </span>
                                            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                                {sig.severity}
                                            </span>
                                        </div>
                                        <p className="mt-1 text-xs text-slate-400">{sig.detail}</p>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                </div>
            )}
        </section>
    );
}