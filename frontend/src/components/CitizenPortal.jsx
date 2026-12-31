import { useEffect, useState } from 'react';
import { Loader2, CheckCircle2 } from 'lucide-react';

import RiskGauge from './RiskGauge';
import { validateCitizenReport } from '../citizenReportValidation.js';
import {
  formatReportReceiptText,
  getReportReceiptFilename,
} from '../reportReceiptFormatter.js';
import {
  clearScamCheckHistory,
  loadScamCheckHistory,
  recordScamCheckSummary,
} from '../scamCheckHistory.js';

import { REGIONS } from '../incidentDashboard';
import {
  loadJson,
  saveJson,
  deleteJson,
  getSecureDraftWriteStatus,
  retryFailedSecureDraftWrites,
  SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
} from '../secureDraftStore.js';

import {
  analyzeScamTranscript,
  scanCurrencyImage,
  askCitizenAssistant,
  submitCitizenReport,
  syncCitizenReport,
  sendReportConfirmationEmail,
} from '../api';

const LANGUAGES = [
  'English',
  'Hindi',
  'Bengali',
  'Tamil',
  'Telugu',
  'Marathi',
  'Kannada',
];

const SAMPLE_CASES = [
  {
    id: 'digital-arrest',
    label: 'Digital arrest',
    transcript:
      'This is the CBI. A parcel with your [Aadhaar Redacted] has been seized. You are under digital arrest, do not disconnect this call, and transfer the verification amount immediately or a warrant will be issued.',
    claim: 'CBI officer',
  },
  {
    id: 'courier-fraud',
    label: 'Fake courier',
    transcript:
      'We are from the customs office. Your parcel has illegal items and you must pay the fee now or your account will be frozen.',
    claim: 'customs officer',
  },
  {
    id: 'bank-otp',
    label: 'Bank OTP scam',
    transcript:
      'Your bank account is under review. Share the OTP now to verify your identity and avoid suspension.',
    claim: 'bank officer',
  },
  {
    id: 'benign',
    label: 'Benign call',
    transcript:
      'I am calling to confirm your loan appointment for tomorrow afternoon. Please bring your documents to the branch.',
    claim: 'bank officer',
  },
];

const SAMPLE_TRANSCRIPT = SAMPLE_CASES[0].transcript;

function SectionCard({ eyebrow, title, children }) {
  return (
    <div className="bg-white border border-[var(--paper-line)] rounded-2xl p-6 shadow-sm">
      <div className="text-xs font-mono uppercase tracking-widest text-[var(--saffron)] mb-1">
        {eyebrow}
      </div>

      <h2 className="font-display text-xl font-semibold mb-4">
        {title}
      </h2>

      {children}
    </div>
  );
}

