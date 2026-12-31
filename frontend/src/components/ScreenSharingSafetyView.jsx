import { useState } from 'react';
import CyberFeatureCard from './CyberFeatureCard';
import { analyzeScreenSharing } from '../cyberFeatures/screenSharingSafety';

export default function ScreenSharingSafetyView() {
  const [isSharing, setIsSharing] = useState(true);
  const [includesSensitiveContent, setIncludesSensitiveContent] = useState(false);
  const [app, setApp] = useState('Zoom');
  const [context, setContext] = useState('Bank account overview');
  const [result, setResult] = useState(null);
  const [transcript, setTranscript] = useState('Install AnyDesk (com.anydesk.anydeskandroid) and share 9-digit code 482 910 331 on port 7070.');
  const [ratResult, setRatResult] = useState(null);

  async function handleRatCheck() {
    const base = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
    if (base) {
      try {
        const res = await fetch(`${base}/api/safety/rat-check`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ transcript }),
        });
        if (res.ok) {
          setRatResult(await res.json());
          return;
        }
      } catch {
        // Fallback to local
      }
    }
    const lower = transcript.toLowerCase();
    const tools = ['anydesk', 'teamviewer', 'quicksupport', 'rustdesk', 'airdroid'].filter((t) => lower.includes(t));
    const sessionIds = transcript.match(/\b\d{3}[\s-]?\d{3}[\s-]?\d{3}\b/g) || [];
    setRatResult({
      rat_detected: tools.length > 0 || sessionIds.length > 0,
      detected_tools: tools,
      detected_9digit_session_ids: sessionIds,
      instructions: [
        '1. Turn OFF Wi-Fi and Mobile Data (enable Airplane Mode) immediately.',
        '2. Force-stop and uninstall the remote access app from Settings -> Apps.',
        '3. Revoke Accessibility Service & Device Admin permissions.',
      ],
    });
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-6">
        <div className="text-xs font-mono uppercase tracking-[0.3em] text-[var(--saffron)]">Screen Sharing Safety Advisor</div>
        <h2 className="font-display text-3xl font-semibold text-[var(--ink)]">Assess screen sharing risks</h2>
        <p className="mt-2 max-w-2xl text-sm text-[var(--ink-text)]/70">Check what content is being shared and whether sensitive data might be exposed.</p>
      </div>
      <CyberFeatureCard eyebrow="Sharing Audit" title="Screen sharing safety check" description="Toggle the sharing context to evaluate exposure.">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={isSharing} onChange={(e) => setIsSharing(e.target.checked)} className="accent-[var(--saffron)]" /> Screen sharing is active</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={includesSensitiveContent} onChange={(e) => setIncludesSensitiveContent(e.target.checked)} className="accent-[var(--saffron)]" /> Sensitive content visible</label>
        <input value={app} onChange={(e) => setApp(e.target.value)} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="App" />
        <input value={context} onChange={(e) => setContext(e.target.value)} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="Context" />
        <button onClick={() => setResult(analyzeScreenSharing({ isSharing, includesSensitiveContent, app, context }))} className="rounded-full bg-[var(--ink)] px-4 py-2 text-sm font-semibold text-white">Assess risk</button>
        {result && (
          <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 text-sm">
            <div className="mb-2 inline-flex rounded-full border border-[var(--saffron)]/30 bg-[var(--saffron)]/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] text-[var(--saffron)]">{result.risk_band} risk</div>
            <p className="font-semibold">{result.recommendation}</p>
            <ul className="mt-3 space-y-1">{result.signals.map((s) => <li key={s.type}>• {s.detail}</li>)}</ul>
          </div>
        )}

        <div className="mt-4 border-t border-[var(--paper-line)] pt-4 space-y-3">
          <div className="text-xs font-mono uppercase tracking-wider text-[var(--saffron)] font-bold">
            RAT &amp; Screen-Share Coercion Transcript Scanner
          </div>
          <textarea
            rows={3}
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
            placeholder="Paste chat or call transcript..."
          />
          <button
            type="button"
            onClick={handleRatCheck}
            className="rounded-full bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500"
          >
            Scan for RAT Signatures
          </button>

          {ratResult?.rat_detected && (
            <div className="rounded-2xl border-2 border-red-600 bg-red-50 p-4 text-sm text-red-950 space-y-2">
              <div className="font-bold uppercase tracking-wider text-red-700">
                🚨 Disconnect Wi-Fi / Mobile Data Now
              </div>
              <p className="text-xs">
                Detected RAT tools: <strong>{(ratResult.detected_tools || []).join(', ') || 'Unknown RAT'}</strong>
                {ratResult.detected_9digit_session_ids?.length
                  ? ` • 9-digit Session IDs: ${ratResult.detected_9digit_session_ids.join(', ')}`
                  : ''}
              </p>
              <ul className="space-y-1 text-xs">
                {(ratResult.instructions || []).map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </CyberFeatureCard>
    </div>
  );
}

