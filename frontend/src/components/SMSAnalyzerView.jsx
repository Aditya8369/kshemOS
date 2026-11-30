import { useState } from 'react';
import CyberFeatureCard from './CyberFeatureCard';
import { analyzeSMS } from '../cyberFeatures/smsAnalyzer';
import { verifySmsHeaderApi, unshortenUrlApi } from '../api';

const SAMPLE_PRESETS = [
  {
    label: 'Rogue 10-Digit SIM Smishing',
    header: '+91 98234 11223',
    message: 'Dear consumer, your electricity power will be disconnected tonight at 9:30 PM due to unpaid bill. Pay immediately at bit.ly/bses-bill-pay or call officer on 9823411223.',
    description: 'Commercial/utility threat sent via personal mobile SIM (Strict Regulation 14 violation).',
  },
  {
    label: 'DLT Header Spoof with Malicious URL',
    header: 'AD-SBIINB',
    message: 'Dear SBI Customer, your PAN card is expired. Update KYC immediately to prevent account suspension: https://bit.ly/sbi-pan-kyc',
    description: 'Registered SBI header, but content bypasses DLT template scrubbing with phishing redirect.',
  },
  {
    label: 'Unregistered Lookalike Header',
    header: 'SBI-ALRT',
    message: 'URGENT: SBI Security Alert! Unauthorized login detected from Russia. Verify identity immediately to unlock card at https://is.gd/hdfc-reward',
    description: 'Fake short header mimicking State Bank of India without DLT registration.',
  },
  {
    label: 'DLT-Compliant Authentic Transaction',
    header: 'AD-SBIINB',
    message: 'Dear SBI Customer, INR 4,500.00 debited from A/C XX4921 on 28-Nov-2026 via UPI/ATM. Avail Bal: INR 32,840.50. If not done by you, call 1800111109 or SMS BLOCK to 567676.',
    description: 'Fully compliant transactional SMS matching approved DLT Content Template DLT-SBI-TXN-01.',
  },
];

