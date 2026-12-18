import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  Info,
  KeyRound,
  ListChecks,
  Loader2,
  Plus,
  ShieldCheck,
  Trash2,
  Wrench,
} from 'lucide-react';
import {
  ACTION_CATEGORY_LABELS,
  INCIDENT_CATEGORY_OPTIONS,
  addRecoveryNoteApi,
  createRecoveryJourneyApi,
  deleteRecoveryJourneyApi,
  getRecoveryJourneyApi,
  listRecoveryJourneysApi,
  updateRecoveryActionStatusApi,
  updateRecoveryJourneyApi,
  validateRecoveryAssessment,
} from '../recoveryService';

const TOKEN_STORAGE_KEY = 'kshemos_auth_token';

function priorityBadgeClass(priority) {
  if (priority === 'critical') return 'border-red-300 bg-red-50 text-red-800';
  if (priority === 'high') return 'border-amber-300 bg-amber-50 text-amber-900';
  if (priority === 'medium') return 'border-blue-200 bg-blue-50 text-blue-900';
  return 'border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink-text)]/70';
}

function statusBadgeClass(status) {
  if (status === 'completed') return 'border-emerald-300 bg-emerald-50 text-emerald-800';
  if (status === 'in_progress') return 'border-amber-300 bg-amber-50 text-amber-900';
  return 'border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink-text)]/75';
}

