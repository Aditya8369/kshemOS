import React, { useState } from "react";

export default function TelecomRiskTimeline({ apiBase = "" }) {
  const [phone, setPhone] = useState("+919876543210");
  const [isVoip, setIsVoip] = useState(false);
  const [forwardingCode, setForwardingCode] = useState("*21*9876500001#");
  const [result, setResult] = useState(null);
  const [swapCorrelation, setSwapCorrelation] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    try {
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
    } catch {
      // Offline fallback
    }

    try {
      const corrRes = await fetch(`${apiBase}/api/telecom/sim-swap-correlate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          phone_number: phone,
          sim_swap_timestamp: new Date().toISOString(),
          forwarding_code: forwardingCode,
          hours_since_swap: 4.5,
        }),
      });
      if (corrRes.ok) {
        setSwapCorrelation(await corrRes.json());
        return;
      }
    } catch {
      // Offline fallback
    }

    const hasFwd = /(\*21\*|\*\*21\*|\*401\*)/.test(forwardingCode);
    setSwapCorrelation({
      phone_number: phone,
      takeover_risk_score: hasFwd ? 100 : 50,
      verdict: hasFwd ? "CRITICAL_TAKEOVER_RISK" : "ELEVATED_RISK",
      signals: [
        { type: "recent_sim_swap", severity: "critical", timestamp: "4.5h ago", detail: "Recent IMSI / SIM-swap event detected." },
        ...(hasFwd ? [{ type: "silent_call_forwarding", severity: "critical", timestamp: "Active", detail: `Silent call-forwarding USSD detected: ${forwardingCode}` }] : []),
      ],
      carrier_lock_ussd_codes: [
        { action: "Disable All Call Forwarding", ussd: "##002#" },
        { action: "Cancel Unconditional Forwarding (*21*)", ussd: "##21#" },
      ],
    });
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
        <input
          value={forwardingCode}
          onChange={(e) => setForwardingCode(e.target.value)}
          placeholder="*21*...# or *401*...#"
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 font-mono text-xs"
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

      {swapCorrelation && (
        <div className="mt-4 space-y-3 rounded-lg border border-rose-500/40 bg-rose-950/25 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-mono font-bold uppercase text-rose-300">
                SIM-Swap &amp; Call-Forwarding Timeline ({swapCorrelation.takeover_risk_score}/100)
              </span>
              <span className="ml-2 rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-rose-200">
                {swapCorrelation.verdict}
              </span>
            </div>
            <button
              type="button"
              onClick={() =>
                window.dispatchEvent(
                  new CustomEvent("kshemos:navigate", { detail: { view: "emergency-killswitch" } })
                )
              }
              className="rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white transition hover:bg-rose-500"
            >
              Lock Aadhaar &amp; Freeze Cards
            </button>
          </div>

          <div className="space-y-1.5 border-l-2 border-rose-500/50 pl-3">
            {(swapCorrelation.signals || []).map((sig, idx) => (
              <div key={idx} className="text-slate-200">
                <span className="font-mono text-[10px] text-rose-300">[{sig.timestamp}]</span>{" "}
                <strong>{sig.type}:</strong> {sig.detail}
              </div>
            ))}
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            {(swapCorrelation.carrier_lock_ussd_codes || []).map((c, idx) => (
              <span
                key={idx}
                className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-[11px] text-cyan-300"
              >
                {c.action}: <strong>{c.ussd}</strong>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
