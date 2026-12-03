import React, { useState } from "react";

export default function DomainThreatScanner({ apiBase = "" }) {
  const [urlInput, setUrlInput] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleScan(e) {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${apiBase}/api/domain-intel/scan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url_or_domain: urlInput.trim() }),
      });
      if (!res.ok) throw new Error(`Scan failed (${res.status})`);
      setResult(await res.json());
    } catch (err) {
      setError(err.message || "Unable to scan domain");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">Phishing &amp; Lookalike Domain Scanner</h2>
      <p className="mt-1 text-sm text-slate-400">
        Detect typo-squatting, homoglyphs, and punycode impersonating banking or government portals.
      </p>

      <form onSubmit={handleScan} className="mt-4 flex gap-2">
        <input
          type="text"
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          placeholder="e.g. https://sb1-kyc-update.xyz"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white"
        />
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {loading ? "Scanning..." : "Scan Domain"}
        </button>
      </form>

      {error && <p className="mt-3 text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-sm">
          <div className="flex items-center justify-between">
            <span className="font-mono text-slate-200">{result.normalized_host}</span>
            <span className="rounded bg-slate-700 px-2 py-0.5 text-xs uppercase tracking-wide">
              {result.verdict} ({result.risk_score}/100)
            </span>
          </div>
          {result.matched_domain && (
            <p className="mt-2 text-slate-300">
              Closest Official Domain: <strong>{result.matched_domain}</strong> (
              {Math.round(result.similarity * 100)}% similarity)
            </p>
          )}
          {result.techniques?.length > 0 && (
            <p className="mt-1 text-amber-300">
              Signals: {result.techniques.join(", ")}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