export default function SMSAnalyzerView() {
  const [activeTab, setActiveTab] = useState('trai-dlt'); // 'trai-dlt' | 'heuristic'
  const [sender, setSender] = useState('AD-SBIINB');
  const [message, setMessage] = useState(
    'Dear SBI Customer, your PAN card is expired. Update KYC immediately to prevent account suspension: https://bit.ly/sbi-pan-kyc'
  );
  const [loading, setLoading] = useState(false);
  const [dltResult, setDltResult] = useState(null);
  const [heuristicResult, setHeuristicResult] = useState(null);
  const [customUrlToUnshorten, setCustomUrlToUnshorten] = useState('');
  const [unshortenLoading, setUnshortenLoading] = useState(false);
  const [standaloneTrace, setStandaloneTrace] = useState(null);

  const applyPreset = (preset) => {
    setSender(preset.header);
    setMessage(preset.message);
    setDltResult(null);
    setHeuristicResult(null);
  };

  const handleVerifyDlt = async () => {
    setLoading(true);
    try {
      const res = await verifySmsHeaderApi({
        header: sender,
        message_body: message,
      });
      setDltResult(res);
      // Also run local heuristic for holistic view
      setHeuristicResult(analyzeSMS(sender, message));
    } catch (err) {
      console.error('DLT verification error:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleStandaloneUnshorten = async () => {
    if (!customUrlToUnshorten.trim()) return;
    setUnshortenLoading(true);
    try {
      const res = await unshortenUrlApi(customUrlToUnshorten.trim());
      setStandaloneTrace(res.trace);
    } catch (err) {
      console.error('URL unshorten error:', err);
    } finally {
      setUnshortenLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      {/* Header Banner */}
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
            TRAI TCCCPR (2018) Engine
          </span>
          <span className="rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-mono px-2 py-0.5 border border-emerald-300">
            DLT Blockchain Verified
          </span>
        </div>
        <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
          TRAI SMS Header & DLT Template Spoofing Verifier
        </h1>
        <p className="max-w-3xl text-xs sm:text-sm text-[var(--ink-text)]/70 leading-relaxed">
          Verify sender authenticity under Telecom Commercial Communications Customer Preference Regulations (TCCCPR, 2018).
          Detect rogue 10-digit SIM smishing, unauthorized header spoofing, DLT template content tampering, and trace shortened phishing URLs.
        </p>
      </div>

      {/* Mode Navigation Tabs */}
      <div className="flex border-b border-[var(--paper-line)] gap-4 text-sm font-semibold">
        <button
          onClick={() => setActiveTab('trai-dlt')}
          className={`pb-2.5 transition-colors border-b-2 ${
            activeTab === 'trai-dlt'
              ? 'border-[var(--ink)] text-[var(--ink)]'
              : 'border-transparent text-[var(--ink-text)]/60 hover:text-[var(--ink)]'
          }`}
        >
          TRAI Header & DLT Blockchain Audit
        </button>
        <button
          onClick={() => setActiveTab('heuristic')}
          className={`pb-2.5 transition-colors border-b-2 ${
            activeTab === 'heuristic'
              ? 'border-[var(--ink)] text-[var(--ink)]'
              : 'border-transparent text-[var(--ink-text)]/60 hover:text-[var(--ink)]'
          }`}
        >
          Heuristic Scam Keyword Screener
        </button>
        <button
          onClick={() => setActiveTab('unshortener')}
          className={`pb-2.5 transition-colors border-b-2 ${
            activeTab === 'unshortener'
              ? 'border-[var(--ink)] text-[var(--ink)]'
              : 'border-transparent text-[var(--ink-text)]/60 hover:text-[var(--ink)]'
          }`}
        >
          Phishing Link Unshortener
        </button>
      </div>

      {/* TAB 1: TRAI & DLT VERIFIER */}
      {activeTab === 'trai-dlt' && (
        <div className="space-y-6">
          {/* Quick Presets */}
          <div className="space-y-2">
            <span className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--ink-text)]/65">
              Simulate Real-World Scenarios
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {SAMPLE_PRESETS.map((p, idx) => (
                <button
                  key={idx}
                  onClick={() => applyPreset(p)}
                  className="text-left rounded-xl border border-[var(--paper-line)] bg-white p-3 hover:border-[var(--saffron)] transition-all shadow-sm group"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-[var(--ink)] group-hover:text-[var(--saffron)]">
                      {p.label}
                    </span>
                    <span className="text-[10px] font-mono bg-gray-100 text-gray-700 px-1.5 py-0.5 rounded">
                      {p.header}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--ink-text)]/70 line-clamp-1">
                    {p.description}
                  </p>
                </button>
              ))}
            </div>
          </div>

          <CyberFeatureCard
            eyebrow="TCCCPR Verification"
            title="Inspect SMS Sender & Content Integrity"
            description="Analyzes the 6-character TRAI sender format (Access Provider prefix + Circle code + Entity ID), cross-references DLT registered Principal Entities, and validates content scrubbing."
          >
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/70 mb-1">
                  Sender Header / Number (e.g. AD-SBIINB, VK-HDFCBK, or 10-digit mobile)
                </label>
                <input
                  value={sender}
                  onChange={(e) => setSender(e.target.value)}
                  className="w-full rounded-xl border border-[var(--paper-line)] p-3 text-sm font-mono font-semibold text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--saffron)]"
                  placeholder="AD-SBIINB"
                />
              </div>

              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-[var(--ink-text)]/70 mb-1">
                  SMS Message Body
                </label>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="min-h-24 w-full rounded-xl border border-[var(--paper-line)] p-3 text-sm text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] leading-relaxed"
                  placeholder="Enter full SMS message content..."
                />
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  onClick={handleVerifyDlt}
                  disabled={loading}
                  className="rounded-full bg-[var(--ink)] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[var(--ink)]/90 transition shadow-sm disabled:opacity-50 flex items-center gap-2"
                >
                  {loading ? (
                    <>
                      <span className="inline-block animate-spin">⟳</span> Verifying against TRAI DLT...
                    </>
                  ) : (
                    <>Audit SMS with TRAI DLT</>
                  )}
                </button>
                <span className="text-xs text-[var(--ink-text)]/60 font-mono">
                  Standard format: [Carrier Code][Circle Code]-[Entity 6 Chars]
                </span>
              </div>
            </div>

            {/* VERIFICATION RESULTS SECTION */}
            {dltResult && (
              <section
                className="mt-6 space-y-6 rounded-2xl border-2 border-[var(--paper-line)] bg-[var(--paper)] p-4 sm:p-6"
                aria-labelledby="dlt-result-heading"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--paper-line)] pb-4">
                  <div>
                    <div className="text-xs font-mono font-semibold uppercase tracking-[0.2em] text-[var(--saffron)]">
                      TRAI TCCCPR (2018) Audit Report
                    </div>
                    <h4 id="dlt-result-heading" className="font-display text-xl font-bold text-[var(--ink)]">
                      {dltResult.classification.replace(/_/g, ' ')}
                    </h4>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-3 py-1 text-xs font-bold font-mono rounded-full border ${
                        dltResult.risk_level === 'CRITICAL'
                          ? 'bg-red-100 text-red-800 border-red-300'
                          : dltResult.risk_level === 'HIGH'
                          ? 'bg-amber-100 text-amber-800 border-amber-300'
                          : 'bg-emerald-100 text-emerald-800 border-emerald-300'
                      }`}
                    >
                      {dltResult.risk_level} RISK (Score: {dltResult.risk_score}/100)
                    </span>
                  </div>
                </div>

                {/* Statutory Violation Callout */}
                <div
                  className={`rounded-xl p-4 border-l-4 ${
                    dltResult.tcccpr_2018_violation
                      ? 'border-red-600 bg-red-50 text-red-900'
                      : 'border-emerald-600 bg-emerald-50 text-emerald-900'
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <span className="text-lg font-bold">
                      {dltResult.tcccpr_2018_violation ? '⚠️' : '✓'}
                    </span>
                    <div>
                      <div className="text-xs font-mono uppercase tracking-wider font-semibold">
                        Statutory Reference
                      </div>
                      <p className="mt-0.5 text-sm font-semibold">{dltResult.tcccpr_statutory_reference}</p>
                      <p className="mt-1 text-xs opacity-90">{dltResult.advisory_recommendation}</p>
                    </div>
                  </div>
                </div>

                {/* 3-Column Technical Breakdown */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {/* Column 1: Header Breakdown */}
                  <div className="rounded-xl border border-[var(--paper-line)] bg-white p-4 space-y-2">
                    <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-text)]/65">
                      Header Parsing
                    </div>
                    <div className="text-base font-bold font-mono text-[var(--ink)]">
                      {dltResult.header_raw}
                    </div>
                    <div className="text-xs space-y-1 text-[var(--ink-text)]/80">
                      <div>
                        <span className="font-semibold">Access Provider:</span>{' '}
                        {dltResult.access_provider_name || 'N/A (Personal SIM)'}
                      </div>
                      <div>
                        <span className="font-semibold">Circle Area:</span>{' '}
                        {dltResult.circle_name || 'N/A'}
                      </div>
                      <div>
                        <span className="font-semibold">Format Valid:</span>{' '}
                        <span
                          className={`font-mono font-bold ${
                            dltResult.header_format_valid ? 'text-emerald-700' : 'text-red-700'
                          }`}
                        >
                          {dltResult.header_format_valid ? 'YES' : 'NO (Violates standard)'}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Column 2: DLT Blockchain Whitelist */}
                  <div className="rounded-xl border border-[var(--paper-line)] bg-white p-4 space-y-2">
                    <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-text)]/65">
                      DLT Principal Entity
                    </div>
                    <div className="text-base font-bold text-[var(--ink)] truncate">
                      {dltResult.principal_entity_name || 'Unregistered / Unknown Entity'}
                    </div>
                    <div className="text-xs space-y-1 text-[var(--ink-text)]/80">
                      <div>
                        <span className="font-semibold">DLT Registration:</span>{' '}
                        <span
                          className={`font-semibold ${
                            dltResult.dlt_registered ? 'text-emerald-700' : 'text-red-700'
                          }`}
                        >
                          {dltResult.dlt_registered ? 'Verified Registered PE' : 'NOT Registered'}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold">PE ID:</span>{' '}
                        <span className="font-mono text-[11px]">
                          {dltResult.principal_entity_id || 'NONE'}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold">Header Token:</span>{' '}
                        <span className="font-mono">{dltResult.entity_header || 'NONE'}</span>
                      </div>
                    </div>
                  </div>

                  {/* Column 3: Template Content Scrubber */}
                  <div className="rounded-xl border border-[var(--paper-line)] bg-white p-4 space-y-2">
                    <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-text)]/65">
                      DLT Template Scrubbing
                    </div>
                    <div className="text-base font-bold text-[var(--ink)]">
                      {dltResult.dlt_template_result.template_matched ? (
                        <span className="text-emerald-700">Template Match OK</span>
                      ) : (
                        <span className="text-red-700">Scrubber Mismatch</span>
                      )}
                    </div>
                    <div className="text-xs space-y-1 text-[var(--ink-text)]/80">
                      <div>
                        <span className="font-semibold">Template ID:</span>{' '}
                        <span className="font-mono">
                          {dltResult.dlt_template_result.template_id || 'NO_REGISTERED_TEMPLATE'}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold">Category:</span>{' '}
                        <span>{dltResult.dlt_template_result.template_category || 'SUSPICIOUS'}</span>
                      </div>
                      {dltResult.dlt_template_result.tampering_reason && (
                        <div className="text-red-700 text-[11px] leading-tight font-medium">
                          {dltResult.dlt_template_result.tampering_reason}
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                {/* Unshortened URLs Section */}
                {dltResult.unshortened_urls && dltResult.unshortened_urls.length > 0 && (
                  <div className="rounded-xl border border-red-200 bg-red-50/50 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="text-xs font-mono font-bold uppercase tracking-wider text-red-900 flex items-center gap-2">
                        <span>🔗</span> Phishing Link Unshortener Redirect Chain
                      </div>
                      <span className="text-xs font-mono text-red-700">
                        {dltResult.unshortened_urls.length} link(s) inspected
                      </span>
                    </div>

                    {dltResult.unshortened_urls.map((trace, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-red-200 bg-white p-3 space-y-2.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-gray-600 bg-gray-100 px-2 py-0.5 rounded">
                            Original: {trace.original_short_url}
                          </span>
                          <span
                            className={`font-mono font-bold px-2 py-0.5 rounded ${
                              trace.is_threat_domain
                                ? 'bg-red-100 text-red-800'
                                : trace.is_legitimate_bank_domain
                                ? 'bg-emerald-100 text-emerald-800'
                                : 'bg-gray-100 text-gray-800'
                            }`}
                          >
                            {trace.is_threat_domain
                              ? '🚨 Rogue Threat Domain'
                              : trace.is_legitimate_bank_domain
                              ? '✓ Official Bank Domain'
                              : 'Unclassified Domain'}
                          </span>
                        </div>

                        {/* Redirect Chain Visualization */}
                        <div className="space-y-1">
                          <div className="text-[11px] font-mono text-gray-500 font-semibold">
                            HTTP Redirect Trail ({trace.redirect_count} hops):
                          </div>
                          {trace.redirect_chain.map((hop) => (
                            <div
                              key={hop.hop_number}
                              className="flex items-center gap-2 font-mono text-[11px] text-gray-700 pl-2"
                            >
                              <span className="text-red-500 font-bold">↳ Hop {hop.hop_number}:</span>
                              <span className="truncate max-w-xs">{hop.url}</span>
                              <span className="text-gray-400">[{hop.status_code || 301}]</span>
                              <span>→</span>
                              <span className="font-semibold truncate max-w-xs">{hop.destination}</span>
                            </div>
                          ))}
                        </div>

                        <div className="pt-1 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <div>
                            <span className="font-semibold text-gray-600">Final Resolved Domain:</span>{' '}
                            <span className="font-mono font-bold text-red-700">{trace.final_domain}</span>
                          </div>
                          {trace.final_ip && (
                            <div>
                              <span className="font-semibold text-gray-600">Server IP:</span>{' '}
                              <span className="font-mono">{trace.final_ip}</span>
                            </div>
                          )}
                        </div>

                        {trace.threat_summary && (
                          <div className="text-[11px] text-red-800 font-medium">
                            {trace.threat_summary}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {/* Mitigation & Self-Defense Actions */}
                {dltResult.mitigation_actions && dltResult.mitigation_actions.length > 0 && (
                  <div className="rounded-xl border border-[var(--paper-line)] bg-white p-4 space-y-2">
                    <div className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--ink)]">
                      Statutory Defense & Law Enforcement Mitigation Actions
                    </div>
                    <ul className="space-y-1.5 text-xs text-[var(--ink-text)]">
                      {dltResult.mitigation_actions.map((act, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="font-bold text-[var(--saffron)]">•</span>
                          <span>{act}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            )}
          </CyberFeatureCard>
        </div>
      )}

      {/* TAB 2: HEURISTIC KEYWORD SCREENER (ORIGINAL FEATURE ELEVATED) */}
      {activeTab === 'heuristic' && (
        <CyberFeatureCard
          eyebrow="Heuristic Screener"
          title="Classic Keyword & Pressure Tactics Analysis"
          description="Local rule-based screening for urgency, financial keywords, lottery traps, and legal arrest threats."
        >
          <div className="space-y-4">
            <input
              value={sender}
              onChange={(e) => setSender(e.target.value)}
              className="w-full rounded-xl border border-[var(--paper-line)] p-3 text-sm"
              placeholder="Sender Header or Number"
            />
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              className="min-h-28 w-full rounded-xl border border-[var(--paper-line)] p-3 text-sm"
              placeholder="SMS text..."
            />
            <button
              onClick={() => setHeuristicResult(analyzeSMS(sender, message))}
              className="rounded-full bg-[var(--ink)] px-5 py-2 text-sm font-semibold text-white"
            >
              Analyze Keywords & Urgency
            </button>

            {heuristicResult && (
              <section className="space-y-4 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 sm:p-5 mt-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-lg border border-[var(--paper-line)] bg-white p-3">
                    <div className="text-xs font-mono uppercase text-[var(--ink-text)]/65">Heuristic Risk</div>
                    <div className="mt-1 text-xl font-bold text-[var(--ink)]">
                      {heuristicResult.risk_band} ({heuristicResult.risk_score}/100)
                    </div>
                  </div>
                  <div className="rounded-lg border border-[var(--paper-line)] bg-white p-3">
                    <div className="text-xs font-mono uppercase text-[var(--ink-text)]/65">Recommendation</div>
                    <div className="mt-1 text-xs font-semibold text-[var(--ink)]">
                      {heuristicResult.recommendation}
                    </div>
                  </div>
                </div>

                {heuristicResult.signals.length > 0 && (
                  <div className="rounded-lg border border-[var(--paper-line)] bg-white p-3">
                    <h5 className="text-xs font-mono font-bold uppercase text-[var(--ink)] mb-2">Detected Signals</h5>
                    <ul className="space-y-1 text-xs text-[var(--ink-text)]">
                      {heuristicResult.signals.map((sig, i) => (
                        <li key={i} className="flex gap-2">
                          <span className="font-bold">•</span>
                          <span>{sig.detail}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            )}
          </div>
        </CyberFeatureCard>
      )}

      {/* TAB 3: STANDALONE URL UNSHORTENER */}
      {activeTab === 'unshortener' && (
        <CyberFeatureCard
          eyebrow="Phishing Investigation"
          title="Safe HTTP Redirect Unshortener"
          description="Resolve shortened URLs (bit.ly, tinyurl, is.gd, t.co, etc.) recursively to reveal final destination domains, server IPs, and intermediate HTTP redirect hops without loading malicious browser scripts."
        >
          <div className="space-y-4">
            <div className="flex gap-2">
              <input
                value={customUrlToUnshorten}
                onChange={(e) => setCustomUrlToUnshorten(e.target.value)}
                className="flex-1 rounded-xl border border-[var(--paper-line)] p-3 text-sm font-mono text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--saffron)]"
                placeholder="https://bit.ly/sbi-pan-kyc"
              />
              <button
                onClick={handleStandaloneUnshorten}
                disabled={unshortenLoading}
                className="rounded-xl bg-[var(--ink)] px-5 py-3 text-sm font-semibold text-white disabled:opacity-50"
              >
                {unshortenLoading ? 'Resolving...' : 'Unshorten Link'}
              </button>
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <span className="text-gray-500 self-center">Try test link:</span>
              {['https://bit.ly/sbi-pan-kyc', 'https://tinyurl.com/bses-bill-pay', 'https://is.gd/hdfc-reward'].map((sample) => (
                <button
                  key={sample}
                  onClick={() => setCustomUrlToUnshorten(sample)}
                  className="rounded-lg bg-gray-100 hover:bg-gray-200 px-2 py-1 font-mono text-gray-700"
                >
                  {sample}
                </button>
              ))}
            </div>

            {standaloneTrace && (
              <div className="rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 space-y-3 mt-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono font-bold uppercase text-[var(--ink)]">
                    Resolved Redirect Trail
                  </span>
                  <span
                    className={`text-xs font-mono font-bold px-2 py-0.5 rounded ${
                      standaloneTrace.is_threat_domain
                        ? 'bg-red-100 text-red-800'
                        : standaloneTrace.is_legitimate_bank_domain
                        ? 'bg-emerald-100 text-emerald-800'
                        : 'bg-gray-100 text-gray-800'
                    }`}
                  >
                    {standaloneTrace.is_threat_domain
                      ? '⚠️ High-Risk Smishing Domain'
                      : standaloneTrace.is_legitimate_bank_domain
                      ? '✓ Authentic Bank Portal'
                      : 'Unknown Destination'}
                  </span>
                </div>

                <div className="rounded-lg bg-white p-3 border border-[var(--paper-line)] space-y-2 text-xs">
                  <div>
                    <span className="font-semibold text-gray-600">Final Destination URL:</span>{' '}
                    <span className="font-mono text-red-700 break-all">{standaloneTrace.final_destination_url}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-gray-600">Final Domain:</span>{' '}
                    <span className="font-mono font-bold">{standaloneTrace.final_domain}</span>
                  </div>
                  {standaloneTrace.final_ip && (
                    <div>
                      <span className="font-semibold text-gray-600">Host IP:</span>{' '}
                      <span className="font-mono">{standaloneTrace.final_ip}</span>
                    </div>
                  )}

                  {standaloneTrace.redirect_chain.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-gray-100 space-y-1">
                      <div className="font-semibold text-[11px] text-gray-500 font-mono">
                        Intermediate Redirect Hops:
                      </div>
                      {standaloneTrace.redirect_chain.map((h) => (
                        <div key={h.hop_number} className="font-mono text-[11px] text-gray-700">
                          Hop {h.hop_number}: {h.url} [{h.status_code || 301}] → {h.destination}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </CyberFeatureCard>
      )}
    </div>
  );
}
