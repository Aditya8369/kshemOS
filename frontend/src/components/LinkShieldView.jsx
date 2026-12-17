import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardPaste,
  Clock,
  ExternalLink,
  Globe,
  History,
  Info,
  KeyRound,
  Loader2,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Unlock,
} from 'lucide-react';
import {
  analyzeUrlApi,
  deleteUrlHistoryApi,
  getUrlHistoryApi,
  getUrlHistoryDetailApi,
  validateUrlInput,
} from '../urlCheckService';

const TOKEN_STORAGE_KEY = 'kshemos_auth_token';
const HISTORY_PAGE_SIZE = 5;

const SAMPLE_URLS = [
  { label: 'Official SBI', value: 'https://sbi.co.in' },
  { label: 'Insecure HTTP', value: 'http://example.com/login' },
  { label: 'Phishing Pattern', value: 'https://sbi-kyc-update-login.xyz/verify?redirect=http://evil.tk' },
];

function getRiskStyle(riskLevel) {
  if (riskLevel === 'High Risk') {
    return {
      badgeClass: 'border-red-300 bg-red-50 text-red-800',
      barClass: 'bg-red-600',
      cardBorder: 'border-red-200',
      Icon: ShieldAlert,
    };
  }
  if (riskLevel === 'Medium Risk') {
    return {
      badgeClass: 'border-amber-300 bg-amber-50 text-amber-900',
      barClass: 'bg-amber-500',
      cardBorder: 'border-amber-200',
      Icon: AlertTriangle,
    };
  }
  return {
    badgeClass: 'border-emerald-300 bg-emerald-50 text-emerald-800',
    barClass: 'bg-emerald-600',
    cardBorder: 'border-emerald-200',
    Icon: ShieldCheck,
  };
}

