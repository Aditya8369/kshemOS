import { useState } from 'react';
import {
  AlertTriangle,
  Building2,
  Download,
  FileText,
  Globe,
  Info,
  Loader2,
  Mail,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import CyberFeatureCard from './CyberFeatureCard';
import {
  analyzeRecruitmentLocally,
  formatVerificationReportText,
  verifyJobOpportunityApi,
} from '../cyberFeatures/jobScamRadar';

function riskStyle(riskLevel) {
  if (riskLevel === 'High Risk') {
    return {
      badge: 'border-red-300 bg-red-50 text-red-800',
      bar: 'bg-red-600',
      Icon: ShieldAlert,
    };
  }
  if (riskLevel === 'Medium Risk') {
    return {
      badge: 'border-amber-300 bg-amber-50 text-amber-900',
      bar: 'bg-amber-500',
      Icon: AlertTriangle,
    };
  }
  return {
    badge: 'border-emerald-300 bg-emerald-50 text-emerald-800',
    bar: 'bg-emerald-600',
    Icon: ShieldCheck,
  };
}

export default function JobScamRadarView() {
  const [companyName, setCompanyName] = useState('QuickHire');
  const [companyWebsite, setCompanyWebsite] = useState('');
  const [recruiterName, setRecruiterName] = useState('');
  const [recruiterEmail, setRecruiterEmail] = useState('');
  const [communicationChannel, setCommunicationChannel] = useState('email');
  const [salary, setSalary] = useState('₹5000/day');
  const [jobUrl, setJobUrl] = useState('');
  const [message, setMessage] = useState(
    'Pay a registration fee today to start work and receive your salary quickly.'
  );
  const [offerFile, setOfferFile] = useState(null);

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [report, setReport] = useState(null);

  async function handleAnalyze(e) {
    e.preventDefault();
    setErrorMsg('');

    const payload = {
      company_name: companyName.trim(),
      company_website: companyWebsite.trim() || null,
      recruiter_name: recruiterName.trim() || null,
      recruiter_email: recruiterEmail.trim() || null,
      communication_channel: communicationChannel || null,
      salary: salary.trim(),
      message: message.trim(),
      job_url: jobUrl.trim() || null,
    };

    if (
      !payload.company_name &&
      !payload.company_website &&
      !payload.recruiter_email &&
      !payload.message &&
      !payload.job_url &&
      !offerFile
    ) {
      setErrorMsg('Provide at least one recruitment detail or upload an offer letter to verify.');
      return;
    }

    setLoading(true);
    try {
      const data = await verifyJobOpportunityApi(payload, offerFile);
      setReport(data);
    } catch (err) {
      // If user uploaded a file and validation failed (400), show the validation error directly
      if (offerFile) {
        setErrorMsg(err.message || 'Could not analyze uploaded offer document.');
      } else {
        // Graceful local fallback when backend is unreachable
        const fallback = analyzeRecruitmentLocally(payload);
        setReport(fallback);
      }
    } finally {
      setLoading(false);
    }
  }

  function handleDownloadReport() {
    if (!report || typeof window === 'undefined') return;
    const text = formatVerificationReportText(report);
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'kshemos-job-verification-report.txt';
    a.click();
    URL.revokeObjectURL(url);
  }

  const style = report ? riskStyle(report.risk_level) : null;
  const RiskIcon = style?.Icon || ShieldCheck;

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8 sm:py-10 space-y-6 sm:space-y-8 w-full">
      <div className="space-y-2">
        <div className="text-xs font-mono uppercase tracking-[0.25em] font-semibold text-[var(--saffron)]">
          JobScam Radar • Multi-Signal Verification
        </div>
        <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[var(--ink)]">
          Company, Recruiter &amp; Offer Verification
        </h1>
        <p className="max-w-2xl text-xs sm:text-sm text-[var(--ink-text)]/70 leading-relaxed">
          Evaluate job opportunities across company identity, recruiter email domains, offer-letter documents,
          and recruitment URLs before sharing personal documents or paying any fee.
        </p>
      </div>

      <CyberFeatureCard
        eyebrow="Recruitment verification"
        title="Verify a job offer or recruiter"
        description="Provide any combination of company details, recruiter contact, application link, offer letter (.pdf, .docx, .txt up to 2 MB), or message text."
      >
        <form onSubmit={handleAnalyze} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="job-company-name" className="text-xs font-mono text-[var(--ink-text)]/70">
                Company Name
              </label>
              <input
                id="job-company-name"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="e.g. Infosys Ltd"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="job-company-website" className="text-xs font-mono text-[var(--ink-text)]/70">
                Official Company Website (Optional)
              </label>
              <input
                id="job-company-website"
                type="url"
                value={companyWebsite}
                onChange={(e) => setCompanyWebsite(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="https://www.company.com"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="space-y-1">
              <label htmlFor="job-recruiter-name" className="text-xs font-mono text-[var(--ink-text)]/70">
                Recruiter Name
              </label>
              <input
                id="job-recruiter-name"
                value={recruiterName}
                onChange={(e) => setRecruiterName(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="Optional"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="job-recruiter-email" className="text-xs font-mono text-[var(--ink-text)]/70">
                Recruiter Email
              </label>
              <input
                id="job-recruiter-email"
                type="email"
                value={recruiterEmail}
                onChange={(e) => setRecruiterEmail(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="hr@company.com"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="job-comm-channel" className="text-xs font-mono text-[var(--ink-text)]/70">
                Contact Channel
              </label>
              <select
                id="job-comm-channel"
                value={communicationChannel}
                onChange={(e) => setCommunicationChannel(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm bg-white"
              >
                <option value="email">Corporate Email</option>
                <option value="portal">Official Job Portal</option>
                <option value="whatsapp">WhatsApp</option>
                <option value="telegram">Telegram</option>
                <option value="phone">Phone / SMS</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="job-salary" className="text-xs font-mono text-[var(--ink-text)]/70">
                Claimed Salary / Compensation
              </label>
              <input
                id="job-salary"
                value={salary}
                onChange={(e) => setSalary(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="e.g. ₹6,00,000/year or ₹5000/day"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="job-portal-url" className="text-xs font-mono text-[var(--ink-text)]/70">
                Recruitment / Application URL (Optional)
              </label>
              <input
                id="job-portal-url"
                type="url"
                value={jobUrl}
                onChange={(e) => setJobUrl(e.target.value)}
                className="w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
                placeholder="https://careers.company.com/apply"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="job-offer-message" className="text-xs font-mono text-[var(--ink-text)]/70">
              Job Message or Offer Summary
            </label>
            <textarea
              id="job-offer-message"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              className="min-h-24 w-full rounded-2xl border border-[var(--paper-line)] p-3 text-sm"
              placeholder="Paste recruitment email, SMS, or WhatsApp message..."
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="job-offer-file" className="text-xs font-mono text-[var(--ink-text)]/70">
              Upload Offer Letter Document (Optional: .pdf, .docx, .txt, max 2 MB)
            </label>
            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/60 px-4 py-2.5 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)]">
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                {offerFile ? offerFile.name : 'Choose Offer Letter'}
                <input
                  id="job-offer-file"
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={(e) => setOfferFile(e.target.files?.[0] || null)}
                  className="sr-only"
                />
              </label>
              {offerFile && (
                <button
                  type="button"
                  onClick={() => setOfferFile(null)}
                  className="text-xs font-semibold text-red-700 hover:underline"
                >
                  Remove file
                </button>
              )}
            </div>
          </div>

          {errorMsg && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm text-red-900"
            >
              <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-red-700" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--ink)] px-5 py-2.5 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            {loading ? 'Verifying...' : 'Verify Job Opportunity'}
          </button>
        </form>
      </CyberFeatureCard>

      {report && style && (
        <div className="space-y-6">
          {/* Overall Risk & Score */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold uppercase ${style.badge}`}
                  >
                    <RiskIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    {report.risk_level}
                  </span>
                  {report.offline_fallback && (
                    <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-mono text-amber-900">
                      Local Heuristic Mode
                    </span>
                  )}
                </div>
                <h2 className="font-display text-xl font-bold text-[var(--ink)]">
                  Recruitment Verification Report
                </h2>
              </div>

              <div className="flex items-center gap-4">
                <div className="text-right">
                  <div className="text-xs font-mono uppercase text-[var(--ink-text)]/60">Risk Score</div>
                  <div className="font-display text-2xl font-bold text-[var(--ink)]">
                    {report.risk_score} / 100
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleDownloadReport}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--paper-line)] px-4 py-2 text-xs font-semibold text-[var(--ink)] hover:border-[var(--navy)]"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Download Report
                </button>
              </div>
            </div>

            <div
              role="progressbar"
              aria-valuenow={report.risk_score}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Job offer risk score"
              className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--paper)] border border-[var(--paper-line)]"
            >
              <div className={`h-full ${style.bar}`} style={{ width: `${Math.max(4, report.risk_score)}%` }} />
            </div>

            <p className="text-sm text-[var(--ink)]">{report.explanation}</p>

            <div className="flex items-start gap-2 rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)] p-3.5 text-xs text-[var(--ink-text)]/80">
              <Info className="h-4 w-4 mt-0.5 shrink-0 text-[var(--navy)]" aria-hidden="true" />
              <span>{report.disclaimer}</span>
            </div>
          </section>

          {/* 4 Signal Pillars */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
                <Building2 className="h-4 w-4 text-[var(--navy)]" aria-hidden="true" />
                Company Verification
              </div>
              <div className="text-xs text-[var(--ink-text)]/75 space-y-1">
                <div>Name: {report.company_verification?.company_name || 'Not provided'}</div>
                <div>Website: {report.company_verification?.company_website || 'Not provided'}</div>
                <div>
                  Status:{' '}
                  <span className="font-mono uppercase">
                    {(report.company_verification?.verification_status || 'unverified').replace(/_/g, ' ')}
                  </span>
                </div>
              </div>
            </div>

            <div className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
                <Mail className="h-4 w-4 text-[var(--saffron)]" aria-hidden="true" />
                Recruiter Authenticity
              </div>
              <div className="text-xs text-[var(--ink-text)]/75 space-y-1">
                <div>Email: {report.recruiter_analysis?.recruiter_email || 'Not provided'}</div>
                <div>Domain: {report.recruiter_analysis?.email_domain || '—'}</div>
                <div>Free Webmail: {report.recruiter_analysis?.is_free_email ? 'Yes (Risk)' : 'No'}</div>
              </div>
            </div>

            <div className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
                <FileText className="h-4 w-4 text-[var(--navy)]" aria-hidden="true" />
                Offer Letter Analysis
              </div>
              <div className="text-xs text-[var(--ink-text)]/75 space-y-1">
                <div>
                  Document:{' '}
                  {report.offer_letter_analysis?.uploaded
                    ? report.offer_letter_analysis.filename
                    : 'No document uploaded'}
                </div>
                {report.offer_letter_analysis?.extracted_emails?.length > 0 && (
                  <div>Emails Found: {report.offer_letter_analysis.extracted_emails.join(', ')}</div>
                )}
              </div>
            </div>

            <div className="rounded-3xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
                <Globe className="h-4 w-4 text-[var(--saffron)]" aria-hidden="true" />
                Recruitment Website
              </div>
              <div className="text-xs text-[var(--ink-text)]/75 space-y-1">
                <div>URL: {report.website_analysis?.url || 'Not provided'}</div>
                <div>Assessment: {report.website_analysis?.risk_level || 'Not Checked'}</div>
              </div>
            </div>
          </div>

          {/* Warning Indicators & Next Steps */}
          <section className="rounded-3xl border border-[var(--paper-line)] bg-white p-6 shadow-sm space-y-4">
            <h3 className="font-display text-lg font-semibold text-[var(--ink)]">
              Warning Indicators ({(report.indicators || []).length})
            </h3>
            {(report.indicators || []).length === 0 ? (
              <p className="text-sm text-[var(--ink-text)]/65">
                No warning indicators were triggered from the provided inputs.
              </p>
            ) : (
              <ul className="space-y-2.5">
                {report.indicators.map((ind) => (
                  <li
                    key={ind.id}
                    className="rounded-2xl border border-[var(--paper-line)] bg-[var(--paper)]/40 p-3.5 text-xs space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[var(--ink)]">{ind.title}</span>
                      <span className="font-mono uppercase text-[var(--ink-text)]/65">
                        {ind.source_section} • {ind.severity} (+{ind.weight})
                      </span>
                    </div>
                    <p className="text-[var(--ink-text)]/80">{ind.description}</p>
                  </li>
                ))}
              </ul>
            )}

            <div className="pt-2 border-t border-[var(--paper-line)] space-y-2">
              <h4 className="text-sm font-semibold text-[var(--ink)]">Recommended Next Steps</h4>
              <ul className="list-disc list-inside space-y-1 text-xs text-[var(--ink-text)]/80">
                {(report.recommended_next_steps || []).map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ul>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
