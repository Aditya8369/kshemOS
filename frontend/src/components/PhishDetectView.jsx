import { useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileText,
  Info,
  Loader2,
  Lock,
  Mail,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import CyberFeatureCard from './CyberFeatureCard';
import {
  analyzeEmail,
  analyzeEmlFileApi,
  formatForensicReportText,
} from '../cyberFeatures/phishDetect';

const TOKEN_STORAGE_KEY = 'kshemos_auth_token';

export default function PhishDetectView() {
  const [from, setFrom] = useState('Security Team <support@outlook.com>');
  const [subject, setSubject] = useState('Urgent: Account Suspended');
  const [body, setBody] = useState(
    'Your account will be closed unless you confirm your identity immediately. Click the link below to verify your account.'
  );
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  // Raw .eml Forensics state
  const [emlFile, setEmlFile] = useState(null);
  const [preserveInVault, setPreserveInVault] = useState(false);
  const [emlLoading, setEmlLoading] = useState(false);
  const [emlError, setEmlError] = useState('');
  const [forensicReport, setForensicReport] = useState(null);

  const authToken =
    typeof window !== 'undefined' && window.localStorage
      ? window.localStorage.getItem(TOKEN_STORAGE_KEY) || ''
      : '';

  const parseSender = (value) => {
    const match = value.match(/(.*)<(.+)>/);
    if (!match) return { name: value.trim(), email: value.trim() };
    return { name: match[1].trim(), email: match[2].trim() };
  };

  const analyze = () => {
    setLoading(true);
    setTimeout(() => {
      const sender = parseSender(from);
      setResult(analyzeEmail(sender, subject, body, ''));
      setLoading(false);
    }, 300);
  };

  async function handleEmlAnalyze(e) {
    e.preventDefault();
    setEmlError('');
    if (!emlFile) {
      setEmlError('Please select a .eml email file to investigate.');
      return;
    }
    setEmlLoading(true);
    try {
      const data = await analyzeEmlFileApi(emlFile, {
        preserveInVault,
        token: authToken,
      });
      setForensicReport(data);
    } catch (err) {
      setEmlError(err.message || 'Failed to analyze .eml file.');
    } finally {
      setEmlLoading(false);
    }
  }

  function handleDownloadForensicReport() {
    if (!forensicReport || typeof window === 'undefined') return;
    const text = formatForensicReportText(forensicReport);
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${forensicReport.filename || 'email'}-forensic-report.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      <div className="space-y-2">
        <div className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
          PhishDetect • Email Forensics
        </div>
        <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
          Email Forensics &amp; Sender Identity Investigation
        </h1>
        <p className="max-w-2xl text-xs sm:text-sm text-[var(--ink-text)]/70 leading-relaxed">
          Inspect raw <code>.eml</code> email files for Received header chains, SPF/DKIM/DMARC outcomes,
          sender impersonation, and extracted IOCs, or run a quick text check below.
        </p>
      </div>

      {/* Raw .eml Forensic Upload */}
      <CyberFeatureCard
        eyebrow="Raw .eml Forensics"
        title="Upload a .eml email file for forensic investigation"
        description="Safely parses headers, routing hops, authentication results, and IOCs without executing scripts or opening links."
      >
        <form onSubmit={handleEmlAnalyze} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label
              htmlFor="phish-eml-file"
              className="inline-flex cursor-pointer items-center gap-2 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/60 px-4 py-2.5 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)]"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              {emlFile ? emlFile.name : 'Choose .eml File (max 5 MB)'}
              <input
                id="phish-eml-file"
                type="file"
                accept=".eml"
                onChange={(e) => {
                  setEmlFile(e.target.files?.[0] || null);
                  setEmlError('');
                }}
                className="sr-only"
              />
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-[var(--ink)]">
              <input
                type="checkbox"
                checked={preserveInVault}
                onChange={(e) => setPreserveInVault(e.target.checked)}
                className="h-4 w-4 rounded"
              />
              Preserve .eml &amp; report in Digital Evidence Vault (requires connected account)
            </label>
          </div>

          {emlError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm text-red-900"
            >
              <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
              <span>{emlError}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={emlLoading}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--navy)] px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
          >
            {emlLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            {emlLoading ? 'Investigating...' : 'Run Email Forensics'}
          </button>
        </form>
      </CyberFeatureCard>

      {/* Forensic Report Output */}
      {forensicReport && (
        <div className="space-y-6">
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] bg-[var(--paper)] px-3 py-1 text-xs font-bold uppercase">
                  {forensicReport.risk_level === 'High Risk' ? (
                    <ShieldAlert className="h-3.5 w-3.5 text-red-700" aria-hidden="true" />
                  ) : (
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                  )}
                  {forensicReport.risk_level} ({forensicReport.risk_score}/100)
                </div>
                <h2 className="mt-2 font-display text-xl font-bold text-[var(--ink)]">
                  Forensic Investigation Report
                </h2>
                <p className="text-xs font-mono text-[var(--ink-text)]/65 break-all">
                  SHA-256: {forensicReport.sha256}
                </p>
              </div>
              <button
                type="button"
                onClick={handleDownloadForensicReport}
                className="inline-flex items-center gap-1.5 self-start rounded-full border border-[var(--paper-line)] px-4 py-2 text-xs font-semibold text-[var(--ink)]"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Export Report
              </button>
            </div>

            {forensicReport.vault_preservation?.preserved && (
              <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 flex items-center gap-2">
                <Lock className="h-4 w-4 shrink-0 text-emerald-700" aria-hidden="true" />
                <span>
                  Preserved in Digital Evidence Vault — EML Artifact:{' '}
                  <code>{forensicReport.vault_preservation.eml_artifact_id}</code>
                </span>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded-2xl border border-[var(--paper-line)] p-4 space-y-1">
                <div className="font-semibold text-sm flex items-center gap-1.5">
                  <Mail className="h-4 w-4 text-[var(--navy)]" /> Email Metadata
                </div>
                <div>From: {forensicReport.metadata?.from_raw || '—'}</div>
                <div>Return-Path: {forensicReport.metadata?.return_path || '—'}</div>
                <div>Reply-To: {forensicReport.metadata?.reply_to || '—'}</div>
                <div>Subject: {forensicReport.metadata?.subject || '—'}</div>
              </div>

              <div className="rounded-2xl border border-[var(--paper-line)] p-4 space-y-1">
                <div className="font-semibold text-sm flex items-center gap-1.5">
                  <FileText className="h-4 w-4 text-[var(--saffron)]" /> SPF / DKIM / DMARC (Parsed)
                </div>
                <div>SPF: <span className="font-mono uppercase">{forensicReport.authentication_analysis?.spf?.status}</span></div>
                <div>DKIM: <span className="font-mono uppercase">{forensicReport.authentication_analysis?.dkim?.status}</span></div>
                <div>DMARC: <span className="font-mono uppercase">{forensicReport.authentication_analysis?.dmarc?.status}</span></div>
                <div className="text-[11px] text-[var(--ink-text)]/65">{forensicReport.authentication_analysis?.trust_note}</div>
              </div>
            </div>

            <div className="text-xs space-y-2">
              <div className="font-semibold text-sm">
                Findings ({(forensicReport.findings || []).length}) &amp; Received Hops ({forensicReport.header_forensics?.received_hop_count ?? 0})
              </div>
              {(forensicReport.findings || []).map((f) => (
                <div key={f.id} className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3">
                  <span className="font-semibold">{f.title}</span> — {f.description}
                </div>
              ))}
            </div>

            <div className="flex items-start gap-2 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-3 text-xs text-[var(--ink-text)]/80">
              <Info className="h-4 w-4 mt-0.5 shrink-0 text-[var(--navy)]" aria-hidden="true" />
              <span>{forensicReport.disclaimer}</span>
            </div>
          </section>
        </div>
      )}

      {/* Existing Quick Paste Analyzer (Preserved) */}
      <CyberFeatureCard
        eyebrow="Quick email check"
        title="Inspect pasted email text"
        description="Checks sender display name, subject line, and body text for common phishing patterns."
      >
        <div className="space-y-3">
          <div>
            <label htmlFor="phish-from-input" className="text-xs font-mono text-[var(--ink-text)]/70">From</label>
            <input
              id="phish-from-input"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="phish-subject-input" className="text-xs font-mono text-[var(--ink-text)]/70">Subject</label>
            <input
              id="phish-subject-input"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="phish-body-input" className="text-xs font-mono text-[var(--ink-text)]/70">Email Body</label>
            <textarea
              id="phish-body-input"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="min-h-28 w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
            />
          </div>
          <button
            type="button"
            onClick={analyze}
            disabled={loading}
            className="rounded-full bg-[var(--ink)] px-5 py-2 text-sm font-semibold text-white"
          >
            {loading ? 'Analyzing...' : 'Analyze Email Text'}
          </button>

          {result && (
            <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 text-sm space-y-2">
              <div className="inline-flex rounded-full border border-[var(--saffron)]/30 bg-[var(--saffron)]/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.2em] text-[var(--saffron)]">
                {result.risk_band} risk ({result.risk_score}/100)
              </div>
              <p className="font-semibold">{result.recommendation}</p>
              <ul className="space-y-1 text-xs">
                {result.signals.map((signal, idx) => (
                  <li key={`${signal.type}-${idx}`}>• {signal.detail}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </CyberFeatureCard>
    </div>
  );
}
