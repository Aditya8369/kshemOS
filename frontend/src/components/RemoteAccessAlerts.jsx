import React, { useState } from "react";

export default function RemoteAccessAlerts({ apiBase = "" }) {
  const [activeUrl, setActiveUrl] = useState("https://onlinesbi.sbi/");
  const [screenShare, setScreenShare] = useState(true);
  const [toolName, setToolName] = useState("AnyDesk.exe");
  const [result, setResult] = useState(null);

  async function handleEvaluate(e) {
    e.preventDefault();
    const res = await fetch(`${apiBase}/api/remote-guard/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        active_url: activeUrl,
        screen_share_active: screenShare,
        detected_processes_or_downloads: toolName ? [toolName] : [],
      }),
    });
    if (res.ok) setResult(await res.json());
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">Screen-Share &amp; Remote-Access Guard</h2>
      <form onSubmit={handleEvaluate} className="mt-4 grid gap-3">
        <input
          value={activeUrl}
          onChange={(e) => setActiveUrl(e.target.value)}
          placeholder="Active Tab URL"
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          value={toolName}
          onChange={(e) => setToolName(e.target.value)}
          placeholder="Detected process / download (e.g. AnyDesk.exe)"
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={screenShare}
            onChange={(e) => setScreenShare(e.target.checked)}
          />
          Screen-share active
        </label>
        <button
          type="submit"
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-500"
        >
          Evaluate Remote Risk
        </button>
      </form>

      {result && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-sm">
          <p>
            Verdict: <strong className="uppercase">{result.verdict}</strong> ({result.risk_score}/100)
          </p>
          {result.panic_overlay_recommended && (
            <p className="mt-1 text-rose-400 font-semibold">
              PANIC OVERLAY RECOMMENDED: Terminate screen-share and remote-access immediately.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