function formatTimestamp(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function RecoveryJourneyView({ setActiveView }) {
  const [authToken, setAuthToken] = useState(() => {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
    }
    return '';
  });
  const [tokenInput, setTokenInput] = useState(authToken);
  const [showAuthPanel, setShowAuthPanel] = useState(false);

  const [mode, setMode] = useState('landing'); // 'landing' | 'create' | 'detail'
  const [journeys, setJourneys] = useState([]);
  const [activeJourney, setActiveJourney] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Assessment form state
  const [form, setForm] = useState({
    incident_category: 'upi_payment_fraud',
    incident_date: '',
    financial_loss_occurred: true,
    account_or_device_compromised: false,
    official_complaint_submitted: false,
    complaint_reference_number: '',
    follow_up_date: '',
    summary_note: '',
  });

  // Detail filters and editors
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [noteText, setNoteText] = useState('');
  const [noteFollowUpDate, setNoteFollowUpDate] = useState('');
  const [refNumberInput, setRefNumberInput] = useState('');
  const [journeyFollowUpInput, setJourneyFollowUpInput] = useState('');
  const [complaintSubmittedInput, setComplaintSubmittedInput] = useState(false);

  const loadJourneys = useCallback(
    async (tokenOverride = authToken) => {
      const clean = String(tokenOverride || '').trim();
      if (!clean) {
        setJourneys([]);
        return;
      }
      setLoading(true);
      setErrorMsg('');
      try {
        const data = await listRecoveryJourneysApi(clean);
        setJourneys(data.items || []);
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load recovery journeys.');
      } finally {
        setLoading(false);
      }
    },
    [authToken]
  );

  useEffect(() => {
    if (authToken) {
      loadJourneys(authToken);
    }
  }, [authToken, loadJourneys]);

  function syncJourneyToDetail(journey) {
    setActiveJourney(journey);
    setRefNumberInput(journey.complaint_reference_number || '');
    setJourneyFollowUpInput(journey.follow_up_date || '');
    setComplaintSubmittedInput(Boolean(journey.official_complaint_submitted));
    setCategoryFilter('all');
    setMode('detail');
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
    setErrorMsg('');
  }

  function handleDisconnectToken() {
    setTokenInput('');
    setAuthToken('');
    setJourneys([]);
    setActiveJourney(null);
    setMode('landing');
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  }

  async function handleCreateJourney(e) {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    if (!authToken) {
      setErrorMsg('Please connect your KshemOS citizen account token first to save your recovery journey.');
      setShowAuthPanel(true);
      return;
    }

    const check = validateRecoveryAssessment(form);
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }

    setLoading(true);
    try {
      const payload = {
        incident_category: form.incident_category,
        incident_date: form.incident_date || null,
        financial_loss_occurred: Boolean(form.financial_loss_occurred),
        account_or_device_compromised: Boolean(form.account_or_device_compromised),
        official_complaint_submitted: Boolean(form.official_complaint_submitted),
        complaint_reference_number: form.complaint_reference_number.trim() || null,
        follow_up_date: form.follow_up_date || null,
        summary_note: form.summary_note.trim() || null,
      };
      const created = await createRecoveryJourneyApi(payload, authToken);
      await loadJourneys(authToken);
      syncJourneyToDetail(created);
      setSuccessMsg('Personalized recovery plan generated and saved.');
    } catch (err) {
      setErrorMsg(err.message || 'Could not create recovery journey.');
    } finally {
      setLoading(false);
    }
  }

  async function handleOpenJourney(journeyId) {
    setErrorMsg('');
    setSuccessMsg('');
    setLoading(true);
    try {
      const data = await getRecoveryJourneyApi(journeyId, authToken);
      syncJourneyToDetail(data);
    } catch (err) {
      setErrorMsg(err.message || 'Could not load recovery journey.');
    } finally {
      setLoading(false);
    }
  }

  async function handleUpdateActionStatus(actionId, newStatus) {
    if (!activeJourney) return;
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const updated = await updateRecoveryActionStatusApi(
        activeJourney.id,
        actionId,
        newStatus,
        authToken
      );
      syncJourneyToDetail(updated);
      await loadJourneys(authToken);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update action status.');
    }
  }

  async function handleSaveComplaintDetails(e) {
    e.preventDefault();
    if (!activeJourney) return;
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const updated = await updateRecoveryJourneyApi(
        activeJourney.id,
        {
          official_complaint_submitted: complaintSubmittedInput,
          complaint_reference_number: refNumberInput.trim() || null,
          follow_up_date: journeyFollowUpInput || null,
        },
        authToken
      );
      syncJourneyToDetail(updated);
      await loadJourneys(authToken);
      setSuccessMsg('Complaint reference and follow-up details saved.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update journey details.');
    }
  }

  async function handleAddNote(e) {
    e.preventDefault();
    if (!activeJourney) return;
    setErrorMsg('');
    setSuccessMsg('');
    if (!noteText.trim()) {
      setErrorMsg('Please enter a follow-up note before saving.');
      return;
    }
    try {
      const updated = await addRecoveryNoteApi(
        activeJourney.id,
        {
          note_text: noteText.trim(),
          follow_up_date: noteFollowUpDate || null,
        },
        authToken
      );
      setNoteText('');
      setNoteFollowUpDate('');
      syncJourneyToDetail(updated);
      await loadJourneys(authToken);
      setSuccessMsg('Follow-up note added.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save follow-up note.');
    }
  }

  async function handleDeleteJourney(journeyId) {
    setErrorMsg('');
    setSuccessMsg('');
    try {
      await deleteRecoveryJourneyApi(journeyId, authToken);
      if (activeJourney?.id === journeyId) {
        setActiveJourney(null);
        setMode('landing');
      }
      await loadJourneys(authToken);
      setSuccessMsg('Recovery journey deleted.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete recovery journey.');
    }
  }

  const filteredActions = useMemo(() => {
    const actions = activeJourney?.actions || [];
    if (categoryFilter === 'all') return actions;
    return actions.filter((a) => a.category === categoryFilter);
  }, [activeJourney, categoryFilter]);

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div className="space-y-2">
          <div className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
            Citizen Recovery • Action Tracker
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
            Cybercrime Victim Recovery Journey
          </h1>
          <p className="max-w-2xl text-xs sm:text-sm text-[var(--ink-text)]/75 leading-relaxed">
            Step-by-step post-incident recovery guidance, official 1930 / cybercrime.gov.in reporting,
            financial protection, and personal progress tracking.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAuthPanel((v) => !v)}
          className="inline-flex items-center gap-2 self-start rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)]"
        >
          <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
          {authToken ? 'Citizen Account Connected' : 'Connect Citizen Account'}
        </button>
      </div>

      {/* Safety & Privacy Banner */}
      <div className="flex items-start gap-2.5 rounded-2xl border border-[var(--paper-line)] bg-white p-4 text-xs text-[var(--ink-text)]/80 shadow-sm">
        <Info className="h-4 w-4 mt-0.5 shrink-0 text-[var(--navy)]" aria-hidden="true" />
        <span>
          KshemOS provides structured recovery guidance and connects you to official Indian reporting channels.
          It does not guarantee financial recovery or automatically freeze accounts, and will never ask for
          OTPs, UPI PINs, passwords, or CVVs.
        </span>
      </div>

      {/* Optional Auth Panel */}
      {showAuthPanel && (
        <section
          aria-label="Citizen account authentication"
          className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-3"
        >
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-[var(--ink)]">
              Citizen Account Token
            </h2>
            {authToken && (
              <button
                type="button"
                onClick={handleDisconnectToken}
                className="text-xs font-semibold text-red-700 hover:underline"
              >
                Disconnect
              </button>
            )}
          </div>
          <p className="text-xs text-[var(--ink-text)]/70">
            Recovery journeys are private and stored under your authenticated citizen account.
          </p>
          <form onSubmit={handleSaveToken} className="flex flex-col sm:flex-row gap-2">
            <label htmlFor="recovery-auth-token" className="sr-only">
              Bearer access token
            </label>
            <input
              id="recovery-auth-token"
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Paste citizen bearer token"
              className="flex-1 rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm text-[var(--ink)]"
            />
            <button
              type="submit"
              className="rounded-full bg-[var(--navy)] px-5 py-2 text-xs font-semibold text-white"
            >
              Connect
            </button>
          </form>
        </section>
      )}

      {/* Alerts */}
      {errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-red-200 bg-red-50 p-3.5 text-sm text-red-900"
        >
          <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}
      {successMsg && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900"
        >
          <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0 text-emerald-700" aria-hidden="true" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* MODE A: LANDING PAGE */}
      {mode === 'landing' && (
        <div className="space-y-6">
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div className="space-y-1.5">
              <h2 className="font-display text-xl font-semibold text-[var(--ink)]">
                Start or Resume Your Recovery Plan
              </h2>
              <p className="text-sm text-[var(--ink-text)]/70">
                Answer a few safe questions about what happened to receive prioritized actions, official 1930 / NCRP links, and KshemOS tools.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setErrorMsg('');
                setSuccessMsg('');
                setMode('create');
              }}
              className="inline-flex items-center justify-center gap-2 shrink-0 rounded-full bg-[var(--ink)] px-5 py-3 text-sm font-semibold text-white hover:opacity-90"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Start Recovery Journey
            </button>
          </section>

          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-semibold text-[var(--ink)]">
                Your Recovery Journeys
              </h2>
              {authToken && (
                <span className="text-xs font-mono text-[var(--ink-text)]/60">
                  {journeys.length} total
                </span>
              )}
            </div>

            {!authToken ? (
              <p className="text-sm text-[var(--ink-text)]/70">
                Connect your citizen account above to view, resume, or create saved recovery journeys.
              </p>
            ) : loading ? (
              <div className="flex items-center gap-2 text-sm text-[var(--ink-text)]/70">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Loading recovery journeys...
              </div>
            ) : journeys.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[var(--paper-line)] p-8 text-center space-y-2">
                <ListChecks className="mx-auto h-7 w-7 text-[var(--navy)]/60" aria-hidden="true" />
                <p className="text-sm font-semibold text-[var(--ink)]">No recovery journeys yet</p>
                <p className="text-xs text-[var(--ink-text)]/65">
                  Click &ldquo;Start Recovery Journey&rdquo; to generate a personalized step-by-step recovery plan.
                </p>
              </div>
            ) : (
              <ul className="space-y-3">
                {journeys.map((j) => (
                  <li
                    key={j.id}
                    className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
                  >
                    <div className="space-y-1.5 min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-display text-base font-semibold text-[var(--ink)]">
                          {j.incident_category_label}
                        </span>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-mono uppercase ${
                            j.status === 'completed'
                              ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                              : 'border-amber-300 bg-amber-50 text-amber-900'
                          }`}
                        >
                          {j.status}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--ink-text)]/70">
                        <span>
                          {j.completed_actions} / {j.total_actions} actions ({j.progress_percentage}%)
                        </span>
                        {j.complaint_reference_number && (
                          <span className="font-mono">Ref: {j.complaint_reference_number}</span>
                        )}
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" aria-hidden="true" />
                          {formatTimestamp(j.updated_at)}
                        </span>
                      </div>
                      <div className="h-2 w-full max-w-md overflow-hidden rounded-full bg-white border border-[var(--paper-line)]">
                        <div
                          className="h-full bg-[var(--navy)]"
                          style={{ width: `${Math.max(4, j.progress_percentage)}%` }}
                        />
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleOpenJourney(j.id)}
                        className="rounded-full bg-[var(--ink)] px-4 py-2 text-xs font-semibold text-white hover:opacity-90"
                      >
                        Resume Journey
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteJourney(j.id)}
                        aria-label={`Delete ${j.incident_category_label} journey`}
                        className="rounded-full border border-red-200 p-2 text-red-700 hover:bg-red-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {/* MODE B: INCIDENT ASSESSMENT */}
      {mode === 'create' && (
        <section
          aria-label="Incident assessment"
          className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-6"
        >
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-xl font-semibold text-[var(--ink)]">
                Incident Assessment
              </h2>
              <p className="text-xs text-[var(--ink-text)]/70">
                Provide basic details to tailor your recovery plan. Never enter OTPs, PINs, passwords, or CVVs.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setMode('landing')}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Back
            </button>
          </div>

          <form onSubmit={handleCreateJourney} className="space-y-5">
            <div className="space-y-2">
              <label
                htmlFor="recovery-incident-category"
                className="block text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70"
              >
                1. Incident Category
              </label>
              <select
                id="recovery-incident-category"
                value={form.incident_category}
                onChange={(e) => setForm((f) => ({ ...f, incident_category: e.target.value }))}
                className="w-full rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 px-4 py-3 text-sm text-[var(--ink)]"
              >
                {INCIDENT_CATEGORY_OPTIONS.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.label} — {cat.description}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="recovery-incident-date"
                  className="block text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70"
                >
                  2. Approximate Incident Date
                </label>
                <input
                  id="recovery-incident-date"
                  type="date"
                  value={form.incident_date}
                  onChange={(e) => setForm((f) => ({ ...f, incident_date: e.target.value }))}
                  className="w-full rounded-2xl border border-[var(--paper-line)] px-3.5 py-2.5 text-sm text-[var(--ink)]"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="recovery-complaint-ref"
                  className="block text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70"
                >
                  Complaint Reference (If Submitted)
                </label>
                <input
                  id="recovery-complaint-ref"
                  type="text"
                  maxLength={120}
                  value={form.complaint_reference_number}
                  onChange={(e) => setForm((f) => ({ ...f, complaint_reference_number: e.target.value }))}
                  placeholder="e.g. NCRP-2026-XXXXXX"
                  className="w-full rounded-2xl border border-[var(--paper-line)] px-3.5 py-2.5 text-sm text-[var(--ink)]"
                />
              </div>
            </div>

            <div className="space-y-2.5">
              <div className="text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70">
                3. Incident Impact
              </div>
              <label className="flex items-center gap-2.5 text-sm text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={form.financial_loss_occurred}
                  onChange={(e) => setForm((f) => ({ ...f, financial_loss_occurred: e.target.checked }))}
                  className="h-4 w-4 rounded"
                />
                Financial loss occurred (money debited or transferred)
              </label>
              <label className="flex items-center gap-2.5 text-sm text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={form.account_or_device_compromised}
                  onChange={(e) => setForm((f) => ({ ...f, account_or_device_compromised: e.target.checked }))}
                  className="h-4 w-4 rounded"
                />
                An online account, SIM, or device may be compromised
              </label>
              <label className="flex items-center gap-2.5 text-sm text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={form.official_complaint_submitted}
                  onChange={(e) => setForm((f) => ({ ...f, official_complaint_submitted: e.target.checked }))}
                  className="h-4 w-4 rounded"
                />
                Official complaint already submitted (1930 or cybercrime.gov.in)
              </label>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="recovery-summary-note"
                className="block text-xs font-mono uppercase tracking-[0.2em] font-semibold text-[var(--ink-text)]/70"
              >
                Brief Summary (Optional — do not include passwords, OTPs, or PINs)
              </label>
              <textarea
                id="recovery-summary-note"
                rows={3}
                maxLength={500}
                value={form.summary_note}
                onChange={(e) => setForm((f) => ({ ...f, summary_note: e.target.value }))}
                placeholder="e.g. Received a fake KYC SMS link and noticed an unauthorized UPI debit."
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3.5 text-sm text-[var(--ink)]"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-full bg-[var(--ink)] px-6 py-3 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
            >
              {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              Generate Personalized Recovery Plan
            </button>
          </form>
        </section>
      )}

      {/* MODE C & D: RECOVERY DASHBOARD & JOURNEY DETAILS */}
      {mode === 'detail' && activeJourney && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setMode('landing')}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--ink)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              All Recovery Journeys
            </button>
            <span className="text-xs font-mono text-[var(--ink-text)]/60">
              ID: {activeJourney.id}
            </span>
          </div>

          {/* Progress Overview Card */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <div className="text-xs font-mono uppercase tracking-[0.2em] text-[var(--saffron)]">
                  {activeJourney.incident_category_label}
                </div>
                <h2 className="font-display text-2xl font-bold text-[var(--ink)]">
                  Recovery Progress Dashboard
                </h2>
              </div>
              <div className="sm:text-right">
                <div className="font-display text-3xl font-bold text-[var(--ink)]">
                  {activeJourney.progress_percentage}%
                </div>
                <div className="text-xs text-[var(--ink-text)]/65">
                  {activeJourney.completed_actions} of {activeJourney.total_actions} actions completed
                </div>
              </div>
            </div>

            <div
              role="progressbar"
              aria-valuenow={activeJourney.progress_percentage}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Recovery progress"
              className="h-3 w-full overflow-hidden rounded-full bg-[var(--paper)] border border-[var(--paper-line)]"
            >
              <div
                className="h-full bg-emerald-600 transition-all duration-300"
                style={{ width: `${Math.max(3, activeJourney.progress_percentage)}%` }}
              />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3">
                <div className="font-display text-xl font-bold text-emerald-700">
                  {activeJourney.completed_actions}
                </div>
                <div className="text-xs text-[var(--ink-text)]/70">Completed</div>
              </div>
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3">
                <div className="font-display text-xl font-bold text-amber-700">
                  {activeJourney.in_progress_actions}
                </div>
                <div className="text-xs text-[var(--ink-text)]/70">In Progress</div>
              </div>
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3">
                <div className="font-display text-xl font-bold text-[var(--ink)]">
                  {activeJourney.pending_actions}
                </div>
                <div className="text-xs text-[var(--ink-text)]/70">Pending</div>
              </div>
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3">
                <div className="font-display text-xl font-bold text-red-700">
                  {activeJourney.high_priority_remaining}
                </div>
                <div className="text-xs text-[var(--ink-text)]/70">High-Priority Left</div>
              </div>
            </div>

            {activeJourney.latest_activity && (
              <div className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/60 p-3.5 text-xs text-[var(--ink-text)]/80 flex items-center justify-between gap-2">
                <span>
                  <strong>Latest activity:</strong> {activeJourney.latest_activity.title}
                </span>
                <span className="font-mono shrink-0">
                  {formatTimestamp(activeJourney.latest_activity.timestamp)}
                </span>
              </div>
            )}
          </section>

          {/* Category Filter + Action Cards */}
          <section className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setCategoryFilter('all')}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold ${
                  categoryFilter === 'all'
                    ? 'border-[var(--ink)] bg-[var(--ink)] text-white'
                    : 'border-[var(--paper-line)] bg-white text-[var(--ink)]'
                }`}
              >
                All Actions ({activeJourney.total_actions})
              </button>
              {Object.entries(ACTION_CATEGORY_LABELS).map(([key, label]) => {
                const count = (activeJourney.actions || []).filter((a) => a.category === key).length;
                if (count === 0) return null;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setCategoryFilter(key)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold ${
                      categoryFilter === key
                        ? 'border-[var(--ink)] bg-[var(--ink)] text-white'
                        : 'border-[var(--paper-line)] bg-white text-[var(--ink)]'
                    }`}
                  >
                    {label} ({count})
                  </button>
                );
              })}
            </div>

            <div className="space-y-4">
              {filteredActions.map((action) => (
                <article
                  key={action.id}
                  className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4"
                >
                  <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase ${priorityBadgeClass(action.priority)}`}
                        >
                          {action.priority} priority
                        </span>
                        <span className="rounded-full border border-[var(--paper-line)] bg-[var(--paper)] px-2.5 py-0.5 text-[11px] font-mono text-[var(--ink-text)]/75">
                          {ACTION_CATEGORY_LABELS[action.category] || action.category}
                        </span>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase ${statusBadgeClass(action.status)}`}
                        >
                          {action.status.replace('_', ' ')}
                        </span>
                      </div>
                      <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                        {action.title}
                      </h3>
                      <p className="text-sm text-[var(--ink-text)]/75">{action.description}</p>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      {['pending', 'in_progress', 'completed'].map((st) => (
                        <button
                          key={st}
                          type="button"
                          onClick={() => handleUpdateActionStatus(action.id, st)}
                          className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize ${
                            action.status === st
                              ? 'border-[var(--navy)] bg-[var(--navy)] text-white'
                              : 'border-[var(--paper-line)] bg-white text-[var(--ink)] hover:border-[var(--navy)]'
                          }`}
                        >
                          {st.replace('_', ' ')}
                        </button>
                      ))}
                    </div>
                  </div>

                  <ol className="list-decimal list-inside space-y-1 text-xs sm:text-sm text-[var(--ink)]/90 bg-[var(--paper)]/50 rounded-2xl p-4">
                    {(action.steps || []).map((step) => (
                      <li key={step}>{step}</li>
                    ))}
                  </ol>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {action.official_resource_url && (
                        <a
                          href={action.official_resource_url}
                          target={action.official_resource_url.startsWith('http') ? '_blank' : undefined}
                          rel={action.official_resource_url.startsWith('http') ? 'noopener noreferrer' : undefined}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--navy)]/30 bg-[var(--navy)]/5 px-3.5 py-1.5 text-xs font-semibold text-[var(--navy)] hover:bg-[var(--navy)]/10"
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          {action.official_resource_label || 'Official Resource'}
                        </a>
                      )}
                      {action.kshemos_view_key && setActiveView && (
                        <button
                          type="button"
                          onClick={() => setActiveView(action.kshemos_view_key)}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--saffron)]/40 bg-[var(--saffron)]/10 px-3.5 py-1.5 text-xs font-semibold text-[var(--ink)] hover:bg-[var(--saffron)]/20"
                        >
                          <Wrench className="h-3.5 w-3.5 text-[var(--saffron)]" aria-hidden="true" />
                          {action.kshemos_tool_label || 'Open KshemOS Tool'}
                        </button>
                      )}
                    </div>

                    {action.completed_at && (
                      <span className="inline-flex items-center gap-1 text-xs font-mono text-emerald-800">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        Completed {formatTimestamp(action.completed_at)}
                      </span>
                    )}
                  </div>
                </article>
              ))}
            </div>
          </section>

          {/* Complaint Reference, Follow-up Notes & Timeline */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[var(--navy)]" aria-hidden="true" />
                <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                  Official Complaint Reference
                </h3>
              </div>
              <form onSubmit={handleSaveComplaintDetails} className="space-y-3">
                <label className="flex items-center gap-2 text-sm text-[var(--ink)]">
                  <input
                    type="checkbox"
                    checked={complaintSubmittedInput}
                    onChange={(e) => setComplaintSubmittedInput(e.target.checked)}
                    className="h-4 w-4 rounded"
                  />
                  Official complaint submitted (1930 / cybercrime.gov.in)
                </label>
                <div className="space-y-1">
                  <label htmlFor="detail-complaint-ref" className="text-xs font-mono text-[var(--ink-text)]/70">
                    Acknowledgement / Reference Number
                  </label>
                  <input
                    id="detail-complaint-ref"
                    type="text"
                    maxLength={120}
                    value={refNumberInput}
                    onChange={(e) => setRefNumberInput(e.target.value)}
                    placeholder="Enter 1930 / NCRP acknowledgement number"
                    className="w-full rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="detail-followup-date" className="text-xs font-mono text-[var(--ink-text)]/70">
                    Next Follow-Up Date
                  </label>
                  <input
                    id="detail-followup-date"
                    type="date"
                    value={journeyFollowUpInput}
                    onChange={(e) => setJourneyFollowUpInput(e.target.value)}
                    className="w-full rounded-2xl border border-[var(--paper-line)] px-3.5 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-full bg-[var(--navy)] px-5 py-2 text-xs font-semibold text-white"
                >
                  Save Reference Details
                </button>
              </form>
            </section>

            <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
              <div className="flex items-center gap-2">
                <Calendar className="h-4 w-4 text-[var(--saffron)]" aria-hidden="true" />
                <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
                  Follow-Up Notes
                </h3>
              </div>
              <form onSubmit={handleAddNote} className="space-y-2.5">
                <label htmlFor="recovery-note-input" className="sr-only">
                  Add follow-up note
                </label>
                <textarea
                  id="recovery-note-input"
                  rows={2}
                  maxLength={1000}
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="Record bank call reference, officer update, or next step..."
                  className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="date"
                    aria-label="Optional follow-up reminder date"
                    value={noteFollowUpDate}
                    onChange={(e) => setNoteFollowUpDate(e.target.value)}
                    className="rounded-2xl border border-[var(--paper-line)] px-3 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    className="rounded-full bg-[var(--ink)] px-4 py-1.5 text-xs font-semibold text-white"
                  >
                    Add Note
                  </button>
                </div>
              </form>

              {(activeJourney.notes || []).length === 0 ? (
                <p className="text-xs text-[var(--ink-text)]/65">No follow-up notes added yet.</p>
              ) : (
                <ul className="space-y-2 max-h-48 overflow-y-auto">
                  {activeJourney.notes.map((n) => (
                    <li
                      key={n.id}
                      className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3 text-xs space-y-1"
                    >
                      <p className="text-[var(--ink)]">{n.note_text}</p>
                      <div className="text-[11px] font-mono text-[var(--ink-text)]/55">
                        {formatTimestamp(n.created_at)}
                        {n.follow_up_date ? ` • Follow-up: ${n.follow_up_date}` : ''}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* Recovery Timeline */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-3">
            <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
              Recovery Timeline
            </h3>
            <ul className="divide-y divide-[var(--paper-line)]">
              {(activeJourney.timeline || []).map((ev, idx) => (
                <li key={`${ev.event_type}-${idx}`} className="py-2.5 flex flex-col sm:flex-row sm:justify-between gap-1 text-xs">
                  <div>
                    <span className="font-semibold text-[var(--ink)]">{ev.title}</span>
                    {ev.detail && <span className="text-[var(--ink-text)]/70"> — {ev.detail}</span>}
                  </div>
                  <span className="font-mono text-[var(--ink-text)]/55 shrink-0">
                    {formatTimestamp(ev.timestamp)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
