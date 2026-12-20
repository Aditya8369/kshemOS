import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  CheckCircle2,
  FileText,
  KeyRound,
  Loader2,
  Lock,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
} from 'lucide-react';
import {
  CYBERBULLYING_CATEGORY_OPTIONS,
  addCyberbullyingIncidentApi,
  attachCyberbullyingEvidenceApi,
  classifyCyberbullyingTextApi,
  createCyberbullyingCaseApi,
  generateCyberbullyingComplaintApi,
  getCyberbullyingCaseApi,
  listCyberbullyingCasesApi,
  updateCyberbullyingCaseApi,
  validateCaseForm,
} from '../cyberbullyingService';

const TOKEN_STORAGE_KEY = 'kshemos_auth_token';

export default function CyberbullyingCenterView({ setActiveView }) {
  const [authToken, setAuthToken] = useState(() => {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
    }
    return '';
  });
  const [tokenInput, setTokenInput] = useState(authToken);
  const [showAuth, setShowAuth] = useState(false);

  const [mode, setMode] = useState('dashboard'); // 'dashboard' | 'create' | 'detail'
  const [cases, setCases] = useState([]);
  const [activeCase, setActiveCase] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [caseForm, setCaseForm] = useState({
    title: '',
    category: 'cyberbullying_harassment',
    platform: '',
    incident_date: '',
    account_handle: '',
    description: '',
  });

  const [incidentForm, setIncidentForm] = useState({
    category: 'cyberbullying_harassment',
    platform: '',
    incident_date: '',
    account_handle: '',
    description: '',
  });

  const [evidenceFile, setEvidenceFile] = useState(null);
  const [evidenceType, setEvidenceType] = useState('screenshot');
  const [evidenceUrl, setEvidenceUrl] = useState('');
  const [classification, setClassification] = useState(null);
  const [complaintDraft, setComplaintDraft] = useState('');
  const [complainantName, setComplainantName] = useState('');
  const [complainantPhone, setComplainantPhone] = useState('');

  const loadCases = useCallback(
    async (tok = authToken) => {
      if (!tok) {
        setCases([]);
        return;
      }
      setLoading(true);
      setErrorMsg('');
      try {
        const data = await listCyberbullyingCasesApi(tok);
        setCases(data.items || []);
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load cases.');
      } finally {
        setLoading(false);
      }
    },
    [authToken]
  );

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

  async function handleCreateCase(e) {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    if (!authToken) {
      setErrorMsg('Connect your citizen account token first.');
      setShowAuth(true);
      return;
    }
    const check = validateCaseForm(caseForm);
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }
    setLoading(true);
    try {
      const created = await createCyberbullyingCaseApi(
        {
          ...caseForm,
          incident_date: caseForm.incident_date || null,
          account_handle: caseForm.account_handle || null,
        },
        authToken
      );
      setActiveCase(created);
      setMode('detail');
      setClassification(null);
      setComplaintDraft('');
      await loadCases(authToken);
      setSuccessMsg('Case created and linked to Digital Evidence Vault & Recovery Tracker.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create case.');
    } finally {
      setLoading(false);
    }
  }

  async function handleOpenCase(caseId) {
    setErrorMsg('');
    setLoading(true);
    try {
      const data = await getCyberbullyingCaseApi(caseId, authToken);
      setActiveCase(data);
      setClassification(null);
      setComplaintDraft('');
      setMode('detail');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to open case.');
    } finally {
      setLoading(false);
    }
  }

  async function handleArchiveToggle() {
    if (!activeCase) return;
    const nextStatus = activeCase.status === 'archived' ? 'active' : 'archived';
    try {
      const updated = await updateCyberbullyingCaseApi(activeCase.id, { status: nextStatus }, authToken);
      setActiveCase(updated);
      await loadCases(authToken);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update case status.');
    }
  }

  async function handleAddIncident(e) {
    e.preventDefault();
    if (!activeCase) return;
    setErrorMsg('');
    try {
      const updated = await addCyberbullyingIncidentApi(
        activeCase.id,
        {
          ...incidentForm,
          incident_date: incidentForm.incident_date || null,
          account_handle: incidentForm.account_handle || null,
        },
        authToken
      );
      setActiveCase(updated);
      setIncidentForm({ category: activeCase.category, platform: '', incident_date: '', account_handle: '', description: '' });
      setSuccessMsg('Related incident added to timeline.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to add incident.');
    }
  }

  async function handleAttachEvidence(e) {
    e.preventDefault();
    if (!activeCase) return;
    setErrorMsg('');
    try {
      const updated = await attachCyberbullyingEvidenceApi(
        activeCase.id,
        { file: evidenceFile, evidence_type: evidenceType, source_url: evidenceUrl },
        authToken
      );
      setActiveCase(updated);
      setEvidenceFile(null);
      setEvidenceUrl('');
      setSuccessMsg('Evidence hashed (SHA-256) and registered in Digital Evidence Vault.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to attach evidence.');
    }
  }

  async function handleClassify() {
    if (!activeCase || !activeCase.incidents?.length) return;
    setErrorMsg('');
    const combinedText = activeCase.incidents.map((i) => i.description).join('\n');
    try {
      const res = await classifyCyberbullyingTextApi(activeCase.id, combinedText, authToken);
      setClassification(res);
    } catch (err) {
      setErrorMsg(err.message || 'Classification failed.');
    }
  }

  async function handleGenerateComplaint(e) {
    e.preventDefault();
    if (!activeCase) return;
    setErrorMsg('');
    try {
      const res = await generateCyberbullyingComplaintApi(
        activeCase.id,
        { complainant_name: complainantName, complainant_phone: complainantPhone, actions_taken: '' },
        authToken
      );
      setComplaintDraft(res.draft_text || '');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to generate complaint draft.');
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 w-full">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div className="space-y-2">
          <div className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
            Victim Support • Evidence &amp; Response
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
            Cyberbullying &amp; Digital Extortion Response Center
          </h1>
          <p className="max-w-2xl text-xs sm:text-sm text-[var(--ink-text)]/75">
            Document harassment, stalking, or blackmail incidents, preserve tamper-evident proof in the Evidence Vault,
            and generate editable cybercrime complaints.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAuth((v) => !v)}
          className="inline-flex items-center gap-2 self-start rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--ink)]"
        >
          <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
          {authToken ? 'Citizen Account Connected' : 'Connect Citizen Account'}
        </button>
      </div>

      {/* Urgent Safety Banner */}
      <div className="rounded-2xl border border-red-200 bg-red-50/70 p-4 text-xs text-red-900 flex items-start gap-2.5">
        <ShieldAlert className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
        <span>
          <strong>Immediate Danger?</strong> Call <strong>112</strong> (Emergency) or <strong>1091</strong> (Women Helpline).
          For cybercrime reporting, call <strong>1930</strong> or visit <strong>https://cybercrime.gov.in/</strong>.
          Never pay, negotiate with extortionists, or delete evidence before saving it.
        </span>
      </div>

      {showAuth && (
        <form onSubmit={handleSaveToken} className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm flex flex-col sm:flex-row gap-2">
          <label htmlFor="cb-auth-token" className="sr-only">Bearer token</label>
          <input
            id="cb-auth-token"
            type="password"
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

      {errorMsg && (
        <div role="alert" className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3.5 text-sm text-red-900">
          <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}
      {successMsg && (
        <div role="status" className="flex items-start gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900">
          <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0 text-emerald-700" aria-hidden="true" />
          <span>{successMsg}</span>
        </div>
      )}

      {mode === 'dashboard' && (
        <div className="space-y-6">
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <h2 className="font-display text-xl font-semibold text-[var(--ink)]">Your Private Cases</h2>
              <p className="text-xs text-[var(--ink-text)]/70">All incident logs and evidence hashes are strictly private to your account.</p>
            </div>
            <button
              type="button"
              onClick={() => { setMode('create'); setErrorMsg(''); setSuccessMsg(''); }}
              className="inline-flex items-center gap-2 rounded-full bg-[var(--ink)] px-5 py-2.5 text-sm font-semibold text-white"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Incident Case
            </button>
          </section>

          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            {!authToken ? (
              <p className="text-sm text-[var(--ink-text)]/70">Connect your citizen account above to view or create private cases.</p>
            ) : loading ? (
              <div className="flex items-center gap-2 text-sm"><Loader2 className="h-4 w-4 animate-spin" /> Loading cases...</div>
            ) : cases.length === 0 ? (
              <p className="text-sm text-[var(--ink-text)]/65">No cases recorded yet. Click &ldquo;New Incident Case&rdquo; to begin.</p>
            ) : (
              <ul className="space-y-3">
                {cases.map((c) => (
                  <li key={c.id} className="rounded-2xl border border-[var(--paper-line)] p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-display font-semibold text-[var(--ink)]">{c.title}</span>
                        <span className="rounded-full border border-[var(--paper-line)] px-2.5 py-0.5 text-[11px] font-mono uppercase">{c.status}</span>
                      </div>
                      <div className="text-xs text-[var(--ink-text)]/70">
                        {c.category_label} • {c.incidents?.length || 0} incident(s) • {c.evidence_items?.length || 0} evidence item(s)
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleOpenCase(c.id)}
                      className="rounded-full bg-[var(--ink)] px-4 py-2 text-xs font-semibold text-white"
                    >
                      Open Case
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {mode === 'create' && (
        <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-[var(--ink)]">Create Incident Case</h2>
            <button type="button" onClick={() => setMode('dashboard')} className="inline-flex items-center gap-1 rounded-full border border-[var(--paper-line)] px-3.5 py-1.5 text-xs font-semibold">
              <ArrowLeft className="h-3.5 w-3.5" /> Back
            </button>
          </div>
          <form onSubmit={handleCreateCase} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="cb-case-title" className="text-xs font-mono text-[var(--ink-text)]/70">Case Title</label>
                <input id="cb-case-title" value={caseForm.title} onChange={(e) => setCaseForm({ ...caseForm, title: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="e.g. Instagram Impersonation & Threats" />
              </div>
              <div>
                <label htmlFor="cb-case-category" className="text-xs font-mono text-[var(--ink-text)]/70">Category</label>
                <select id="cb-case-category" value={caseForm.category} onChange={(e) => setCaseForm({ ...caseForm, category: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm bg-white">
                  {CYBERBULLYING_CATEGORY_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>{opt.label}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label htmlFor="cb-platform" className="text-xs font-mono text-[var(--ink-text)]/70">Platform</label>
                <input id="cb-platform" value={caseForm.platform} onChange={(e) => setCaseForm({ ...caseForm, platform: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="Instagram, WhatsApp, etc." />
              </div>
              <div>
                <label htmlFor="cb-date" className="text-xs font-mono text-[var(--ink-text)]/70">Incident Date</label>
                <input id="cb-date" type="date" value={caseForm.incident_date} onChange={(e) => setCaseForm({ ...caseForm, incident_date: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" />
              </div>
              <div>
                <label htmlFor="cb-handle" className="text-xs font-mono text-[var(--ink-text)]/70">Suspect Handle / URL</label>
                <input id="cb-handle" value={caseForm.account_handle} onChange={(e) => setCaseForm({ ...caseForm, account_handle: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="@username or profile link" />
              </div>
            </div>
            <div>
              <label htmlFor="cb-description" className="text-xs font-mono text-[var(--ink-text)]/70">Incident Description</label>
              <textarea id="cb-description" rows={4} value={caseForm.description} onChange={(e) => setCaseForm({ ...caseForm, description: e.target.value })} className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm" placeholder="Describe what happened..." />
            </div>
            <button type="submit" disabled={loading} className="rounded-full bg-[var(--ink)] px-6 py-2.5 text-sm font-semibold text-white">
              {loading ? 'Saving...' : 'Create Case'}
            </button>
          </form>
        </section>
      )}

      {mode === 'detail' && activeCase && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button type="button" onClick={() => setMode('dashboard')} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold">
              <ArrowLeft className="h-3.5 w-3.5" /> All Cases
            </button>
            <div className="flex items-center gap-2">
              <button type="button" onClick={handleArchiveToggle} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold">
                <Archive className="h-3.5 w-3.5" /> {activeCase.status === 'archived' ? 'Reopen Case' : 'Archive Case'}
              </button>
              {activeCase.recovery_journey_id && setActiveView && (
                <button type="button" onClick={() => setActiveView('recovery-journey')} className="inline-flex items-center gap-1.5 rounded-full bg-[var(--navy)] px-4 py-2 text-xs font-semibold text-white">
                  <ShieldCheck className="h-3.5 w-3.5" /> Recovery ({activeCase.recovery_progress?.progress_percentage ?? 0}%)
                </button>
              )}
            </div>
          </div>

          {/* Chronological Incidents + AI Classification */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-xl font-bold text-[var(--ink)]">{activeCase.title}</h2>
                <p className="text-xs text-[var(--ink-text)]/70">{activeCase.category_label}</p>
              </div>
              <button type="button" onClick={handleClassify} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--saffron)] bg-[var(--saffron)]/10 px-4 py-2 text-xs font-semibold text-[var(--ink)]">
                <Sparkles className="h-3.5 w-3.5 text-[var(--saffron)]" /> Analyze Abuse Patterns
              </button>
            </div>

            {classification && (
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 text-xs space-y-1.5">
                <div className="font-semibold text-sm">{classification.risk_level} — {classification.detected_category_label}</div>
                <p>{classification.explanation}</p>
                <p className="text-[11px] text-[var(--ink-text)]/65">{classification.disclaimer}</p>
              </div>
            )}

            <ul className="space-y-2.5">
              {(activeCase.incidents || []).map((inc) => (
                <li key={inc.id} className="rounded-2xl border border-[var(--paper-line)] p-3.5 text-xs space-y-1">
                  <div className="font-semibold text-[var(--ink)]">
                    {inc.platform} • {inc.incident_date || 'Date not specified'} {inc.account_handle ? `• ${inc.account_handle}` : ''}
                  </div>
                  <p className="text-[var(--ink-text)]/80">{inc.description}</p>
                </li>
              ))}
            </ul>

            <form onSubmit={handleAddIncident} className="pt-3 border-t border-[var(--paper-line)] grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input value={incidentForm.platform} onChange={(e) => setIncidentForm({ ...incidentForm, platform: e.target.value })} placeholder="Platform" className="rounded-2xl border border-[var(--paper-line)] px-3 py-2 text-xs" required />
              <input type="date" value={incidentForm.incident_date} onChange={(e) => setIncidentForm({ ...incidentForm, incident_date: e.target.value })} className="rounded-2xl border border-[var(--paper-line)] px-3 py-2 text-xs" />
              <input value={incidentForm.description} onChange={(e) => setIncidentForm({ ...incidentForm, description: e.target.value })} placeholder="Related incident description..." className="rounded-2xl border border-[var(--paper-line)] px-3 py-2 text-xs" required />
              <button type="submit" className="sm:col-span-3 justify-self-start rounded-full bg-[var(--ink)] px-4 py-1.5 text-xs font-semibold text-white">
                Add Related Incident
              </button>
            </form>
          </section>

          {/* Evidence Vault & Complaint Draft */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <div className="flex items-center gap-2 font-display text-lg font-semibold text-[var(--ink)]">
                <Lock className="h-4 w-4 text-[var(--navy)]" /> Digital Evidence Vault
              </div>
              <form onSubmit={handleAttachEvidence} className="space-y-2.5 text-xs">
                <select value={evidenceType} onChange={(e) => setEvidenceType(e.target.value)} className="w-full rounded-2xl border border-[var(--paper-line)] p-2.5 bg-white">
                  <option value="screenshot">Screenshot</option>
                  <option value="conversation_export">Conversation Export</option>
                  <option value="url_profile_link">URL / Profile Link</option>
                  <option value="image_document">Image / Document</option>
                </select>
                <input value={evidenceUrl} onChange={(e) => setEvidenceUrl(e.target.value)} placeholder="Optional profile/post URL" className="w-full rounded-2xl border border-[var(--paper-line)] p-2.5" />
                <label className="inline-flex cursor-pointer items-center gap-2 rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 font-semibold">
                  <Upload className="h-3.5 w-3.5" />
                  {evidenceFile ? evidenceFile.name : 'Upload File (.png, .jpg, .pdf, .txt)'}
                  <input type="file" accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.json" onChange={(e) => setEvidenceFile(e.target.files?.[0] || null)} className="sr-only" />
                </label>
                <button type="submit" className="block rounded-full bg-[var(--navy)] px-4 py-2 font-semibold text-white">
                  Hash &amp; Preserve Evidence
                </button>
              </form>
              <ul className="space-y-2 text-xs">
                {(activeCase.evidence_items || []).map((ev) => (
                  <li key={ev.id} className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-2.5">
                    <div className="font-semibold">{ev.filename} ({ev.evidence_type})</div>
                    <div className="font-mono text-[10px] text-[var(--ink-text)]/65 truncate">SHA-256: {ev.sha256_hash}</div>
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
              <div className="flex items-center gap-2 font-display text-lg font-semibold text-[var(--ink)]">
                <FileText className="h-4 w-4 text-[var(--saffron)]" /> Editable Complaint Draft
              </div>
              <form onSubmit={handleGenerateComplaint} className="space-y-2 text-xs">
                <input value={complainantName} onChange={(e) => setComplainantName(e.target.value)} placeholder="Your Name (optional)" className="w-full rounded-2xl border border-[var(--paper-line)] p-2.5" />
                <input value={complainantPhone} onChange={(e) => setComplainantPhone(e.target.value)} placeholder="Your Phone (optional)" className="w-full rounded-2xl border border-[var(--paper-line)] p-2.5" />
                <button type="submit" className="rounded-full bg-[var(--ink)] px-4 py-2 font-semibold text-white">
                  Generate Complaint Draft
                </button>
              </form>
              {complaintDraft && (
                <textarea
                  rows={8}
                  value={complaintDraft}
                  onChange={(e) => setComplaintDraft(e.target.value)}
                  className="w-full rounded-2xl border border-[var(--paper-line)] p-3 font-mono text-xs"
                />
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
