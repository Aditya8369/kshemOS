import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FolderPlus,
  KeyRound,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import CyberFeatureCard from './CyberFeatureCard';
import {
  addImpersonationProfileApi,
  analyzeImpersonationProfileApi,
  analyzeSocialProfile,
  createImpersonationCaseApi,
  formatImpersonationReportText,
  getImpersonationReportApi,
  identifyPlatformFromUrl,
  listImpersonationCasesApi,
  updateImpersonationCaseApi,
} from '../cyberFeatures/fakeSocialProfileInspector';

const TOKEN_STORAGE_KEY = 'kshemos_auth_token';

const CASE_STATUSES = [
  'new',
  'under_investigation',
  'evidence_collected',
  'reported_to_platform',
  'resolved',
  'closed',
];

export default function FakeSocialProfileInspectorView() {
  const [authToken, setAuthToken] = useState(() => {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
    }
    return '';
  });
  const [tokenInput, setTokenInput] = useState(authToken);
  const [showAuth, setShowAuth] = useState(false);

  // Cross-platform analyzer state
  const [profileUrl, setProfileUrl] = useState('');
  const [refUsername, setRefUsername] = useState('');
  const [refDisplayName, setRefDisplayName] = useState('');
  const [refBio, setRefBio] = useState('');
  const [suspectUsername, setSuspectUsername] = useState('');
  const [suspectDisplayName, setSuspectDisplayName] = useState('');
  const [suspectBio, setSuspectBio] = useState('');
  const [accessStatus, setAccessStatus] = useState('public');
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState('');
  const [analysisResult, setAnalysisResult] = useState(null);

  // Case management state
  const [cases, setCases] = useState([]);
  const [activeCase, setActiveCase] = useState(null);
  const [caseTitle, setCaseTitle] = useState('');
  const [reportData, setReportData] = useState(null);

  // Legacy quick profile check state
  const [username, setUsername] = useState('FreeCash_Winner');
  const [bio, setBio] = useState('Click link to claim your free ₹50,000 cash prize today!');
  const [followers, setFollowers] = useState(45);
  const [verified, setVerified] = useState(false);
  const [profilePhoto, setProfilePhoto] = useState(false);
  const [legacyResult, setLegacyResult] = useState(null);

  const loadCases = useCallback(async (tok = authToken) => {
    if (!tok) { setCases([]); return; }
    try {
      const data = await listImpersonationCasesApi(tok);
      setCases(data.items || []);
    } catch {
      // ignore if unauthorized until user updates token
    }
  }, [authToken]);

  useEffect(() => {
    if (authToken) loadCases(authToken);
  }, [authToken, loadCases]);

  function handleSaveToken(e) {
    e.preventDefault();
    const cleaned = tokenInput.trim();
    setAuthToken(cleaned);
    if (typeof window !== 'undefined' && window.localStorage) {
      if (cleaned) window.localStorage.setItem(TOKEN_STORAGE_KEY, cleaned);
      else window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    setShowAuth(false);
  }

  async function handleCrossPlatformAnalyze(e) {
    e.preventDefault();
    setAnalysisError('');
    const check = identifyPlatformFromUrl(profileUrl);
    if (!check.valid) {
      setAnalysisError(check.error);
      return;
    }
    setAnalysisLoading(true);
    try {
      const res = await analyzeImpersonationProfileApi({
        profile_url: profileUrl.trim(),
        reference_username: refUsername.trim(),
        reference_display_name: refDisplayName.trim(),
        reference_bio: refBio.trim(),
        suspect_username: suspectUsername.trim(),
        suspect_display_name: suspectDisplayName.trim(),
        suspect_bio: suspectBio.trim(),
      });
      setAnalysisResult(res);
    } catch (err) {
      setAnalysisError(err.message || 'Analysis failed.');
    } finally {
      setAnalysisLoading(false);
    }
  }

  async function handleCreateCase(e) {
    e.preventDefault();
    if (!authToken || !caseTitle.trim()) return;
    const created = await createImpersonationCaseApi(
      {
        title: caseTitle.trim(),
        reference_username: refUsername.trim() || null,
        reference_display_name: refDisplayName.trim() || null,
        reference_bio: refBio.trim() || null,
      },
      authToken
    );
    setCaseTitle('');
    setActiveCase(created);
    await loadCases(authToken);
  }

  async function handleAddProfileToCase() {
    if (!authToken || !activeCase || !profileUrl.trim()) return;
    const updated = await addImpersonationProfileApi(
      activeCase.id,
      {
        profile_url: profileUrl.trim(),
        username: suspectUsername.trim() || null,
        display_name: suspectDisplayName.trim() || null,
        bio: suspectBio.trim() || null,
        access_status: accessStatus,
      },
      authToken
    );
    setActiveCase(updated);
    await loadCases(authToken);
  }

  async function handleUpdateStatus(status) {
    if (!authToken || !activeCase) return;
    const updated = await updateImpersonationCaseApi(activeCase.id, { status }, authToken);
    setActiveCase(updated);
    await loadCases(authToken);
  }

  async function handleExportReport() {
    if (!authToken || !activeCase) return;
    const rep = await getImpersonationReportApi(activeCase.id, authToken);
    setReportData(rep);
    if (typeof window !== 'undefined') {
      const text = formatImpersonationReportText(rep);
      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${activeCase.id}-impersonation-report.txt`;
      a.click();
      URL.revokeObjectURL(url);
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 space-y-6 w-full">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div className="space-y-1">
          <div className="text-xs font-mono uppercase tracking-[0.3em] text-[var(--saffron)]">
            Cross-Platform Identity Impersonation Tracker
          </div>
          <h1 className="font-display text-3xl font-semibold text-[var(--ink)]">
            Investigate &amp; Track Fake Social Profiles
          </h1>
          <p className="max-w-2xl text-sm text-[var(--ink-text)]/70">
            Identify platforms from profile URLs, compare similarity against your reference identity,
            manage impersonation cases, and follow official reporting channels.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAuth((v) => !v)}
          className="inline-flex items-center gap-2 self-start rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold"
        >
          <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
          {authToken ? 'Case Account Connected' : 'Connect Account for Cases'}
        </button>
      </div>

      {showAuth && (
        <form onSubmit={handleSaveToken} className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm flex flex-col sm:flex-row gap-2">
          <input
            type="password"
            aria-label="Bearer token"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            placeholder="Paste citizen bearer token"
            className="flex-1 rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm"
          />
          <button type="submit" className="rounded-full bg-[var(--navy)] px-5 py-2 text-xs font-semibold text-white">
            Save Token
          </button>
        </form>
      )}

      {/* Cross-Platform Profile Investigation & Similarity */}
      <CyberFeatureCard
        eyebrow="Profile Investigation"
        title="Compare a suspicious profile URL against your reference identity"
        description="Identifies Instagram, Facebook, LinkedIn, X, and YouTube profiles without unauthorized scraping."
      >
        <form onSubmit={handleCrossPlatformAnalyze} className="space-y-3">
          <div>
            <label htmlFor="imp-profile-url" className="text-xs font-mono text-[var(--ink-text)]/70">
              Suspicious Profile URL
            </label>
            <input
              id="imp-profile-url"
              type="url"
              value={profileUrl}
              onChange={(e) => setProfileUrl(e.target.value)}
              placeholder="https://instagram.com/fake_handle"
              className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input value={refUsername} onChange={(e) => setRefUsername(e.target.value)} placeholder="Your Official Username" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm" />
            <input value={suspectUsername} onChange={(e) => setSuspectUsername(e.target.value)} placeholder="Suspect Username (optional)" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm" />
            <input value={refDisplayName} onChange={(e) => setRefDisplayName(e.target.value)} placeholder="Your Official Display Name" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm" />
            <input value={suspectDisplayName} onChange={(e) => setSuspectDisplayName(e.target.value)} placeholder="Suspect Display Name" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <textarea value={refBio} onChange={(e) => setRefBio(e.target.value)} placeholder="Your Official Bio" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm min-h-16" />
            <textarea value={suspectBio} onChange={(e) => setSuspectBio(e.target.value)} placeholder="Suspect Bio" className="rounded-2xl border border-[var(--paper-line)] p-3 text-sm min-h-16" />
          </div>

          {analysisError && (
            <div role="alert" className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3 text-xs text-red-900">
              <AlertTriangle className="h-4 w-4 shrink-0 text-red-700" />
              <span>{analysisError}</span>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={analysisLoading} className="inline-flex items-center gap-2 rounded-full bg-[var(--ink)] px-5 py-2.5 text-sm font-semibold text-white">
              {analysisLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
              Analyze Similarity
            </button>
            {activeCase && authToken && (
              <button type="button" onClick={handleAddProfileToCase} className="rounded-full border border-[var(--navy)] px-4 py-2 text-xs font-semibold text-[var(--navy)]">
                Add Profile to Active Case
              </button>
            )}
          </div>
        </form>

        {analysisResult && (
          <div className="mt-4 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-1.5 font-semibold text-sm">
                {analysisResult.similarity.risk_level === 'Critical' || analysisResult.similarity.risk_level === 'High' ? (
                  <ShieldAlert className="h-4 w-4 text-red-700" />
                ) : (
                  <ShieldCheck className="h-4 w-4 text-emerald-700" />
                )}
                {analysisResult.platform_info.platform_label} • {analysisResult.similarity.risk_level} Risk ({analysisResult.similarity.risk_score}/100)
              </div>
              <a
                href={analysisResult.reporting_guidance.report_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-[var(--navy)] hover:underline"
              >
                Official Report Form <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
            <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
              <div>Username: {Math.round(analysisResult.similarity.username_similarity * 100)}%</div>
              <div>Name: {Math.round(analysisResult.similarity.display_name_similarity * 100)}%</div>
              <div>Bio: {Math.round(analysisResult.similarity.bio_similarity * 100)}%</div>
            </div>
            <ul className="space-y-1">
              {(analysisResult.similarity.indicators || []).map((ind) => (
                <li key={ind.id}>• {ind.detail}</li>
              ))}
            </ul>
            <p className="text-[11px] text-[var(--ink-text)]/65">{analysisResult.similarity.disclaimer}</p>
          </div>
        )}
      </CyberFeatureCard>

      {/* Case Management */}
      <CyberFeatureCard
        eyebrow="Case Management"
        title="Manage impersonation investigation cases"
        description="Save suspicious profiles across multiple platforms, track status, and export investigation reports."
      >
        {!authToken ? (
          <p className="text-xs text-[var(--ink-text)]/70">Connect your citizen account above to create and persist impersonation cases.</p>
        ) : (
          <div className="space-y-4">
            <form onSubmit={handleCreateCase} className="flex flex-col sm:flex-row gap-2">
              <input value={caseTitle} onChange={(e) => setCaseTitle(e.target.value)} placeholder="New case title (e.g. Impersonation across IG & X)" className="flex-1 rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm" />
              <button type="submit" className="inline-flex items-center gap-1.5 rounded-full bg-[var(--navy)] px-4 py-2 text-xs font-semibold text-white">
                <FolderPlus className="h-3.5 w-3.5" /> Create Case
              </button>
            </form>

            {cases.length > 0 && (
              <ul className="space-y-2 text-xs">
                {cases.map((c) => (
                  <li key={c.id} className="rounded-2xl border border-[var(--paper-line)] p-3 flex items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-[var(--ink)]">{c.title}</div>
                      <div className="text-[var(--ink-text)]/65">{c.status.replace(/_/g, ' ')} • {c.profiles?.length || 0} profile(s)</div>
                    </div>
                    <button type="button" onClick={() => setActiveCase(c)} className="rounded-full border border-[var(--paper-line)] px-3 py-1 font-semibold">
                      Select
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {activeCase && (
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-4 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold text-sm">{activeCase.title}</div>
                  <div className="flex items-center gap-2">
                    <select value={activeCase.status} onChange={(e) => handleUpdateStatus(e.target.value)} className="rounded-xl border border-[var(--paper-line)] bg-white px-2 py-1 text-xs">
                      {CASE_STATUSES.map((st) => (
                        <option key={st} value={st}>{st.replace(/_/g, ' ')}</option>
                      ))}
                    </select>
                    <button type="button" onClick={handleExportReport} className="inline-flex items-center gap-1 rounded-full bg-[var(--ink)] px-3 py-1 text-white font-semibold">
                      <Download className="h-3 w-3" /> Export Report
                    </button>
                  </div>
                </div>
                {reportData && (
                  <div className="font-mono text-[11px] text-[var(--ink-text)]/70">
                    Report exported: {reportData.overall_risk_level} ({reportData.overall_risk_score}/100)
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </CyberFeatureCard>

      {/* Existing Quick Profile Check (Preserved) */}
      <CyberFeatureCard eyebrow="Quick Profile Check" title="Social profile scam signals" description="Enter basic profile details to check for scam signals.">
        <input value={username} onChange={(e) => setUsername(e.target.value)} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="Username" />
        <textarea value={bio} onChange={(e) => setBio(e.target.value)} className="min-h-16 w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="Bio" />
        <div className="flex items-center gap-3 text-sm"><span>Followers:</span><input type="number" min="0" value={followers} onChange={(e) => setFollowers(parseInt(e.target.value) || 0)} className="w-20 rounded-xl border border-[var(--paper-line)] p-2 text-sm" /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} className="accent-[var(--saffron)]" /> Verified account</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={profilePhoto} onChange={(e) => setProfilePhoto(e.target.checked)} className="accent-[var(--saffron)]" /> Has profile photo</label>
        <button type="button" onClick={() => setLegacyResult(analyzeSocialProfile({ username, bio, followers, verified, profilePhoto }))} className="rounded-full bg-[var(--ink)] px-4 py-2 text-sm font-semibold text-white">Inspect profile</button>
        {legacyResult && (
          <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 text-sm">
            <div className="mb-2 inline-flex rounded-full border border-[var(--saffron)]/30 bg-[var(--saffron)]/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] text-[var(--saffron)]">{legacyResult.risk_band} risk</div>
            <p className="font-semibold">{legacyResult.recommendation}</p>
            <ul className="mt-3 space-y-1">{legacyResult.signals.map((s) => <li key={s.type}>• {s.detail}</li>)}</ul>
          </div>
        )}
      </CyberFeatureCard>
    </div>
  );
}
