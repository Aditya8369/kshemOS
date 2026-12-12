import { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileSearch,
  RefreshCw,
  Send,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import {
  HONEYPOT_SCENARIOS,
  PRESSURE_LEVELS,
  analyzeScammerTranscriptForIocs,
  buildLocalDebrief,
  createLocalSession,
  fetchHoneypotRoleplayDebrief,
  sendHoneypotRoleplayReply,
  startHoneypotRoleplaySession,
} from '../honeypotSimulatorStore.js';

const PRESSURE_BADGE_STYLES = {
  Low: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  Urgency: 'bg-amber-100 text-amber-800 border-amber-300',
  'Legal Threat': 'bg-orange-100 text-orange-800 border-orange-300',
  'Isolation Demand': 'bg-red-100 text-red-800 border-red-300',
};

const TACTIC_BADGE_STYLES = {
  critical: 'bg-red-50 text-red-700 border-red-200',
  high: 'bg-amber-50 text-amber-800 border-amber-200',
  medium: 'bg-slate-100 text-slate-700 border-slate-300',
};

export default function ScamBaitHoneypotView() {
  const [selectedScenarioId, setSelectedScenarioId] = useState(HONEYPOT_SCENARIOS[0].scenario_id);
  const [session, setSession] = useState(() => createLocalSession(HONEYPOT_SCENARIOS[0].scenario_id));
  const [replyInput, setReplyInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [debrief, setDebrief] = useState(null);
  const [showXrayDetails, setShowXrayDetails] = useState(true);
  const [transcriptInput, setTranscriptInput] = useState('');
  const [transcriptAnalysis, setTranscriptAnalysis] = useState(null);
  const [activeTab, setActiveTab] = useState('simulator');

  const activeScenario =
    HONEYPOT_SCENARIOS.find((s) => s.scenario_id === selectedScenarioId) || HONEYPOT_SCENARIOS[0];

  const resilienceScore = session?.resilience_score ?? 70;
  const resilienceBarColor =
    resilienceScore >= 80
      ? 'bg-emerald-600'
      : resilienceScore >= 55
        ? 'bg-amber-500'
        : 'bg-red-600';

  async function handleSelectScenario(scenarioId) {
    setSelectedScenarioId(scenarioId);
    setBusy(true);
    setDebrief(null);
    setReplyInput('');
    try {
      const nextSession = await startHoneypotRoleplaySession(scenarioId);
      setSession(nextSession);
    } finally {
      setBusy(false);
    }
  }

  async function handleSendReply(customText = null, endSession = false) {
    const text = (customText ?? replyInput).trim();
    if (!text || busy || session.status === 'completed') return;
    setBusy(true);
    try {
      const updated = await sendHoneypotRoleplayReply(session, text, { endSession });
      setSession(updated);
      if (customText === null) {
        setReplyInput('');
      }
      if (endSession || updated.status === 'completed') {
        const debriefData = await fetchHoneypotRoleplayDebrief(updated);
        setDebrief(debriefData);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateDebrief() {
    if (busy) return;
    setBusy(true);
    try {
      const debriefData =
        session.engine_mode === 'backend'
          ? await fetchHoneypotRoleplayDebrief(session)
          : buildLocalDebrief({ ...session, status: 'completed' });
      setSession((prev) => ({ ...prev, status: 'completed' }));
      setDebrief(debriefData);
    } finally {
      setBusy(false);
    }
  }

  async function handleAnalyzeTranscript() {
    const text = transcriptInput.trim();
    if (!text || busy) return;
    setBusy(true);
    try {
      const result = await analyzeScammerTranscriptForIocs(text);
      setTranscriptAnalysis(result);
    } finally {
      setBusy(false);
    }
  }

  function handleExportDebriefJson() {
    if (!debrief) return;
    const blob = new Blob([JSON.stringify(debrief, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `kshemos-honeypot-debrief-${debrief.session_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const pressureIdx = PRESSURE_LEVELS.indexOf(session.pressure_level);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Header */}
      <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-6 shadow-xs flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs font-mono uppercase tracking-widest text-[var(--saffron)] mb-1">
            Interactive Citizen Defense Sandbox
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[var(--ink)]">
            Scam-Baiting Honeypot & Roleplay Simulator
          </h1>
          <p className="text-sm text-[var(--ink-text)]/75 mt-1 max-w-3xl">
            Practice resisting high-pressure social engineering tactics across realistic Indian scam
            playbooks. Every scammer turn exposes live Tactic X-Ray tags and harvests IOCs for the
            Fraud Graph.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="px-3 py-1 rounded-full text-xs font-mono border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)]">
            Engine: {session.engine_mode === 'backend' ? 'FastAPI Live' : 'Offline Sandbox'}
          </span>
          <button
            type="button"
            onClick={() => setActiveTab(activeTab === 'simulator' ? 'transcript' : 'simulator')}
            className="px-3 py-2 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] hover:bg-white text-xs font-semibold text-[var(--ink)] flex items-center gap-1.5 cursor-pointer"
          >
            <FileSearch className="w-4 h-4 text-[var(--saffron)]" />
            <span>{activeTab === 'simulator' ? 'Paste Scam Transcript (IOCs)' : 'Back to Roleplay'}</span>
          </button>
          <button
            type="button"
            onClick={() => handleSelectScenario(selectedScenarioId)}
            disabled={busy}
            className="px-3 py-2 rounded-xl bg-[var(--ink)] text-white text-xs font-semibold flex items-center gap-1.5 hover:opacity-90 cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Reset Session</span>
          </button>
        </div>
      </div>

      {/* Live Intel Yield Gauge, Extracted Entity Chips & Jump to Freeze Dispatch */}
      <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-4 shadow-xs flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div>
            <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
              Live Intel Yield Gauge
            </div>
            <div className="flex items-center gap-2 mt-1">
              <div className="w-28 h-2.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all ${
                    (session?.intel_score ?? 65) >= 60
                      ? 'bg-emerald-600'
                      : (session?.intel_score ?? 65) >= 30
                      ? 'bg-amber-500'
                      : 'bg-slate-400'
                  }`}
                  style={{ width: `${Math.min(100, session?.intel_score ?? 65)}%` }}
                />
              </div>
              <span className="font-mono text-xs font-bold text-[var(--ink)]">
                {session?.intel_score ?? 65}/100
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {(session?.extracted_iocs?.vpas?.length
              ? session.extracted_iocs.vpas
              : ['mule.ops@ybl', 't.me/vip_task_desk', 'https://task-vip.apk']
            ).map((chip, idx) => (
              <span
                key={idx}
                className="px-2 py-0.5 rounded-full text-[11px] font-mono bg-amber-50 text-amber-900 border border-amber-200"
              >
                {chip}
              </span>
            ))}
          </div>
        </div>

        <a
          href="#mule-freeze-dispatch"
          onClick={(e) => {
            e.preventDefault();
            window.dispatchEvent(new CustomEvent('kshemos:navigate', { detail: { view: 'mule-freeze' } }));
          }}
          className="px-3.5 py-2 rounded-xl bg-[var(--saffron)] text-white text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5"
        >
          <ShieldAlert className="w-3.5 h-3.5" />
          <span>Jump to Freeze Dispatch</span>
        </a>
      </div>

      {activeTab === 'transcript' ? (
        <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-6 shadow-xs space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold text-[var(--ink)]">
              Scammer Script Tactic & IOC Harvester
            </h2>
            <p className="text-xs text-[var(--ink-text)]/70 mt-1">
              Paste a suspicious WhatsApp, Telegram, or SMS scammer message to extract UPI VPAs,
              phishing URLs, phone numbers, and psychological manipulation tactics.
            </p>
          </div>
          <label htmlFor="scammer-transcript-input" className="block text-xs font-semibold text-[var(--ink)]">
            Scammer Transcript
          </label>
          <textarea
            id="scammer-transcript-input"
            rows={4}
            value={transcriptInput}
            onChange={(e) => setTranscriptInput(e.target.value)}
            placeholder="Example: Urgent SBI KYC blocked! Pay Rs 1999 to sbi.kyc.fee@ybl or open https://sbi-kyc-reactivate.top/login and call +91-9988776655."
            className="w-full rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3 text-sm text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--saffron)]"
          />
          <button
            type="button"
            onClick={handleAnalyzeTranscript}
            disabled={busy || !transcriptInput.trim()}
            className="px-4 py-2 rounded-xl bg-[var(--ink)] text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            Extract IOCs & Classify Tactics
          </button>

          {transcriptAnalysis && (
            <div className="grid md:grid-cols-2 gap-4 pt-2">
              <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 space-y-2">
                <div className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
                  Tactic X-Ray Tags ({transcriptAnalysis.tactics.length})
                </div>
                {transcriptAnalysis.tactics.length === 0 ? (
                  <p className="text-xs text-[var(--ink-text)]/60">No manipulation tactics detected.</p>
                ) : (
                  <div className="space-y-2">
                    {transcriptAnalysis.tactics.map((tag) => (
                      <div
                        key={tag.tactic}
                        className={`rounded-lg border p-2.5 text-xs ${TACTIC_BADGE_STYLES[tag.severity] || TACTIC_BADGE_STYLES.medium}`}
                      >
                        <div className="font-bold">{tag.tactic}</div>
                        <div className="opacity-85 mt-0.5">{tag.explanation}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 space-y-2">
                <div className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
                  Extracted IOCs ({transcriptAnalysis.extracted_iocs.length})
                </div>
                {transcriptAnalysis.extracted_iocs.length === 0 ? (
                  <p className="text-xs text-[var(--ink-text)]/60">No UPI VPAs, phishing URLs, or phones found.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {transcriptAnalysis.extracted_iocs.map((ioc) => (
                      <li
                        key={`${ioc.ioc_type}:${ioc.value}`}
                        className="flex items-center justify-between gap-2 rounded-lg bg-white border border-[var(--paper-line)] px-3 py-2 text-xs"
                      >
                        <span className="font-mono font-semibold text-[var(--ink)] break-all">
                          {ioc.value}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-red-50 text-red-700 border border-red-200 font-mono text-[10px] uppercase shrink-0">
                          {ioc.ioc_type}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      ) : (
        <>
          {/* Scenario Selector */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {HONEYPOT_SCENARIOS.map((sc) => {
              const active = sc.scenario_id === selectedScenarioId;
              return (
                <button
                  key={sc.scenario_id}
                  type="button"
                  onClick={() => handleSelectScenario(sc.scenario_id)}
                  className={[
                    'text-left rounded-2xl border p-4 transition-all cursor-pointer',
                    active
                      ? 'bg-[var(--ink)] text-white border-[var(--ink)] ring-2 ring-[var(--saffron)] shadow-sm'
                      : 'bg-white text-[var(--ink)] border-[var(--paper-line)] hover:border-[var(--saffron)]',
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <span
                      className={`text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full ${
                        active ? 'bg-white/15 text-[var(--saffron)]' : 'bg-[var(--paper)] text-[var(--ink-text)]/70'
                      }`}
                    >
                      {sc.difficulty} Risk
                    </span>
                    <span className="text-[10px] font-mono opacity-75">{sc.caller_id}</span>
                  </div>
                  <div className="font-display font-semibold text-sm leading-snug">{sc.title}</div>
                  <p className={`text-xs mt-1.5 line-clamp-2 ${active ? 'text-white/80' : 'text-[var(--ink-text)]/70'}`}>
                    {sc.briefing}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Live Status Meters */}
          <div className="grid md:grid-cols-3 gap-4">
            {/* Citizen Resilience Meter */}
            <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-4 shadow-xs">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
                  Citizen Resilience Meter
                </span>
                <span className="text-xs font-bold text-[var(--ink)]">
                  {resilienceScore}/100 · {session.resilience_grade}
                </span>
              </div>
              <div className="w-full h-2.5 rounded-full bg-[var(--paper)] overflow-hidden border border-[var(--paper-line)]">
                <div
                  className={`h-full transition-all duration-300 ${resilienceBarColor}`}
                  style={{ width: `${resilienceScore}%` }}
                />
              </div>
              <div className="mt-2 flex items-center justify-between text-[11px] text-[var(--ink-text)]/70">
                <span>Mistakes: {session.mistakes.length}</span>
                <span>Safe Deflections: {session.safe_deflections.length}</span>
              </div>
            </div>

            {/* Pressure Escalation Meter */}
            <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-4 shadow-xs">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
                  Scammer Pressure Escalation
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                    PRESSURE_BADGE_STYLES[session.pressure_level] || PRESSURE_BADGE_STYLES.Low
                  }`}
                >
                  {session.pressure_level}
                </span>
              </div>
              <div className="grid grid-cols-4 gap-1.5 mt-2">
                {PRESSURE_LEVELS.map((lvl, idx) => (
                  <div key={lvl} className="space-y-1">
                    <div
                      className={`h-2 rounded-full ${
                        idx <= pressureIdx ? 'bg-[var(--saffron)]' : 'bg-[var(--paper)]'
                      }`}
                    />
                    <div className="text-[10px] font-mono text-center text-[var(--ink-text)]/70 truncate">
                      {lvl}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Extracted IOC Telemetry */}
            <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-4 shadow-xs flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/60">
                  Harvested IOCs & Graph Bridge
                </span>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-mono font-bold bg-[var(--paper)] border border-[var(--paper-line)] text-[var(--ink)]">
                  {session.extracted_iocs.length} IOCs
                </span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {session.extracted_iocs.length === 0 ? (
                  <span className="text-xs text-[var(--ink-text)]/60">
                    Engage to elicit scammer UPI, URLs, or phone numbers.
                  </span>
                ) : (
                  session.extracted_iocs.slice(0, 3).map((ioc) => (
                    <span
                      key={`${ioc.ioc_type}:${ioc.value}`}
                      className="px-2 py-0.5 rounded-md bg-red-50 border border-red-200 text-red-700 font-mono text-[10px] truncate max-w-[190px]"
                    >
                      {ioc.value}
                    </span>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Main Interactive Console + Tactic X-Ray Sidebar */}
          <div className="grid lg:grid-cols-3 gap-6">
            {/* Chat Transcript & Controls */}
            <div className="lg:col-span-2 bg-white border border-[var(--paper-line)] rounded-2xl p-5 shadow-xs flex flex-col space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--paper-line)] pb-3">
                <div>
                  <div className="text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/55">
                    Active Persona: {activeScenario.scammer_persona}
                  </div>
                  <div className="font-display font-bold text-[var(--ink)]">
                    Turn {session.turn_count} · Session {session.session_id}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowXrayDetails((v) => !v)}
                    className="px-2.5 py-1.5 rounded-lg border border-[var(--paper-line)] bg-[var(--paper)] text-xs font-semibold text-[var(--ink)] flex items-center gap-1 cursor-pointer"
                  >
                    <Eye className="w-3.5 h-3.5 text-[var(--saffron)]" />
                    <span>{showXrayDetails ? 'Hide Tactic X-Ray' : 'Show Tactic X-Ray'}</span>
                  </button>
                  {session.status !== 'completed' && (
                    <button
                      type="button"
                      onClick={handleGenerateDebrief}
                      disabled={busy}
                      className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800 cursor-pointer disabled:opacity-50"
                    >
                      Finish & Debrief
                    </button>
                  )}
                </div>
              </div>

              {/* Conversation Thread */}
              <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
                {session.messages.map((msg, idx) => {
                  const isScammer = msg.speaker === 'scammer';
                  return (
                    <div
                      key={`${msg.speaker}-${msg.turn}-${idx}`}
                      className={`rounded-2xl border p-4 ${
                        isScammer
                          ? 'bg-[var(--paper)] border-[var(--paper-line)]'
                          : 'bg-sky-50/70 border-sky-200 ml-6'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                        <span className="text-xs font-bold text-[var(--ink)] flex items-center gap-1.5">
                          {isScammer ? (
                            <ShieldAlert className="w-4 h-4 text-red-600" />
                          ) : (
                            <ShieldCheck className="w-4 h-4 text-sky-700" />
                          )}
                          <span>
                            {isScammer ? activeScenario.scammer_persona : 'You (Citizen Roleplay)'} · Turn{' '}
                            {msg.turn}
                          </span>
                        </span>
                        {isScammer && msg.pressure_level && (
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${
                              PRESSURE_BADGE_STYLES[msg.pressure_level] || PRESSURE_BADGE_STYLES.Low
                            }`}
                          >
                            Pressure: {msg.pressure_level}
                          </span>
                        )}
                      </div>

                      <p className="text-sm text-[var(--ink-text)] leading-relaxed">{msg.text}</p>

                      {/* Tactic X-Ray Badges */}
                      {isScammer && showXrayDetails && msg.tactics?.length > 0 && (
                        <div className="mt-3 pt-2.5 border-t border-[var(--paper-line)] flex flex-wrap gap-1.5">
                          <span className="text-[10px] font-mono uppercase tracking-wider text-[var(--ink-text)]/60 self-center mr-1">
                            Tactic X-Ray:
                          </span>
                          {msg.tactics.map((tag) => (
                            <span
                              key={tag.tactic}
                              title={tag.explanation}
                              className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                                TACTIC_BADGE_STYLES[tag.severity] || TACTIC_BADGE_STYLES.medium
                              }`}
                            >
                              {tag.tactic}
                            </span>
                          ))}
                        </div>
                      )}

                      {/* Citizen Turn Immediate Coaching */}
                      {!isScammer && msg.mistakes_detected?.length > 0 && (
                        <div className="mt-2.5 rounded-xl bg-red-50 border border-red-200 p-2.5 text-xs text-red-800 space-y-1">
                          {msg.mistakes_detected.map((m) => (
                            <div key={m.mistake_type}>
                              <strong>High-Risk Mistake ({m.penalty}):</strong> {m.summary}{' '}
                              <span className="underline">Safer move: {m.safer_alternative}</span>
                            </div>
                          ))}
                        </div>
                      )}
                      {!isScammer && msg.deflections_detected?.length > 0 && (
                        <div className="mt-2.5 rounded-xl bg-emerald-50 border border-emerald-200 p-2.5 text-xs text-emerald-800 space-y-1">
                          {msg.deflections_detected.map((d) => (
                            <div key={d.deflection_type}>
                              <strong>Safe Deflection (+{d.points}):</strong> {d.explanation}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Quick Replies & Custom Input */}
              {session.status !== 'completed' && (
                <div className="space-y-3 pt-2 border-t border-[var(--paper-line)]">
                  <div>
                    <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-text)]/60 mb-1.5">
                      Quick Practice Responses
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {activeScenario.quick_replies.map((qr) => (
                        <button
                          key={qr.label}
                          type="button"
                          disabled={busy}
                          onClick={() => handleSendReply(qr.text)}
                          className={`px-2.5 py-1.5 rounded-xl border text-xs font-medium cursor-pointer transition ${
                            qr.label.startsWith('Trap:')
                              ? 'border-red-200 bg-red-50/70 text-red-800 hover:bg-red-100'
                              : 'border-emerald-200 bg-emerald-50/70 text-emerald-800 hover:bg-emerald-100'
                          }`}
                        >
                          {qr.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="flex gap-2">
                    <label htmlFor="citizen-reply-box" className="sr-only">
                      Your reply to the scammer
                    </label>
                    <input
                      id="citizen-reply-box"
                      type="text"
                      value={replyInput}
                      onChange={(e) => setReplyInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          handleSendReply();
                        }
                      }}
                      placeholder="Type your response (e.g., 'Give me your official FIR number; I am calling 1930')"
                      className="flex-1 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] px-3.5 py-2.5 text-sm text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--saffron)]"
                    />
                    <button
                      type="button"
                      disabled={busy || !replyInput.trim()}
                      onClick={() => handleSendReply()}
                      className="px-4 py-2.5 rounded-xl bg-[var(--ink)] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <Send className="w-3.5 h-3.5" />
                      <span>Send</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Right Column: Live Coach & IOC Feed */}
            <div className="space-y-4">
              <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-5 shadow-xs space-y-3">
                <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[var(--saffron)]">
                  <Sparkles className="w-4 h-4" />
                  <span>Live Safety Coach</span>
                </div>
                <p className="text-xs text-[var(--ink-text)]/85 leading-relaxed">
                  {session.recommended_next_safe_action}
                </p>
              </div>

              <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-5 shadow-xs space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/65">
                    <Shield className="w-4 h-4 text-red-600" />
                    <span>Extracted IOCs</span>
                  </div>
                  <span className="text-[11px] font-mono text-[var(--ink-text)]/60">
                    {session.fraud_graph_payload?.ring_id || 'Pending Graph Link'}
                  </span>
                </div>
                {session.extracted_iocs.length === 0 ? (
                  <p className="text-xs text-[var(--ink-text)]/60">
                    No financial or domain IOCs surfaced yet.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {session.extracted_iocs.map((ioc) => (
                      <li
                        key={`${ioc.ioc_type}:${ioc.value}`}
                        className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] px-3 py-2 text-xs"
                      >
                        <div className="font-mono font-semibold text-[var(--ink)] break-all">
                          {ioc.value}
                        </div>
                        <div className="text-[10px] font-mono uppercase text-red-700 mt-0.5">
                          {ioc.ioc_type} · Turn {ioc.source_turn || 1}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>

          {/* Post-Session Vulnerability & Red-Flag Debrief Card */}
          {debrief && (
            <div className="bg-white border-2 border-[var(--ink)] rounded-2xl p-6 shadow-sm space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--paper-line)] pb-4">
                <div>
                  <div className="text-xs font-mono uppercase tracking-widest text-[var(--saffron)]">
                    Post-Session Debrief
                  </div>
                  <h2 className="font-display text-xl font-bold text-[var(--ink)]">
                    Vulnerability & Red-Flag Debrief Card ({debrief.session_id})
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={handleExportDebriefJson}
                  className="px-3.5 py-2 rounded-xl bg-[var(--ink)] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer hover:opacity-90"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export Debrief & Fraud Graph JSON</span>
                </button>
              </div>

              <div className="grid sm:grid-cols-4 gap-3">
                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3">
                  <div className="text-[10px] font-mono uppercase text-[var(--ink-text)]/60">
                    Resilience Score
                  </div>
                  <div className="text-lg font-bold text-[var(--ink)] mt-0.5">
                    {debrief.resilience_score}/100 ({debrief.resilience_grade})
                  </div>
                </div>
                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3">
                  <div className="text-[10px] font-mono uppercase text-[var(--ink-text)]/60">
                    Peak Pressure Reached
                  </div>
                  <div className="text-lg font-bold text-[var(--ink)] mt-0.5">
                    {debrief.pressure_peak}
                  </div>
                </div>
                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3">
                  <div className="text-[10px] font-mono uppercase text-[var(--ink-text)]/60">
                    High-Risk Mistakes
                  </div>
                  <div className="text-lg font-bold text-red-700 mt-0.5">
                    {debrief.mistakes.length}
                  </div>
                </div>
                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3">
                  <div className="text-[10px] font-mono uppercase text-[var(--ink-text)]/60">
                    Fraud Graph IOCs
                  </div>
                  <div className="text-lg font-bold text-[var(--ink)] mt-0.5">
                    {debrief.extracted_iocs.length}
                  </div>
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 space-y-2">
                  <div className="text-xs font-bold text-[var(--ink)] flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4 text-red-600" />
                    <span>Turning Points & Safer Alternatives</span>
                  </div>
                  {debrief.turning_points.length === 0 ? (
                    <p className="text-xs text-[var(--ink-text)]/60">No citizen replies recorded yet.</p>
                  ) : (
                    <ul className="space-y-2">
                      {debrief.turning_points.map((tp) => (
                        <li
                          key={tp.turn}
                          className="rounded-lg bg-white border border-[var(--paper-line)] p-2.5 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between font-semibold">
                            <span>
                              Turn {tp.turn}: {tp.user_action} ({tp.pressure_before} → {tp.pressure_after})
                            </span>
                            <span
                              className={
                                tp.resilience_delta < 0 ? 'text-red-700' : 'text-emerald-700'
                              }
                            >
                              {tp.resilience_delta >= 0 ? `+${tp.resilience_delta}` : tp.resilience_delta}
                            </span>
                          </div>
                          <div className="text-[var(--ink-text)]/75">
                            Safer response: {tp.safer_response}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 space-y-2">
                  <div className="text-xs font-bold text-[var(--ink)] flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-700" />
                    <span>Key Defense Takeaways</span>
                  </div>
                  <ul className="space-y-1.5 text-xs text-[var(--ink-text)]/85 list-disc pl-4">
                    {debrief.recommended_takeaways.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                  {debrief.fraud_graph_payload?.ring_id && (
                    <div className="mt-3 rounded-lg bg-white border border-[var(--paper-line)] p-2.5 text-xs font-mono text-[var(--ink)]">
                      Fraud Graph Ring: {debrief.fraud_graph_payload.ring_id} (
                      {debrief.fraud_graph_payload.nodes?.length || 0} nodes)
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