function formatDate(isoString) {
  if (!isoString) return 'Just now';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function sourceLabel(source) {
  if (source === 'external_reputation') return 'Verified Threat Intel';
  if (source === 'redirect_tls') return 'Redirect / TLS';
  return 'Local Heuristic';
}

function providerStatusBadge(status) {
  if (status === 'malicious') return 'border-red-300 bg-red-50 text-red-800';
  if (status === 'suspicious') return 'border-amber-300 bg-amber-50 text-amber-900';
  if (status === 'clean') return 'border-emerald-300 bg-emerald-50 text-emerald-800';
  return 'border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink-text)]/70';
}

export default function LinkShieldView() {
  const [urlInput, setUrlInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [result, setResult] = useState(null);

  const [authToken, setAuthToken] = useState(() => {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
    }
    return '';
  });
  const [tokenInput, setTokenInput] = useState(authToken);
  const [showAuthPanel, setShowAuthPanel] = useState(false);

  const [historyItems, setHistoryItems] = useState([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');

  const loadHistory = useCallback(
    async (offset = 0, tokenOverride = authToken) => {
      const activeToken = String(tokenOverride || '').trim();
      if (!activeToken) {
        setHistoryItems([]);
        setHistoryTotal(0);
        setHistoryError('');
        return;
      }
      setHistoryLoading(true);
      setHistoryError('');
      try {
        const data = await getUrlHistoryApi({
          limit: HISTORY_PAGE_SIZE,
          offset,
          token: activeToken,
        });
        setHistoryItems(data.items || []);
        setHistoryTotal(data.total || 0);
        setHistoryOffset(offset);
      } catch (err) {
        setHistoryError(err.message || 'Unable to load analysis history.');
      } finally {
        setHistoryLoading(false);
      }
    },
    [authToken]
  );

  useEffect(() => {
    if (authToken) {
      loadHistory(0, authToken);
    }
  }, [authToken, loadHistory]);

  async function handlePasteFromClipboard() {
    setErrorMsg('');
    if (typeof navigator !== 'undefined' && navigator.clipboard?.readText) {
      try {
        const clip = await navigator.clipboard.readText();
        if (clip) {
          setUrlInput(clip.trim());
          return;
        }
      } catch {
        // Clipboard permission denied; fall back to manual paste hint
      }
    }
    setErrorMsg('Clipboard access is unavailable. Please paste the URL directly into the input field.');
  }

  async function handleAnalyzeSubmit(e) {
    e.preventDefault();
    setErrorMsg('');

    const check = validateUrlInput(urlInput);
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }

    setLoading(true);
    try {
      const data = await analyzeUrlApi(check.normalizedUrl, authToken);
      setResult(data);
      if (authToken && data.saved_to_history) {
        await loadHistory(0, authToken);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to analyze URL. Please verify your connection and try again.');
    } finally {
      setLoading(false);
    }
  }

  function handleSaveToken(e) {
    e.preventDefault();
    const cleaned = tokenInput.trim();
    setAuthToken(cleaned);
    if (typeof window !== 'undefined' && window.localStorage) {
      if (cleaned) {
        window.localStorage.setItem(TOKEN_STORAGE_KEY, cleaned);
      } else {
        window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      }
    }
    setShowAuthPanel(false);
  }

  function handleClearToken() {
    setTokenInput('');
    setAuthToken('');
    setHistoryItems([]);
    setHistoryTotal(0);
    setHistoryError('');
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  }

  async function handleSelectHistoryItem(id) {
    setErrorMsg('');
    setLoading(true);
    try {
      const detail = await getUrlHistoryDetailApi(id, authToken);
      setResult(detail);
    } catch (err) {
      setErrorMsg(err.message || 'Could not load saved analysis details.');
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteHistoryItem(id) {
    setHistoryError('');
    try {
      await deleteUrlHistoryApi(id, authToken);
      const nextOffset =
        historyItems.length === 1 && historyOffset >= HISTORY_PAGE_SIZE
          ? historyOffset - HISTORY_PAGE_SIZE
          : historyOffset;
      await loadHistory(nextOffset, authToken);
      if (result?.analysis_id === id || result?.id === id) {
        setResult(null);
      }
    } catch (err) {
      setHistoryError(err.message || 'Failed to delete analysis record.');
    }
  }

  const riskStyle = result ? getRiskStyle(result.risk_level) : null;
  const RiskIcon = riskStyle?.Icon || ShieldCheck;

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div className="space-y-2">
          <div className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
            LinkShield • URL Reputation Checker
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
            Scam Website &amp; URL Reputation Checker
          </h1>
          <p className="max-w-2xl text-xs sm:text-sm text-[var(--ink-text)]/75 leading-relaxed">
            Evaluate suspicious links for lookalike domains, deceptive subdomains, Punycode, insecure HTTP,
            redirect chains, and external threat intelligence before you open them.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAuthPanel((v) => !v)}
          className="inline-flex items-center gap-2 self-start rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)] transition-colors"
        >
          <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
          {authToken ? 'History Account Connected' : 'Connect Account for History'}
        </button>
      </div>

      {/* Optional Token Panel for Authenticated History */}
      {showAuthPanel && (
        <section
          aria-label="Account authentication for saved analysis history"
          className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-3"
        >
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-[var(--ink)]">
              Authenticated History Access
            </h2>
            {authToken && (
              <button
                type="button"
                onClick={handleClearToken}
                className="text-xs font-semibold text-red-700 hover:underline"
              >
                Disconnect
              </button>
            )}
          </div>
          <p className="text-xs text-[var(--ink-text)]/70">
            Provide your KshemOS bearer token to save URL checks and manage your private analysis history.
            Public checks work without signing in.
          </p>
          <form onSubmit={handleSaveToken} className="flex flex-col sm:flex-row gap-2">
            <label htmlFor="url-checker-auth-token" className="sr-only">
              Bearer access token
            </label>
            <input
              id="url-checker-auth-token"
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Paste bearer access token"
              className="flex-1 rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm text-[var(--ink)]"
            />
            <button
              type="submit"
              className="rounded-full bg-[var(--navy)] px-5 py-2 text-xs font-semibold text-white hover:opacity-95"
            >
              Save Token
            </button>
          </form>
        </section>
      )}

      {/* 1. URL Submission Section */}
      <section
        aria-label="URL submission"
        className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4"
      >
        <form onSubmit={handleAnalyzeSubmit} className="space-y-3" noValidate>
          <label
            htmlFor="url-reputation-input"
            className="block text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70"
          >
            Website URL to Inspect (http:// or https://)
          </label>
          <div className="flex flex-col sm:flex-row gap-2.5">
            <div className="relative flex-1">
              <input
                id="url-reputation-input"
                type="url"
                value={urlInput}
                onChange={(e) => {
                  setUrlInput(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                disabled={loading}
                placeholder="https://example.com/login"
                aria-describedby="url-input-help"
                className="w-full rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 px-4 py-3 pr-24 text-sm text-[var(--ink)] focus:border-[var(--navy)] focus:outline-none disabled:opacity-60"
              />
              <button
                type="button"
                onClick={handlePasteFromClipboard}
                disabled={loading}
                className="absolute right-2 top-1/2 -translate-y-1/2 inline-flex items-center gap-1 rounded-xl border border-[var(--paper-line)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--paper)] disabled:opacity-50"
                title="Paste URL from clipboard"
              >
                <ClipboardPaste className="h-3.5 w-3.5" aria-hidden="true" />
                Paste
              </button>
            </div>
            <button
              type="submit"
              disabled={loading}
              aria-busy={loading}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[var(--ink)] px-6 py-3 text-sm font-semibold text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Analyzing...
                </>
              ) : (
                'Analyze URL'
              )}
            </button>
          </div>
          <p id="url-input-help" className="text-xs text-[var(--ink-text)]/65">
            Supports HTTP and HTTPS links. Unsafe schemes such as javascript:, file:, and data: are rejected.
          </p>
        </form>

        {/* Quick Sample Pills */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="text-xs text-[var(--ink-text)]/60">Test examples:</span>
          {SAMPLE_URLS.map((sample) => (
            <button
              key={sample.label}
              type="button"
              disabled={loading}
              onClick={() => {
                setUrlInput(sample.value);
                setErrorMsg('');
              }}
              className="rounded-full border border-[var(--paper-line)] bg-[var(--paper)] px-3 py-1 text-xs font-medium text-[var(--ink)] hover:border-[var(--saffron)] disabled:opacity-50"
            >
              {sample.label}
            </button>
          ))}
        </div>

        {/* 8. Validation / Error State */}
        {errorMsg && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-2xl border border-red-200 bg-red-50 p-3.5 text-sm text-red-900"
          >
            <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
            <span>{errorMsg}</span>
          </div>
        )}
      </section>

      {/* 2. Loading State */}
      {loading && (
        <section
          aria-live="polite"
          className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm flex items-center gap-3 text-sm text-[var(--ink)]"
        >
          <Loader2 className="h-5 w-5 animate-spin text-[var(--saffron)]" aria-hidden="true" />
          <div>
            <div className="font-semibold">Running phishing, DNS/SSRF, and reputation checks...</div>
            <div className="text-xs text-[var(--ink-text)]/65">
              Inspecting domain structure, TLS certificate, redirect hops, and configured threat feeds.
            </div>
          </div>
        </section>
      )}

      {/* Empty State before first scan */}
      {!loading && !result && (
        <section className="rounded-3xl border border-dashed border-[var(--paper-line)] bg-white/70 p-8 text-center space-y-2">
          <Globe className="mx-auto h-7 w-7 text-[var(--navy)]/60" aria-hidden="true" />
          <h2 className="font-display text-lg font-semibold text-[var(--ink)]">
            No URL analyzed yet
          </h2>
          <p className="mx-auto max-w-md text-xs sm:text-sm text-[var(--ink-text)]/65">
            Paste any suspicious link from SMS, WhatsApp, email, or a QR code above to receive a transparent risk breakdown.
          </p>
        </section>
      )}

      {/* 3, 4, 5, 6. Risk Assessment Result */}
      {!loading && result && riskStyle && (
        <div className="space-y-6">
          {/* Risk Assessment Summary Card + Score Visualization */}
          <section
            aria-label="Risk assessment summary"
            className={`rounded-3xl border bg-white p-6 shadow-sm space-y-5 ${riskStyle.cardBorder}`}
          >
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold uppercase tracking-wider ${riskStyle.badgeClass}`}
                  >
                    <RiskIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    {result.risk_level}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full border border-[var(--paper-line)] bg-[var(--paper)] px-2.5 py-1 text-xs font-mono text-[var(--ink)]">
                    {result.protocol === 'https' ? (
                      <Lock className="h-3 w-3 text-emerald-700" aria-hidden="true" />
                    ) : (
                      <Unlock className="h-3 w-3 text-amber-700" aria-hidden="true" />
                    )}
                    {(result.protocol || 'http').toUpperCase()}
                  </span>
                </div>
                <h2 className="font-display text-xl font-bold text-[var(--ink)] break-all">
                  {result.domain}
                </h2>
                <p className="text-xs font-mono text-[var(--ink-text)]/65 break-all">
                  {result.normalized_url}
                </p>
              </div>

              <div className="sm:text-right shrink-0">
                <div className="text-xs font-mono uppercase tracking-[0.2em] text-[var(--ink-text)]/60">
                  Risk Score
                </div>
                <div className="font-display text-3xl font-bold text-[var(--ink)]">
                  {result.risk_score}
                  <span className="text-base font-normal text-[var(--ink-text)]/50"> / 100</span>
                </div>
              </div>
            </div>

            {/* Risk Score Bar */}
            <div className="space-y-1.5">
              <div
                role="progressbar"
                aria-valuenow={result.risk_score}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="URL risk score"
                className="h-3 w-full overflow-hidden rounded-full bg-[var(--paper)] border border-[var(--paper-line)]"
              >
                <div
                  className={`h-full transition-all duration-300 ${riskStyle.barClass}`}
                  style={{ width: `${Math.max(4, result.risk_score)}%` }}
                />
              </div>
              <div className="flex justify-between text-[11px] font-mono text-[var(--ink-text)]/55">
                <span>0 (Low Risk)</span>
                <span>30 (Medium Risk)</span>
                <span>65–100 (High Risk)</span>
              </div>
            </div>

            {/* Explanation */}
            <p className="text-sm text-[var(--ink)] leading-relaxed">{result.explanation}</p>

            {/* Safety Disclaimer */}
            <div className="flex items-start gap-2.5 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-3.5 text-xs text-[var(--ink-text)]/80">
              <Info className="h-4 w-4 mt-0.5 shrink-0 text-[var(--navy)]" aria-hidden="true" />
              <span>{result.safety_disclaimer}</span>
            </div>
          </section>

          {/* Security Indicators: Positive & Negative Findings */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                Risk Indicators ({(result.indicators || []).filter((i) => i.impact === 'negative').length})
              </h3>
              {(result.indicators || []).filter((i) => i.impact === 'negative').length === 0 ? (
                <p className="text-sm text-[var(--ink-text)]/65">
                  No negative phishing or structural indicators were triggered.
                </p>
              ) : (
                <ul className="space-y-3">
                  {(result.indicators || [])
                    .filter((i) => i.impact === 'negative')
                    .map((ind) => (
                      <li
                        key={ind.id}
                        className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/50 p-3.5 space-y-1"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-[var(--ink)]">{ind.title}</span>
                          <span className="rounded-full border border-[var(--paper-line)] bg-white px-2.5 py-0.5 text-[11px] font-mono text-[var(--ink-text)]/70">
                            {sourceLabel(ind.source)} • +{ind.weight}
                          </span>
                        </div>
                        <p className="text-xs text-[var(--ink-text)]/75">{ind.description}</p>
                      </li>
                    ))}
                </ul>
              )}
            </section>

            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                Positive Signals ({(result.indicators || []).filter((i) => i.impact === 'positive').length})
              </h3>
              {(result.indicators || []).filter((i) => i.impact === 'positive').length === 0 ? (
                <p className="text-sm text-[var(--ink-text)]/65">
                  No verified positive trust signals were observed for this URL.
                </p>
              ) : (
                <ul className="space-y-3">
                  {(result.indicators || [])
                    .filter((i) => i.impact === 'positive')
                    .map((ind) => (
                      <li
                        key={ind.id}
                        className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-3.5 space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-900">
                            <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                            {ind.title}
                          </span>
                          <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-[11px] font-mono text-emerald-800">
                            {sourceLabel(ind.source)}
                          </span>
                        </div>
                        <p className="text-xs text-emerald-900/80">{ind.description}</p>
                      </li>
                    ))}
                </ul>
              )}
            </section>
          </div>

          {/* External Threat Intelligence & Redirect / TLS Summary */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                External Threat Intelligence
              </h3>
              <div className="space-y-2.5">
                {Object.values(result.reputation_summary || {}).map((prov) => (
                  <div
                    key={prov.provider}
                    className="rounded-2xl border border-[var(--paper-line)] p-3.5 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[var(--ink)]">
                        {prov.display_name}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-mono uppercase ${providerStatusBadge(prov.status)}`}
                      >
                        {prov.status.replace('_', ' ')}
                      </span>
                    </div>
                    <p className="text-xs text-[var(--ink-text)]/70">{prov.summary}</p>
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                Redirect &amp; TLS Inspection
              </h3>
              <div className="space-y-2 text-xs text-[var(--ink-text)]/80">
                <div className="flex justify-between border-b border-[var(--paper-line)] pb-1.5">
                  <span className="font-medium">Probe Status</span>
                  <span className="font-mono uppercase">
                    {result.redirect_analysis?.probe_status || 'unavailable'}
                  </span>
                </div>
                <div className="flex justify-between border-b border-[var(--paper-line)] pb-1.5">
                  <span className="font-medium">TLS Certificate</span>
                  <span className="font-mono">
                    {result.redirect_analysis?.tls?.checked
                      ? result.redirect_analysis.tls.valid
                        ? 'Valid'
                        : 'Invalid / Untrusted'
                      : 'Not checked'}
                  </span>
                </div>
                <div className="flex justify-between border-b border-[var(--paper-line)] pb-1.5">
                  <span className="font-medium">Redirect Hops</span>
                  <span className="font-mono">{result.redirect_analysis?.hop_count ?? 0}</span>
                </div>
                {result.redirect_analysis?.final_domain && (
                  <div className="flex justify-between gap-2">
                    <span className="font-medium">Final Destination</span>
                    <span className="font-mono break-all text-right">
                      {result.redirect_analysis.final_domain}
                    </span>
                  </div>
                )}
              </div>
            </section>
          </div>

          {/* 6. Recommended Safety Actions */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
            <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
              Recommended Safety Actions
            </h3>
            <ul className="space-y-2 text-sm text-[var(--ink)]">
              {(result.recommended_actions || []).map((action) => (
                <li key={action} className="flex items-start gap-2">
                  <ExternalLink className="h-4 w-4 mt-0.5 shrink-0 text-[var(--saffron)]" aria-hidden="true" />
                  <span>{action}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {/* 7. Recent Analysis History */}
      <section
        aria-label="Recent URL analysis history"
        className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4"
      >
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-[var(--navy)]" aria-hidden="true" />
            <h2 className="font-display text-lg font-semibold text-[var(--ink)]">
              Recent Analysis History
            </h2>
          </div>
          {authToken && (
            <span className="text-xs font-mono text-[var(--ink-text)]/60">
              {historyTotal} saved
            </span>
          )}
        </div>

        {!authToken ? (
          <p className="text-sm text-[var(--ink-text)]/70">
            Connect your account token above to save URL checks and view your private analysis history.
          </p>
        ) : historyLoading ? (
          <div className="flex items-center gap-2 text-sm text-[var(--ink-text)]/70">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Loading history...
          </div>
        ) : historyError ? (
          <div role="alert" className="text-sm text-red-700">
            {historyError}
          </div>
        ) : historyItems.length === 0 ? (
          <p className="text-sm text-[var(--ink-text)]/65">
            No saved URL analyses yet. Analyze a URL while connected to record it here.
          </p>
        ) : (
          <div className="space-y-3">
            <ul className="divide-y divide-[var(--paper-line)]">
              {historyItems.map((item) => {
                const style = getRiskStyle(item.risk_level);
                return (
                  <li
                    key={item.id}
                    className="py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase ${style.badgeClass}`}
                        >
                          {item.risk_level} ({item.risk_score}/100)
                        </span>
                        <span className="text-sm font-semibold text-[var(--ink)] break-all">
                          {item.domain}
                        </span>
                      </div>
                      <div className="text-xs font-mono text-[var(--ink-text)]/65 truncate">
                        {item.normalized_url}
                      </div>
                      <div className="inline-flex items-center gap-1 text-[11px] text-[var(--ink-text)]/55">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {formatDate(item.created_at)}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleSelectHistoryItem(item.id)}
                        className="rounded-full border border-[var(--paper-line)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)]"
                      >
                        View Report
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteHistoryItem(item.id)}
                        aria-label={`Delete analysis for ${item.domain}`}
                        className="rounded-full border border-red-200 p-1.5 text-red-700 hover:bg-red-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>

            {historyTotal > HISTORY_PAGE_SIZE && (
              <div className="flex items-center justify-between pt-2 border-t border-[var(--paper-line)]">
                <button
                  type="button"
                  disabled={historyOffset === 0}
                  onClick={() => loadHistory(Math.max(0, historyOffset - HISTORY_PAGE_SIZE))}
                  className="rounded-full border border-[var(--paper-line)] px-4 py-1.5 text-xs font-semibold text-[var(--ink)] disabled:opacity-40"
                >
                  Previous
                </button>
                <span className="text-xs font-mono text-[var(--ink-text)]/65">
                  Showing {historyOffset + 1}–{Math.min(historyOffset + HISTORY_PAGE_SIZE, historyTotal)} of{' '}
                  {historyTotal}
                </span>
                <button
                  type="button"
                  disabled={historyOffset + HISTORY_PAGE_SIZE >= historyTotal}
                  onClick={() => loadHistory(historyOffset + HISTORY_PAGE_SIZE)}
                  className="rounded-full border border-[var(--paper-line)] px-4 py-1.5 text-xs font-semibold text-[var(--ink)] disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
