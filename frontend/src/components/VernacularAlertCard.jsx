import { useEffect, useState } from "react";
import {
    SCENARIO_LABELS,
    SUPPORTED_LANGUAGES,
    getVernacularAdvisoryLocally,
    isSpeechSynthesisAvailable,
    speakVernacularAlert,
    stopSpokenAlert,
} from "../vernacularSpeech";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function VernacularAlertCard({
    defaultScenario = "digital_arrest",
    defaultLang = "hi",
}) {
    const [scenario, setScenario] = useState(defaultScenario);
    const [lang, setLang] = useState(defaultLang);
    const [data, setData] = useState(() =>
        getVernacularAdvisoryLocally(defaultScenario, defaultLang)
    );
    const [engineMode, setEngineMode] = useState("local");
    const [isSpeaking, setIsSpeaking] = useState(false);
    const [speechNote, setSpeechNote] = useState("");
    const [copied, setCopied] = useState(false);

    useEffect(() => {
        let active = true;
        stopSpokenAlert();
        setIsSpeaking(false);
        setSpeechNote("");

        async function loadAdvisory() {
            if (API_BASE) {
                try {
                    const params = new URLSearchParams({ scenario, lang });
                    const res = await fetch(
                        `${API_BASE}/api/vernacular/advisory?${params.toString()}`
                    );
                    if (res.ok) {
                        const payload = await res.json();
                        if (!active) return;
                        setData(payload);
                        setEngineMode("backend");
                        return;
                    }
                } catch {
                    // Fall back to local templates
                }
            }
            if (!active) return;
            setData(getVernacularAdvisoryLocally(scenario, lang));
            setEngineMode("local");
        }

        loadAdvisory();
        return () => {
            active = false;
            stopSpokenAlert();
        };
    }, [scenario, lang]);

    function handlePlayVoice() {
        if (isSpeaking) {
            stopSpokenAlert();
            setIsSpeaking(false);
            return;
        }

        setSpeechNote("");
        const started = speakVernacularAlert({
            text: data.advisory.spoken_alert,
            bcp47: data.language.bcp47,
            rate: 0.92,
            onStart: () => setIsSpeaking(true),
            onEnd: () => setIsSpeaking(false),
            onError: (msg) => {
                setIsSpeaking(false);
                setSpeechNote(msg);
            },
        });

        if (!started && !isSpeechSynthesisAvailable()) {
            setSpeechNote(
                "Voice synthesis is unavailable in this browser; show the warning card directly."
            );
        }
    }

    async function handleCopyShareCard() {
        const shareText = [
            `⚠️ ${data.advisory.headline}`,
            data.advisory.banner,
            "",
            ...data.advisory.family_checklist.map((step, idx) => `${idx + 1}. ${step}`),
            "",
            "National Cyber Crime Helpline: 1930 | cybercrime.gov.in",
        ].join("\n");

        try {
            await navigator.clipboard.writeText(shareText);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        } catch {
            setSpeechNote("Unable to copy automatically; select and share the card text.");
        }
    }

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Family Intervention Audio & Visual Card
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Vernacular Scam Alert & Spoken Warning Generator
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Switch to your family member’s native language and play an immediate spoken warning aloud during a suspicious call.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Templates: {engineMode === "backend" ? "FastAPI Live" : "Local Pack"}
                </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Active Scam Scenario
                    </label>
                    <div className="mt-2 flex flex-wrap gap-2">
                        {Object.entries(SCENARIO_LABELS).map(([key, label]) => (
                            <button
                                key={key}
                                type="button"
                                onClick={() => setScenario(key)}
                                className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${scenario === key
                                        ? "border-cyan-500 bg-cyan-950/40 text-cyan-200"
                                        : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
                                    }`}
                            >
                                {label}
                            </button>
                        ))}
                    </div>
                </div>

                <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Regional Language ({data.language.bcp47})
                    </label>
                    <div className="mt-2 flex flex-wrap gap-2">
                        {Object.entries(SUPPORTED_LANGUAGES).map(([code, meta]) => (
                            <button
                                key={code}
                                type="button"
                                onClick={() => setLang(code)}
                                className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${lang === code
                                        ? "border-amber-400 bg-amber-500/20 text-amber-200"
                                        : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
                                    }`}
                            >
                                {meta.native_name}{" "}
                                <span className="text-[10px] opacity-75">({meta.name})</span>
                            </button>
                        ))}
                    </div>
                </div>
            </div>

            <div className="space-y-5 rounded-2xl border-2 border-red-500/50 bg-gradient-to-br from-red-950/40 via-slate-900 to-slate-950 p-6 shadow-xl">
                <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1.5">
                        <span className="inline-block rounded-full bg-red-600 px-3 py-0.5 text-xs font-extrabold uppercase tracking-wider text-white">
                            CRITICAL FAMILY ALERT • {data.language.native_name}
                        </span>
                        <h3 className="text-2xl font-extrabold leading-snug text-white">
                            {data.advisory.headline}
                        </h3>
                        <p className="text-base font-medium text-amber-200">
                            {data.advisory.banner}
                        </p>
                    </div>

                    <div className="flex flex-wrap gap-2">
                        <button
                            type="button"
                            onClick={handlePlayVoice}
                            className={`rounded-xl px-5 py-3 text-sm font-bold text-slate-950 shadow-lg transition ${isSpeaking
                                    ? "bg-amber-400 hover:bg-amber-300"
                                    : "bg-emerald-400 hover:bg-emerald-300"
                                }`}
                        >
                            {isSpeaking ? "Stop Spoken Warning" : "Play Voice Warning Aloud"}
                        </button>
                        <button
                            type="button"
                            onClick={handleCopyShareCard}
                            className="rounded-xl border border-slate-600 bg-slate-900 px-4 py-3 text-xs font-semibold text-slate-100 hover:border-cyan-400"
                        >
                            {copied ? "Copied for WhatsApp!" : "Copy Family Warning"}
                        </button>
                    </div>
                </div>

                {speechNote && (
                    <p className="rounded-lg border border-amber-500/40 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
                        {speechNote}
                    </p>
                )}

                <div className="rounded-xl border border-slate-700/80 bg-slate-950/80 p-4">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        Spoken Audio Script ({data.language.name})
                    </div>
                    <p className="mt-1.5 text-base leading-relaxed text-slate-100">
                        “{data.advisory.spoken_alert}”
                    </p>
                </div>

                <div className="space-y-2">
                    <div className="text-xs font-bold uppercase tracking-wider text-emerald-300">
                        Immediate Steps to Show on Screen
                    </div>
                    <ol className="list-decimal space-y-2 pl-5 text-sm font-medium text-slate-100">
                        {data.advisory.family_checklist.map((item, idx) => (
                            <li key={idx}>{item}</li>
                        ))}
                    </ol>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800">
                    <button
                        type="button"
                        onClick={() => {
                            const text = data.advisory.whatsapp_share || data.advisory.spoken_alert;
                            navigator.clipboard?.writeText(text);
                            setCopied(true);
                            setTimeout(() => setCopied(false), 2000);
                        }}
                        className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                    >
                        {copied ? "✓ Copied for WhatsApp" : "Copy for WhatsApp"}
                    </button>
                    <button
                        type="button"
                        onClick={async () => {
                            let svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320" viewBox="0 0 640 320"><rect width="640" height="320" rx="20" fill="#0f172a"/><text x="32" y="60" fill="#fbbf24" font-size="16" font-weight="bold">KSHEMOS ALERT (1930)</text><text x="32" y="120" fill="#f8fafc" font-size="14">${(data.advisory.spoken_alert || "").slice(0, 120)}</text></svg>`;
                            if (API_BASE) {
                                try {
                                    const res = await fetch(`${API_BASE}/api/advisory/vernacular-card`, {
                                        method: "POST",
                                        headers: { "Content-Type": "application/json" },
                                        body: JSON.stringify({ scam_category: scenario, language_code: lang }),
                                    });
                                    if (res.ok) {
                                        const card = await res.json();
                                        if (card.svg_card) svg = card.svg_card;
                                    }
                                } catch {
                                    // Use local SVG fallback
                                }
                            }
                            const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement("a");
                            a.href = url;
                            a.download = `kshemOS_Alert_${scenario}_${lang}.svg`;
                            document.body.appendChild(a);
                            a.click();
                            document.body.removeChild(a);
                            URL.revokeObjectURL(url);
                        }}
                        className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
                    >
                        Download Card (.svg)
                    </button>
                </div>
            </div>
        </section>
    );
}