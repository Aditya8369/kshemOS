import React, { useState } from "react";

export default function TelecomRiskTimeline({ apiBase = "" }) {
  const [phone, setPhone] = useState("+919876543210");
  const [isVoip, setIsVoip] = useState(false);
  const [result, setResult] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    const res = await fetch(`${apiBase}/api/telecom-correlator/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone_number: phone,
        is_voip_cli: isVoip,
        events: [],
      }),
    });
    if (res.ok) setResult(await res.json());
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">SIM-Swap &amp; Telecom Risk Timeline</h2>
      <form onSubmit={handleAnalyze} className="mt-4 flex flex-wrap items-center gap-3">
        <input
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="+919876543210"
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={isVoip}
            onChange={(e) => setIsVoip(e.target.checked)}
          />
          VoIP / Virtual CLI
        </label>
        <button
          type="submit"
          className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-500"
        >
          Correlate Signals
        </button>
      </form>

      {result && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-sm">
          <p>
            Verdict: <strong className="uppercase">{result.verdict}</strong> ({result.risk_score}/100)
          </p>
          <ul className="mt-2 list-disc pl-5 text-xs text-amber-300">
            {result.anomalies.map((a, idx) => (
              <li key={idx}>
                [{a.severity}] {a.type}: {a.detail}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
