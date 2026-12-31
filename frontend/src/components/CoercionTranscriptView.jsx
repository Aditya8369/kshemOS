import React, { useState } from "react";

export default function CoercionTranscriptView({ apiBase = "" }) {
  const [rawText, setRawText] = useState(
    "This is CBI Officer Sharma. You are under digital arrest.\nDo not disconnect the video call and lock the door.\nTransfer immediately to RBI safe account within 30 minutes."
  );
  const [result, setResult] = useState(null);
  const [coercionResult, setCoercionResult] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    const segments = rawText
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!segments.length) return;
    try {
      const res = await fetch(`${apiBase}/api/coercion-scorer/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ segments }),
      });
      if (res.ok) setResult(await res.json());
    } catch {
      // Offline fallback
    }

    try {
      const cRes = await fetch(`${apiBase}/api/transcript/analyze-coercion`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ segments }),
      });
      if (cRes.ok) {
        setCoercionResult(await cRes.json());
        return;
      }
    } catch {
      // Offline fallback
    }

    const lines = segments.map((text, index) => {
      const l = text.toLowerCase();
      const tactics = [];
      if (/do not disconnect|lock the door|stay on video|nobody should know/.test(l)) tactics.push("ISOLATION");
      if (/cbi|digital arrest|warrant|police|supreme court/.test(l)) tactics.push("AUTHORITY_THREAT");
      if (/transfer immediately|rbi safe account|within 30 minutes|security deposit/.test(l)) tactics.push("FINANCIAL_URGENCY");
      return {
        index,
        text,
        tactics,
        severity: tactics.includes("ISOLATION") || tactics.includes("AUTHORITY_THREAT") ? "critical" : tactics.length ? "high" : "none",
      };
    });
    const idxScore = Math.min(100, lines.reduce((acc, ln) => acc + ln.tactics.length * 35, 0));
    setCoercionResult({
      coercion_index: idxScore,
      verdict: idxScore >= 60 ? "CRITICAL_COERCION" : idxScore >= 25 ? "ELEVATED_PRESSURE" : "LOW_RISK",
      lines,
    });
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">Multilingual Coercion &amp; Scam Transcript Scorer</h2>
      <form onSubmit={handleAnalyze} className="mt-4 grid gap-3">
        <textarea
          rows={4}
          value={rawText}
          onChange={(e) => setRawText(e.target.value)}
          placeholder="Paste transcript lines (English / Hindi / Hinglish)..."
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-500"
        >
          Score Coercion Risk
        </button>
      </form>

      {result && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-sm">
          <p>
            Coercion Score: <strong>{result.coercion_score}/100</strong> ({result.verdict})
          </p>
          <ul className="mt-2 space-y-1 text-xs">
            {result.segments.map((seg) => (
              <li
                key={seg.index}
                className={seg.cues.length ? "text-amber-300" : "text-slate-400"}
              >
                {seg.text} {seg.cues.length ? `[${seg.cues.join(", ")}]` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
      {coercionResult && (
        <div className="mt-4 space-y-3 rounded-lg border border-rose-500/40 bg-slate-800/80 p-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-xs font-bold uppercase text-rose-300">
              Live Coercion Pressure Gauge
            </span>
            <span className="font-mono text-xs font-bold text-white">
              {coercionResult.coercion_index}/100 ({coercionResult.verdict})
            </span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-950">
            <div
              className={`h-full transition-all ${
                coercionResult.coercion_index >= 60
                  ? "bg-rose-500"
                  : coercionResult.coercion_index >= 25
                  ? "bg-amber-500"
                  : "bg-emerald-500"
              }`}
              style={{ width: `${coercionResult.coercion_index}%` }}
            />
          </div>
          <ul className="space-y-1.5 text-xs">
            {(coercionResult.lines || []).map((ln) => (
              <li
                key={ln.index}
                className={`rounded border px-3 py-2 ${
                  ln.severity === "critical"
                    ? "border-rose-500/40 bg-rose-950/30 text-rose-200"
                    : ln.severity === "high"
                    ? "border-amber-500/40 bg-amber-950/30 text-amber-200"
                    : "border-slate-700 bg-slate-900/60 text-slate-300"
                }`}
              >
                <span>{ln.text}</span>
                {ln.tactics?.length > 0 && (
                  <span className="ml-2 font-mono text-[10px] font-bold uppercase text-rose-300">
                    [{ln.tactics.join(", ")}]
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