function ScamCheck() {
  const [transcript, setTranscript] = useState(SAMPLE_TRANSCRIPT);
  const [claim, setClaim] = useState('CBI officer');
  const [result, setResult] = useState(null);
  const [checkHistory, setCheckHistory] = useState(() => loadScamCheckHistory());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    try {
      const stored = sessionStorage.getItem('kshemos_demo_prefill');
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed.transcript) setTranscript(parsed.transcript);
        if (parsed.claim) setClaim(parsed.claim);
        sessionStorage.removeItem('kshemos_demo_prefill');
      }
    } catch {
      // Ignore storage access errors
    }
  }, []);

  async function run() {
    setLoading(true);
    setError(null);

    try {
      const res = await analyzeScamTranscript({
        transcript,
        callerClaimsToBe: claim,
      });

      setResult(res);
      setCheckHistory((prev) => recordScamCheckSummary(prev, res, claim));
      await deleteJson(INCIDENT_DRAFT_KEY);
    } catch (e) {
      setError(e.message || 'Unable to analyze this call.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <SectionCard
      eyebrow="Digital Arrest Agent"
      title="Is this call a scam?"
    >
      <p className="text-sm text-[var(--ink-text)]/70 mb-3">
        Paste the call transcript (or what you remember of it). We'll score
        it in real time — this never asks you for an OTP, password, or bank
        details.
      </p>

      <div className="flex flex-wrap gap-2 mb-3">
        {SAMPLE_CASES.map((sample) => (
          <button
            key={sample.id}
            type="button"
            aria-pressed={transcript === sample.transcript}
            onClick={() => {
              setTranscript(sample.transcript);
              setClaim(sample.claim);
              setResult(null);
              setError(null);
            }}
            className="rounded-full border border-[var(--paper-line)] px-3 py-1.5 text-xs font-semibold text-[var(--ink)] hover:border-[var(--saffron)] min-h-[36px] inline-flex items-center justify-center focus-visible:ring-2 focus-visible:ring-[var(--saffron)]"
          >
            {sample.label}
          </button>
        ))}
      </div>

      <textarea
        id="citizen-call-transcript"
        disabled={loading}
        aria-label="Paste the suspicious call transcript"
        className="w-full h-28 rounded-lg border border-[var(--paper-line)] p-3 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] disabled:opacity-50 disabled:cursor-not-allowed"
        value={transcript}
        onChange={(e) => setTranscript(e.target.value)}
        placeholder="Paste the suspicious call transcript..."
      />

      <input
        id="citizen-caller-claim"
        disabled={loading}
        aria-label="Caller claimed identity"
        className="w-full mt-2 rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] disabled:opacity-50 disabled:cursor-not-allowed"
        placeholder="Caller claims to be (e.g. CBI officer)"
        value={claim}
        onChange={(e) => setClaim(e.target.value)}
      />

      <button
        type="button"
        onClick={run}
        disabled={loading || !transcript.trim()}
        aria-busy={loading}
        aria-label={loading ? 'Analyzing call transcript...' : 'Check this call'}
        className="mt-3 bg-[var(--ink)] hover:opacity-90 text-white rounded-full px-5 py-2.5 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer min-h-[44px] inline-flex items-center justify-center gap-2 focus-visible:ring-2 focus-visible:ring-[var(--saffron)] transition-all"
      >
        {loading ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin text-white" aria-hidden="true" />
            <span>Analyzing…</span>
          </>
        ) : (
          <span>Check this call</span>
        )}
      </button>

      {error && (
        <p className="text-sm text-[var(--alert)] mt-2">
          {error}
        </p>
      )}

      {result && (
        <div className="mt-5 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4 shadow-sm">
          <div className="flex flex-col md:flex-row gap-5 items-start">
            <RiskGauge
              score={result.risk_score}
              band={result.risk_band}
            />

            <div className="flex-1 text-sm">
              <div className="mb-2 inline-flex items-center rounded-full border border-[var(--saffron)]/25 bg-[var(--saffron)]/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] text-[var(--saffron)]">
                {result.risk_band} risk assessment
              </div>

              <p className="font-semibold mb-1">
                {result.recommendation}
              </p>

              <p className="text-[var(--ink-text)]/70 mb-3">
                {result.explanation}
              </p>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-[var(--paper-line)] bg-white p-3">
                  <div className="text-xs font-mono uppercase tracking-[0.2em] text-[var(--ink-text)]/50 mb-2">
                    Evidence summary
                  </div>

                  <ul className="space-y-1 text-[var(--ink-text)]/80">
                    {(result.matched_patterns || []).map((p) => (
                      <li key={p} className="text-sm">
                        • {p}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-xl border border-[var(--paper-line)] bg-white p-3">
                  <div className="text-xs font-mono uppercase tracking-[0.2em] text-[var(--ink-text)]/50 mb-2">
                    Score breakdown
                  </div>

                  <ul className="space-y-1 text-[var(--ink-text)]/80">
                    <li className="text-sm">
                      Threats: {result.evidence?.score_breakdown?.threat ?? 0}
                    </li>
                    <li className="text-sm">
                      Urgency: {result.evidence?.score_breakdown?.urgency ?? 0}
                    </li>
                    <li className="text-sm">
                      Secrecy: {result.evidence?.score_breakdown?.secrecy ?? 0}
                    </li>
                    <li className="text-sm">
                      Payment: {result.evidence?.score_breakdown?.payment ?? 0}
                    </li>
                    <li className="text-sm">
                      Pattern strength:{' '}
                      {result.evidence?.score_breakdown?.pattern_strength ?? 0}
                    </li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {checkHistory.length > 0 && (
        <details className="mt-4 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] p-3 text-xs">
          <summary className="cursor-pointer font-semibold text-[var(--ink)]">
            Recent checks ({checkHistory.length})
          </summary>
          <div className="mt-2 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[var(--ink-text)]/70">
              <span>Stored locally in this browser (scores only — never transcripts or personal details).</span>
              <button
                type="button"
                onClick={() => setCheckHistory(clearScamCheckHistory())}
                className="rounded-lg border border-[var(--paper-line)] bg-white px-2.5 py-1 font-semibold text-[var(--alert)] hover:bg-red-50"
              >
                Clear history
              </button>
            </div>
            <ul className="space-y-1.5">
              {checkHistory.map((entry) => (
                <li
                  key={entry.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--paper-line)] bg-white px-3 py-2"
                >
                  <span className="font-semibold text-[var(--ink)]">{entry.claimLabel}</span>
                  <span className="font-mono uppercase text-[var(--saffron)]">
                    {entry.riskScore}/100 ({entry.riskBand})
                  </span>
                  <span className="text-[var(--ink-text)]/60">
                    {entry.matchedCount} signals
                  </span>
                  <span className="text-[var(--ink-text)]/50">
                    {new Date(entry.checkedAt).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </details>
      )}
    </SectionCard>
  );
}

function CurrencyScanner() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  function onFile(e) {
    const f = e.target.files?.[0];

    if (!f) return;

    if (preview) {
      URL.revokeObjectURL(preview);
    }

    setFile(f);
    setPreview(URL.createObjectURL(f));
    setResult(null);
    setError(null);
    e.target.value = "";
  }

  async function run() {
    if (!file) return;

    setLoading(true);
    setError(null);

    try {
      const res = await scanCurrencyImage(file);
      setResult(res);
      await deleteJson(INCIDENT_DRAFT_KEY);
    } catch (e) {
      setError(e.message || 'Unable to scan this image.');
    } finally {
      setLoading(false);
    }
  }

  const verdictColor =
    result?.verdict === 'likely_genuine'
      ? 'var(--safe)'
      : result?.verdict === 'suspicious'
        ? 'var(--alert)'
        : 'var(--caution)';

  return (
    <SectionCard
      eyebrow="Counterfeit Currency Agent"
      title="Scan a note before you accept it"
    >
      <div className="flex flex-col sm:flex-row gap-4 items-start">
        <label className="border-2 border-dashed border-[var(--paper-line)] rounded-xl p-4 text-sm text-center cursor-pointer w-full sm:w-40 h-32 flex items-center justify-center hover:border-[var(--saffron)]">
          {preview ? (
            <img
              src={preview}
              alt="Uploaded note"
              className="max-h-full max-w-full object-contain rounded"
            />
          ) : (
            'Upload photo'
          )}

          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            aria-label="Upload currency note image to scan"
            className="hidden"
            onChange={onFile}
          />
        </label>

        <div className="flex-1">
          <button
            type="button"
            onClick={run}
            disabled={!file || loading}
            aria-busy={loading}
            aria-label={loading ? 'Scanning currency note...' : 'Scan note'}
            className="bg-[var(--ink)] hover:opacity-90 text-white rounded-full px-5 py-2.5 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer min-h-[44px] inline-flex items-center justify-center gap-2 focus-visible:ring-2 focus-visible:ring-[var(--saffron)] transition-all"
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin text-white" aria-hidden="true" />
                <span>Scanning…</span>
              </>
            ) : (
              <span>Scan note</span>
            )}
          </button>

          {error && (
            <p className="text-sm text-[var(--alert)] mt-2">
              {error}
            </p>
          )}

          {result && (
            <div className="mt-3 text-sm space-y-3">
              <div
                className="inline-block font-display font-semibold uppercase text-xs px-3 py-1 rounded-full"
                style={{
                  color: verdictColor,
                  border: `1px solid ${verdictColor}`,
                }}
              >
                {(result.verdict || 'unknown').replace(/_/g, ' ')}
              </div>

              {(result.analysis_status === 'insufficient_image_quality' || result.quality_status === 'needs_retake') && (
                <div role="alert" className="rounded-lg border border-[var(--caution)] p-3 space-y-2">
                  <p className="font-semibold">Image quality insufficient — please recapture</p>
                  <p>This image cannot support a reliable assessment. No authenticity determination was made.</p>
                  <ol className="list-decimal pl-5 space-y-1">
                    {(result.recapture_guidance?.length ? result.recapture_guidance : [
                      'Use even lighting, keep the camera steady, and include the entire note.',
                    ]).map((step) => <li key={step}>{step}</li>)}
                  </ol>
                  <label className="inline-flex cursor-pointer rounded-lg bg-[var(--ink)] px-4 py-2 text-white font-semibold focus-within:ring-2 focus-within:ring-[var(--saffron)]">
                    Take or choose another photo
                    <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="sr-only" aria-label="Recapture currency note image" onChange={onFile} />
                  </label>
                </div>
              )}
              <div>
                <p className="font-semibold text-[var(--ink)]">
                  Image quality:{' '}
                  {(result.quality_status || 'unknown').replace(/_/g, ' ')}
                </p>

                {Object.keys(result.quality_checks || {}).length > 0 && (
                  <ul className="list-disc list-inside space-y-0.5 text-[var(--ink-text)]/80 mt-1">
                    {Object.entries(result.quality_checks).map(([key, value]) => (
                      <li key={key}>
                        {key.replace(/_/g, ' ')}: {value ? 'Passed' : 'Needs attention'}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p className="font-semibold text-[var(--ink)]">
                  Analysis reasons
                </p>
                <ul className="list-disc list-inside space-y-0.5 text-[var(--ink-text)]/80 mt-1">
                  {(result.reasons || []).map((reason, index) => (
                    <li key={`${index}-${reason}`}>{reason}</li>
                  ))}
                </ul>
              </div>

              <div className="text-xs text-[var(--ink-text)]/70 space-y-1">
                <p>
                  Model version: {result.model_version || 'Unknown'}
                </p>
                <p>
                  Analysis status:{' '}
                  {(result.analysis_status || 'Unknown').replace(/_/g, ' ')}
                </p>
              </div>

              <p className="rounded-lg border border-[var(--caution)]/40 bg-[var(--caution)]/10 p-3 text-sm text-[var(--ink-text)]">
                <strong>Important:</strong> This scan checks image quality only
                when an authenticity model is unavailable. It does not confirm
                whether the currency note is genuine or counterfeit. Do not
                rely on this result alone. For verification, consult an
                authorized bank or financial institution.
              </p>
            </div>
          )}
        </div>
      </div>
    </SectionCard>
  );
}

function Assistant() {
  const [question, setQuestion] = useState('');
  const [language, setLanguage] = useState('English');
  const [answer, setAnswer] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function run() {
    if (!question.trim()) return;

    setLoading(true);
    setError(null);

    try {
      const res = await askCitizenAssistant({
        question,
        language,
      });

      setAnswer(res.answer);
    } catch (e) {
      setError(e.message || 'Unable to get an answer.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <SectionCard
      eyebrow="Citizen Assistant"
      title="Ask in your own language"
    >
      <div className="flex flex-col sm:flex-row gap-2 mb-2">
        <select
          disabled={loading}
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          aria-label="Select assistant language"
          className="rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {LANGUAGES.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>

        <input
          disabled={loading}
          className="flex-1 rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed"
          placeholder="e.g. Is a video call from 'income tax department' normal?"
          aria-label="Question for citizen assistant"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />

        <button
          type="button"
          onClick={run}
          disabled={loading || !question.trim()}
          aria-busy={loading}
          aria-label={loading ? 'Submitting question to assistant...' : 'Ask citizen assistant'}
          className="bg-[var(--ink)] hover:opacity-90 text-white rounded-full px-5 py-2.5 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer min-h-[44px] inline-flex items-center justify-center gap-2 focus-visible:ring-2 focus-visible:ring-[var(--saffron)] transition-all"
        >
          {loading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin text-white" aria-hidden="true" />
              <span>Asking…</span>
            </>
          ) : (
            <span>Ask</span>
          )}
        </button>
      </div>

      {error && (
        <p className="text-sm text-[var(--alert)] mt-2">
          {error}
        </p>
      )}

      {answer && (
        <p className="text-sm whitespace-pre-line bg-[var(--paper)] rounded-lg p-3 border border-[var(--paper-line)]">
          {answer}
        </p>
      )}
    </SectionCard>
  );
}

const INCIDENT_DRAFT_KEY = 'kshemos.citizen-incident-draft.v1';

function ReportForm({ addReport }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [emailConsent, setEmailConsent] = useState(false);
  const [category, setCategory] = useState('scam_call');
  const [description, setDescription] = useState('');
  const [language] = useState('English');
  const [region, setRegion] = useState('');
  const [submission, setSubmission] = useState(null);
  const { result, metadata: submittedMetadata, referenceStatus } = submission ?? {};
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [emailStatus, setEmailStatus] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [draftReady, setDraftReady] = useState(false);
  const [draftWriteStatus, setDraftWriteStatus] = useState(() =>
    getSecureDraftWriteStatus([INCIDENT_DRAFT_KEY]),
  );

  useEffect(() => {
    const refreshDraftWriteStatus = () => {
      setDraftWriteStatus(getSecureDraftWriteStatus([INCIDENT_DRAFT_KEY]));
    };
    window.addEventListener(
      SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
      refreshDraftWriteStatus,
    );
    return () => {
      window.removeEventListener(
        SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
        refreshDraftWriteStatus,
      );
    };
  }, []);

  useEffect(() => {
    let active = true;

    loadJson(INCIDENT_DRAFT_KEY, null).then((draft) => {
      if (!active) return;

      if (draft && typeof draft === 'object' && !Array.isArray(draft)) {
        const valid = typeof draft.name === 'string'
          && typeof draft.email === 'string'
          && typeof draft.description === 'string'
          && typeof draft.region === 'string'
          && ['scam_call', 'counterfeit', 'fraud_tx', 'other'].includes(draft.category);

        if (valid) {
          setName(draft.name.slice(0, 100));
          setEmail(draft.email.slice(0, 254));
          setEmailConsent(draft.emailConsent === true);
          setCategory(draft.category);
          setDescription(draft.description.slice(0, 2000));
          setRegion(REGIONS.includes(draft.region) ? draft.region : '');
        } else {
          deleteJson(INCIDENT_DRAFT_KEY);
        }
      }

      setDraftReady(true);
    }).catch(() => {
      if (active) setDraftReady(true);
    });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!draftReady || result) return undefined;

    const hasContent = name || email || description || region;

    const timer = setTimeout(() => {
      if (hasContent) {
        saveJson(INCIDENT_DRAFT_KEY, {
          name,
          email,
          emailConsent,
          category,
          description,
          region,
          updatedAt: Date.now(),
        });
      } else {
        deleteJson(INCIDENT_DRAFT_KEY);
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [draftReady, name, email, emailConsent, category, description, region, result]);

  async function handleRetryDraftWrite() {
    await retryFailedSecureDraftWrites([INCIDENT_DRAFT_KEY]);
    setDraftWriteStatus(getSecureDraftWriteStatus([INCIDENT_DRAFT_KEY]));
  }

  function resetForm() {
    deleteJson(INCIDENT_DRAFT_KEY);
    setName('');
    setEmail('');
    setEmailConsent(false);
    setCategory('scam_call');
    setDescription('');
    setRegion('');
    setSubmission(null);
    setError(null);
    setEmailStatus(null);
    setFieldErrors({});
  }

  async function submit() {
    const validationErrors = validateCitizenReport({
      name,
      email,
      category,
      region,
      description,
    });

    setFieldErrors(validationErrors);

    if (Object.keys(validationErrors).length > 0) {
      setError('Please correct the highlighted fields before submitting.');
      return;
    }

    setLoading(true);
    setError(null);
    setEmailStatus(null);
    setSubmission(null);
    try {
      const metadata = { region, category };
      const res = await submitCitizenReport({ reporter_name: name, language, description, ...metadata });
      if (!res?.report_id && !res?.pending) throw new Error('The server could not confirm this report.');
      setSubmission({ result: res, metadata });
      await deleteJson(INCIDENT_DRAFT_KEY);
      const receipt = {
        trackingToken: res.trackingToken,
        report_id: res.report_id,
        status: res.status,
        timeline: res.timeline,
        pending: res.pending,
      };
      addReport({ category, submitted_at: res.submitted_at || Date.now(), ...receipt });

      if (res.pending) {
        setEmailStatus(null);
      } else if (email.trim() && emailConsent) {
        try {
          const emailResponse = await sendReportConfirmationEmail({
            reportId: res.report_id,
            recipientEmail: email,
            category,
            submittedAt: res.submitted_at,
          });
          setEmailStatus(emailResponse);
        } catch (emailError) {
          setEmailStatus({
            success: false,
            message: emailError.message || 'Report submitted, but confirmation email could not be sent.',
          });
        }
      } else {
        setEmailStatus({
          success: false,
          message: email.trim()
            ? 'Confirmation email not sent because consent was not provided.'
            : 'No email entered. Confirmation email not sent.',
        });
      }
    } catch (e) {
      setError(e.message || 'Unable to submit your report. Please try again.');
    } finally {
      setLoading(false);
    }
  }

  function setReferenceStatus(message) {
    // A clipboard write can finish after a reset or a new submission.
    setSubmission((current) => current?.result === result
      ? { ...current, referenceStatus: message }
      : current);
  }

  async function copyReportReference() {
    if (!result?.report_id) return;
    try {
      await navigator.clipboard.writeText(result.report_id);
      setReferenceStatus('Report reference copied!');
    } catch {
      setReferenceStatus('Unable to copy. Please copy the reference manually.');
    }
  }

  function downloadReportReference() {
    if (!result?.report_id) return;
    const file = new Blob([`KshemOS Report Reference: ${result.report_id}`], { type: 'text/plain' });
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${result.report_id}.txt`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function copyReportSummary() {
    const summary = formatReportReceiptText(result, submittedMetadata);
    if (!summary) return;
    try {
      await navigator.clipboard.writeText(summary);
      setReferenceStatus('Copied!');
    } catch {
      setReferenceStatus('Unable to copy summary. Please select and copy it manually.');
    }
  }

  function downloadReportSummary() {
    const summary = formatReportReceiptText(result, submittedMetadata);
    if (!summary) return;
    const file = new Blob([summary], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = getReportReceiptFilename(result?.report_id);
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <SectionCard eyebrow="Zero-Click Reporting" title="File a report">
      {draftWriteStatus.status !== 'saved' && (
        <div
          role={draftWriteStatus.status === 'failed' ? 'alert' : 'status'}
          className={`mb-3 rounded-lg border p-3 text-sm ${
            draftWriteStatus.status === 'failed'
              ? 'border-red-300 bg-red-50 text-red-800'
              : 'border-amber-300 bg-amber-50 text-amber-900'
          }`}
        >
          <p>
            {draftWriteStatus.status === 'failed'
              ? draftWriteStatus.category === 'quota'
                ? 'Encrypted draft storage is full. Free browser storage, keep this page open, and retry. Existing drafts were not deleted; the latest changes may only be in memory.'
                : 'Encrypted draft storage failed. Check browser storage availability, keep this page open, and retry. Existing drafts were not deleted; the latest changes may only be in memory.'
              : draftWriteStatus.status === 'memory_only'
                ? 'Encrypted draft storage is unavailable. This report draft exists only for this page session and may be lost when it closes.'
                : 'Saving your encrypted report draft. Keep this page open until the write completes.'}
          </p>
          {draftWriteStatus.status === 'failed' && (
            <button
              type="button"
              onClick={handleRetryDraftWrite}
              className="mt-2 rounded bg-red-700 px-3 py-1.5 font-semibold text-white hover:bg-red-600"
            >
              Retry encrypted save
            </button>
          )}
        </div>
      )}
      <div className="grid sm:grid-cols-2 gap-3 mb-2">
        <input disabled={loading} className="rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed" placeholder="Your name" aria-label="Your full name" value={name} maxLength={100} aria-invalid={Boolean(fieldErrors.name)} onChange={(e) => { setName(e.target.value); setFieldErrors((prev) => ({ ...prev, name: "" })); }} />{fieldErrors.name && <p role="alert" className="text-xs text-red-600">{fieldErrors.name}</p>}
        <input disabled={loading} className="rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed" placeholder="Your email for confirmation" aria-label="Your email address for confirmation" type="email" value={email} aria-invalid={Boolean(fieldErrors.email)} onChange={(e) => { setEmail(e.target.value); setFieldErrors((prev) => ({ ...prev, email: "" })); }} />{fieldErrors.email && <p role="alert" className="text-xs text-red-600">{fieldErrors.email}</p>}
      </div>

      <label className="flex items-start gap-2 text-sm mt-2">
        <input type="checkbox" checked={emailConsent} disabled={loading} onChange={(e) => setEmailConsent(e.target.checked)} className="mt-1" />
        <span>I agree to receive a confirmation email about this report. My email address will only be used for this confirmation.</span>
      </label>

      <div className="grid sm:grid-cols-2 gap-3 mb-2 mt-3">
        <select disabled={loading} value={category} onChange={(e) => { setCategory(e.target.value); setFieldErrors((prev) => ({ ...prev, category: "" })); }} aria-invalid={Boolean(fieldErrors.category)} aria-label="Incident category" className="rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed">
          <option value="scam_call">Digital arrest / scam call</option>
          <option value="counterfeit">Counterfeit currency</option>
          <option value="fraud_tx">Fraudulent transaction</option>
          <option value="other">Other</option>
        </select>
        {fieldErrors.category && <p role="alert" className="text-xs text-red-600">{fieldErrors.category}</p>}
        <select disabled={loading} value={region} onChange={(e) => { setRegion(e.target.value); setFieldErrors((prev) => ({ ...prev, region: "" })); }} aria-invalid={Boolean(fieldErrors.region)} aria-label="Your region" className="rounded-lg border border-[var(--paper-line)] p-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] min-h-[44px] disabled:opacity-50 disabled:cursor-not-allowed">
          <option value="">Select your region</option>
          {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        {fieldErrors.region && <p role="alert" className="text-xs text-red-600">{fieldErrors.region}</p>}
      </div>

      <textarea disabled={loading} className="w-full h-20 rounded-lg border border-[var(--paper-line)] p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--saffron)] disabled:opacity-50 disabled:cursor-not-allowed" placeholder="What happened?" aria-label="Describe what happened" aria-invalid={Boolean(fieldErrors.description)} minLength={20} maxLength={2000} value={description} onChange={(e) => { setDescription(e.target.value); setFieldErrors((prev) => ({ ...prev, description: "" })); }} />{fieldErrors.description && <p role="alert" className="text-xs text-red-600 mt-1">{fieldErrors.description}</p>}

      
      <button
        type="button"
        onClick={() => {
          deleteJson(INCIDENT_DRAFT_KEY);
          resetForm();
        }}
        disabled={loading}
        className="mt-2 ml-2 text-xs font-semibold text-[var(--alert)] hover:underline disabled:opacity-50"
      >
        Discard saved draft
      </button>
     <button type="button" onClick={submit} disabled={loading} aria-busy={loading} aria-label={loading ? 'Submitting citizen report...' : 'Submit citizen report'} className="mt-2 bg-[var(--saffron)] hover:opacity-90 text-white rounded-full px-5 py-2.5 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer min-h-[44px] inline-flex items-center justify-center gap-2 focus-visible:ring-2 focus-visible:ring-[var(--ink)] transition-all">
        {loading ? <><Loader2 className="w-4 h-4 animate-spin text-white" aria-hidden="true" /><span>Submitting…</span></> : <span>Submit report</span>}
      </button>

      {error && (
        <div className="mt-2 p-3 bg-red-50 border border-red-200 rounded-lg flex justify-between items-center text-sm text-[var(--alert)]" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="text-xs bg-red-100 hover:bg-red-200 text-red-800 px-2 py-1 rounded ml-2">Dismiss</button>
        </div>
      )}

      {emailStatus && (
        <p className={`text-sm mt-2 ${emailStatus.success ? 'text-[var(--safe)]' : 'text-[var(--alert)]'}`}>{emailStatus.message}</p>
      )}

      {result && (
        <div role="status" aria-live="polite" className="mt-4 text-sm bg-green-50 rounded-xl p-4 border border-green-200 space-y-3 text-green-900">
          <div className="flex items-center justify-between gap-3">
            <h4 className="font-display font-bold text-base text-green-900">{result.pending ? 'Pending sync' : 'Report submitted successfully!'}</h4>
            <span className="font-mono text-xs font-bold bg-green-200 px-2 py-0.5 rounded text-green-800">{result.report_id}</span>
          </div>
          {result.report_id && <div className="flex flex-wrap gap-2">
            <button type="button" onClick={copyReportReference} className="rounded-lg border border-green-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-green-100">Copy reference</button>
            <button type="button" onClick={downloadReportReference} className="rounded-lg border border-green-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-green-100">Download reference</button>
            <button type="button" onClick={copyReportSummary} className="rounded-lg border border-green-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-green-100">Copy summary</button>
            <button type="button" onClick={downloadReportSummary} className="rounded-lg border border-green-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-green-100">Download .txt</button>
          </div>}
          {referenceStatus && <p className="text-xs text-[var(--safe)] font-semibold">{referenceStatus}</p>}
          <p className="text-sm">{result.acknowledgement}</p>
          <div className="bg-white/80 rounded-lg p-3 border border-green-200 text-xs text-green-900 space-y-1">
            <p className="font-semibold uppercase tracking-wider text-green-800">Next Steps &amp; Evidence Preservation:</p>
            <p>• Please securely preserve all digital evidence (screenshots, call recordings, transaction references). Do not delete files.</p>
            <p>• Keep your Case Reference ID confidential and present it during cyber cell follow-ups or helpline (1930) inquiries.</p>
          </div>
          {result.incident_id && <p className="text-xs text-[var(--ink-text)]/70">Logged as incident <span className="font-mono">{result.incident_id}</span> for the {submittedMetadata.region} cyber desk.</p>}
          {result.incident_error && <p className="text-xs text-[var(--alert)]">Your report was saved, but it could not be sent to the cyber desk queue: {result.incident_error}</p>}
          <details className="pt-1">
            <summary className="cursor-pointer font-semibold text-xs text-green-800 hover:underline">View Draft FIR Statement</summary>
            <p className="mt-1 whitespace-pre-line text-xs bg-white p-2.5 rounded border border-green-200 font-mono">{result.draft_fir}</p>
          </details>
          <button type="button" onClick={resetForm} className="mt-2 text-xs font-semibold text-[var(--saffron)] hover:underline inline-flex items-center gap-1 cursor-pointer">+ File another report</button>
        </div>
      )}
    </SectionCard>
  );
}
const REPORT_HISTORY_KEY = 'kshemos.citizen-report-history.v1';
const REPORT_STATUS = {
  pending: 'Pending sync',
  received: 'Received',
  under_review: 'Under review',
  closed: 'Closed',
};

function ReportHistory({ reports }) {
  if (!reports.length) {
    return (
      <SectionCard
        eyebrow="Report history"
        title="Recent submissions"
      >
        <p className="text-sm text-[var(--ink-text)]/70">
          No reports have been submitted in this browser session yet.
        </p>
      </SectionCard>
    );
  }

  return (
    <SectionCard
      eyebrow="Report history"
      title="Recent submissions"
    >
      <div className="space-y-3">
        {reports.map((report) => (
          <div
            key={report.trackingToken || report.report_id}
            className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-[var(--ink)]">
                  {report.report_id || 'Report saved on this device'}
                </div>

                <div className="text-xs text-[var(--ink-text)]/70">
                  {new Date(report.submitted_at).toLocaleString()}
                </div>
              </div>

              <div className="text-xs uppercase tracking-[0.2em] text-[var(--saffron)]">
                {report.category.replace('_', ' ')}
              </div>
            </div>

            <p className="mt-2 text-sm">{REPORT_STATUS[report.status] || 'Legacy receipt'}</p>
            {report.syncError && <p role="status" className="text-sm">{report.syncError}</p>}
            {report.report_id && (
              <details className="mt-2 text-sm">
                <summary className="cursor-pointer font-semibold">Open receipt</summary>
                <p className="break-all">Reference {report.report_id}</p>
                <ol className="space-y-1 pt-2">
                  {report.timeline?.map(({ status, at }) => (
                    <li key={status}>{REPORT_STATUS[status]} · {new Date(at).toLocaleString()}</li>
                  ))}
                </ol>
              </details>
            )}
          </div>
        ))}
      </div>
    </SectionCard>
  );
}

export default function CitizenPortal({ setActiveView }) {
  const [reports, setReports] = useState([]);
  const [historyReady, setHistoryReady] = useState(false);

  useEffect(() => {
    let active = true;
    loadJson(REPORT_HISTORY_KEY).then((stored) => {
      if (!active) return;
      let history = stored;
      try {
        history ??= JSON.parse(window.localStorage.getItem('kshemos_reports') || '[]')
          .map(({ report_id, category, submitted_at }) => ({ report_id, category, submitted_at }));
      } catch {
        history = [];
      }
      setReports((current) => [...current, ...history]);
      setHistoryReady(true);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (historyReady) saveJson(REPORT_HISTORY_KEY, reports);
  }, [historyReady, reports]);

  useEffect(() => {
    if (!historyReady || !reports.some((report) => report.trackingToken)) return;
    let active = true;
    let running = false;
    async function refresh() {
      if (running || navigator.onLine === false) return;
      running = true;
      try {
        const updated = await Promise.all(reports.map(async (report) => {
          try {
            return await syncCitizenReport(report);
          } catch (error) {
            return { ...report, syncError: error.message };
          }
        }));
        if (active && JSON.stringify(updated) !== JSON.stringify(reports)) {
          const byToken = new Map(updated.filter((report) => report.trackingToken)
            .map((report) => [report.trackingToken, report]));
          setReports((current) => current.map((report) => byToken.get(report.trackingToken) || report));
        }
      } finally {
        running = false;
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 15000);
    window.addEventListener('online', refresh);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener('online', refresh);
    };
  }, [historyReady, reports]);

  function addReport(report) {
    setReports((existing) => [report, ...existing]);
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      <div>
        <p className="font-mono text-xs uppercase tracking-widest text-[var(--saffron)] mb-2">
          Citizen Portal
        </p>

        <h1 className="font-display text-2xl sm:text-4xl font-bold tracking-tight text-[var(--ink)] leading-tight">
          Verify before you trust it.
        </h1>

        <p className="text-sm sm:text-base text-[var(--ink-text)]/75 mt-1 max-w-2xl leading-relaxed">
          Check a call, a note, or a payment request — before you act on it,
          not after.
        </p>
      </div>

      {/* Group 1: Emergency & Quick Action Banners */}
      <div className="space-y-4">
        <h2 className="font-mono text-xs uppercase tracking-widest text-[var(--ink-text)]/60 px-1">
          Emergency & Quick Actions
        </h2>

        {/* Live Guardian Banner */}
        <div className="bg-gradient-to-r from-red-500/10 via-amber-500/10 to-transparent border border-red-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-red-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              🛡️
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  On an active suspicious call right now?
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-red-600 text-white">
                  Live Guardian
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                Activate consent-based live call transcription to detect digital arrest language and receive instant 1930 action directives.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('multilingual-speech')}
            className="px-4 py-2 rounded-xl bg-purple-700 hover:bg-purple-800 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Open Multilingual ASR
          </button>
        </div>

        {/* Public Safety Incident Advisory Subscriptions Banner */}
        <div className="bg-gradient-to-r from-amber-500/10 via-orange-500/10 to-transparent border border-amber-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              📢
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  Public Safety Incident Advisory Alerts
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-amber-600 text-white">
                  Email &amp; In-App Feed
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                Subscribe to verified police and cyber emergency bulletins by district or topic. Opt into email updates or browse the in-app verified feed.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('advisory-subscriptions')}
            className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Subscribe &amp; View Feed
          </button>
        </div>

        {/* Emergency Financial Kill-Switch Banner */}
        <div className="bg-gradient-to-r from-red-600/10 via-amber-500/10 to-transparent border border-red-300 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-red-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              ⚡
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  Suspect unauthorized debit or shared your credentials?
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-red-600 text-white">
                  Kill-Switch & AePS Defense
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                Access verified one-tap USSD (*99#) & SMS freeze commands for all major banks, lock biometrics against fraud, and generate certified RBI Zero-Liability mitigation receipts.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('emergency-killswitch')}
            className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Open Emergency Kill-Switch
          </button>
        </div>

        {/* Regional Threat Mesh Banner */}
        <div className="bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-transparent border border-emerald-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-emerald-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              🌐
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  Local Area Threat Advisories
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-emerald-600 text-white">
                  Geofenced Mesh
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                View real-time privacy-preserving threat clusters and micro-advisories based on your immediate regional location.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('regional-threat-mesh')}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Open Threat Mesh
          </button>
        </div>

        {/* Voice Deepfake Inspector Banner */}
        <div className="bg-gradient-to-r from-indigo-500/10 via-purple-500/10 to-transparent border border-indigo-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              🎙️
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  Voice Deepfake & Audio Clone Detector
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-indigo-600 text-white">
                  Audio AI
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                Verify synthetic voice clones, robotic pitch flatlines, and neural vocoder artifacts before transferring funds.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('voice-deepfake')}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Inspect Voice Deepfake
          </button>
        </div>

        {/* Phishing Website Takedown Banner */}
        <div className="bg-gradient-to-r from-blue-500/10 via-indigo-500/10 to-transparent border border-blue-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0 shadow-sm font-bold text-lg">
              🌐
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-sm text-[var(--ink)]">
                  Spotted a fake bank or police phishing website?
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-blue-600 text-white">
                  Abuse Takedown
                </span>
              </div>
              <p className="text-xs text-[var(--ink-text)]/70 mt-0.5">
                Generate automated abuse takedown reports and domain registrar escalation notices instantly.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActiveView && setActiveView('takedown-generator')}
            className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition shadow-sm shrink-0 flex items-center justify-center gap-1.5 cursor-pointer"
          >
            Generate Abuse Takedown
          </button>
        </div>
      </div>

      {/* Group 3: Primary Functional Modules */}
      <div className="space-y-6 pt-4">
        <h2 className="font-mono text-xs uppercase tracking-widest text-[var(--ink-text)]/60 px-1">
          Interactive Modules
        </h2>

        <ScamCheck />

        <CurrencyScanner />

        <Assistant />

        <ReportForm addReport={addReport} />

        <ReportHistory reports={reports} />
      </div>
    </div>
  );
}
