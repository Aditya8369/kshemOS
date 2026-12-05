import React, { useState } from "react";

export default function CoercionTranscriptView({ apiBase = "" }) {
  const [rawText, setRawText] = useState("");
  const [result, setResult] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    const segments = rawText
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!segments.length) return;
    const res = await fetch(`${apiBase}/api/coercion-scorer/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segments }),
    });
    if (res.ok) setResult(await res.json());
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
    </div>
  );
}
