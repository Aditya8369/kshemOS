const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

const FREE_EMAIL_DOMAINS = new Set([
  'gmail.com',
  'yahoo.com',
  'yahoo.in',
  'outlook.com',
  'hotmail.com',
  'live.com',
  'rediffmail.com',
  'proton.me',
  'protonmail.com',
  'icloud.com',
]);

function normalize(text) {
  return (text || '').toLowerCase().trim();
}

export function analyzeJobOffer({ company = '', salary = '', message = '', recruiter = '' } = {}) {
  const text = [company, salary, message, recruiter].join(' ');
  const lowered = normalize(text);
  const signals = [];
  let score = 0;

  const suspiciousTerms = [
    'registration fee', 'training fee', 'processing fee', 'advance payment',
    'guaranteed income', 'no interview', 'immediate placement', 'pay now',
    'send money', 'free money', 'work from home', 'urgent', 'quick cash',
    'salary in advance', 'token fee', 'security deposit', 'crypto', 'lottery'
  ];

  const hits = suspiciousTerms.filter((term) => lowered.includes(term));
  if (hits.length) {
    score += Math.min(70, hits.length * 16);
    signals.push({ type: 'suspicious_terms', detail: `Matched job scam terms: ${hits.slice(0, 4).join(', ')}`, severity: 'high' });
  }

  if (/(₹|rs|inr)\s*\d{2,}/i.test(salary)) {
    score += 12;
    signals.push({ type: 'high_salary_claim', detail: 'Salary claim looks unusually high or unrealistic', severity: 'medium' });
  }

  if (/urgent|today|immediately|limited/i.test(lowered)) {
    score += 22;
    signals.push({ type: 'urgency', detail: 'Offer uses urgency to push a quick decision', severity: 'high' });
  }

  if (/registration fee|pay now|send money|fee/i.test(lowered)) {
    score += 18;
    signals.push({ type: 'upfront_payment', detail: 'The offer demands money or a fee before any real verification', severity: 'high' });
  }

  if (/interview|call|video/i.test(lowered) === false && message) {
    score += 10;
    signals.push({ type: 'missing_interview', detail: 'No interview or vetting cues are present', severity: 'medium' });
  }

  const finalScore = Math.min(100, score);
  let riskBand = 'low';
  const recommendation = 'This looks like a normal hiring message.';
  if (finalScore >= 70) riskBand = 'critical';
  else if (finalScore >= 45) riskBand = 'high';
  else if (finalScore >= 20) riskBand = 'medium';

  return {
    risk_score: finalScore,
    risk_band: riskBand,
    recommendation,
    signals,
    details: {
      company: company || 'Unknown',
      salary: salary || 'Not stated',
      recruiter,
      suspicious_terms: hits,
    },
  };
}

export function analyzeRecruitmentLocally({
  company_name = '',
  company_website = '',
  recruiter_name = '',
  recruiter_email = '',
  communication_channel = '',
  salary = '',
  message = '',
  job_url = '',
} = {}) {
  const legacy = analyzeJobOffer({
    company: company_name,
    salary,
    message,
    recruiter: recruiter_email || recruiter_name,
  });

  const indicators = legacy.signals.map((sig, idx) => ({
    id: `local_${sig.type}_${idx}`,
    source_section: 'message',
    severity: sig.severity,
    weight: sig.severity === 'high' ? 25 : 15,
    title: sig.type.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    description: sig.detail,
  }));

  const emailLower = normalize(recruiter_email);
  let emailDomain = null;
  let isFreeEmail = false;
  if (emailLower.includes('@')) {
    emailDomain = emailLower.split('@')[1];
    if (FREE_EMAIL_DOMAINS.has(emailDomain)) {
      isFreeEmail = true;
      indicators.push({
        id: 'local_free_recruiter_email',
        source_section: 'recruiter',
        severity: 'high',
        weight: 28,
        title: 'Recruiter Uses Free Email Provider',
        description: `Recruiter email uses free webmail (${emailDomain}) instead of a corporate domain.`,
      });
    }
  }

  let websiteHost = null;
  if (company_website) {
    try {
      websiteHost = new URL(company_website).hostname.toLowerCase();
    } catch {
      indicators.push({
        id: 'local_invalid_company_website',
        source_section: 'company',
        severity: 'medium',
        weight: 15,
        title: 'Invalid Company Website URL',
        description: 'Company website must start with http:// or https://.',
      });
    }
  }

  if (communication_channel === 'whatsapp' || communication_channel === 'telegram') {
    indicators.push({
      id: 'local_messaging_channel',
      source_section: 'recruiter',
      severity: 'medium',
      weight: 18,
      title: 'Messaging-App Recruitment Channel',
      description: `Communication via ${communication_channel} without official corporate email is a common scam pattern.`,
    });
  }

  let jobHost = null;
  if (job_url) {
    try {
      const parsed = new URL(job_url);
      jobHost = parsed.hostname.toLowerCase();
      if (parsed.protocol === 'http:') {
        indicators.push({
          id: 'local_insecure_job_url',
          source_section: 'website',
          severity: 'medium',
          weight: 20,
          title: 'Insecure HTTP Job URL',
          description: 'The job application link uses unencrypted HTTP instead of HTTPS.',
        });
      }
    } catch {
      indicators.push({
        id: 'local_invalid_job_url',
        source_section: 'website',
        severity: 'medium',
        weight: 20,
        title: 'Invalid Recruitment URL',
        description: 'Job application URL is malformed.',
      });
    }
  }

  const riskScore = Math.min(100, Math.max(legacy.risk_score, indicators.reduce((s, i) => s + i.weight, 0)));
  const riskLevel = riskScore >= 65 ? 'High Risk' : riskScore >= 30 ? 'Medium Risk' : 'Low Risk';

  return {
    risk_score: riskScore,
    risk_level: riskLevel,
    explanation: `Local heuristic assessment: ${riskLevel} (${riskScore}/100) from ${indicators.length} indicator(s).`,
    disclaimer:
      'Risk scores are indicators based on available signals, not guarantees. Connect to the backend for full DNS/offer-letter verification.',
    indicators,
    company_verification: {
      company_name,
      company_website: company_website || null,
      website_host: websiteHost,
      verification_status: 'local_only_unverified',
      dns_reachable: null,
      findings: indicators.filter((i) => i.source_section === 'company'),
    },
    recruiter_analysis: {
      recruiter_name: recruiter_name || null,
      recruiter_email: recruiter_email || null,
      email_domain: emailDomain,
      is_free_email: isFreeEmail,
      communication_channel: communication_channel || null,
      findings: indicators.filter((i) => i.source_section === 'recruiter'),
    },
    offer_letter_analysis: { uploaded: false, filename: null, findings: [] },
    website_analysis: {
      provided: Boolean(job_url),
      url: job_url || null,
      domain: jobHost,
      risk_score: 0,
      risk_level: job_url ? riskLevel : 'Not Checked',
      findings: indicators.filter((i) => i.source_section === 'website'),
    },
    message_analysis: { findings: indicators.filter((i) => i.source_section === 'message') },
    recommended_next_steps: [
      'Verify the job opening directly on the employer’s official careers website.',
      'Never pay registration, training, or security deposit fees for a job offer.',
      'Report recruitment fraud to 1930 or https://cybercrime.gov.in/.',
    ],
    offline_fallback: true,
  };
}

export async function verifyJobOpportunityApi(payload, offerFile = null) {
  if (offerFile) {
    const formData = new FormData();
    formData.append('company_name', payload.company_name || '');
    formData.append('company_website', payload.company_website || '');
    formData.append('recruiter_name', payload.recruiter_name || '');
    formData.append('recruiter_email', payload.recruiter_email || '');
    formData.append('communication_channel', payload.communication_channel || '');
    formData.append('salary', payload.salary || '');
    formData.append('message', payload.message || '');
    formData.append('job_url', payload.job_url || '');
    formData.append('offer_file', offerFile);

    const resp = await fetch(`${API_BASE}/api/job-verify/analyze-offer`, {
      method: 'POST',
      body: formData,
    });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      throw new Error(data?.detail || `Verification failed with status ${resp.status}`);
    }
    return data;
  }

  const resp = await fetch(`${API_BASE}/api/job-verify/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    throw new Error(data?.detail || `Verification failed with status ${resp.status}`);
  }
  return data;
}

export function formatVerificationReportText(report) {
  if (!report) return '';
  const lines = [
    'KshemOS JobScam Radar — Recruitment Verification Report',
    '=======================================================',
    `Risk Level: ${report.risk_level} (${report.risk_score}/100)`,
    `Summary: ${report.explanation}`,
    '',
    '1. Company Verification',
    `   Company: ${report.company_verification?.company_name || 'Not provided'}`,
    `   Website: ${report.company_verification?.company_website || 'Not provided'}`,
    `   Status: ${report.company_verification?.verification_status || 'unverified'}`,
    '',
    '2. Recruiter Analysis',
    `   Name: ${report.recruiter_analysis?.recruiter_name || 'Not provided'}`,
    `   Email: ${report.recruiter_analysis?.recruiter_email || 'Not provided'}`,
    `   Channel: ${report.recruiter_analysis?.communication_channel || 'Not specified'}`,
    '',
    '3. Offer Letter Document',
    `   Uploaded: ${report.offer_letter_analysis?.uploaded ? report.offer_letter_analysis.filename : 'No'}`,
    '',
    '4. Recruitment Website',
    `   URL: ${report.website_analysis?.url || 'Not provided'}`,
    `   Website Risk: ${report.website_analysis?.risk_level || 'Not Checked'}`,
    '',
    '5. Detected Indicators',
    ...(report.indicators?.length
      ? report.indicators.map((i) => `   - [${i.severity.toUpperCase()}] ${i.title}: ${i.description}`)
      : ['   - None detected from provided inputs']),
    '',
    '6. Recommended Next Steps',
    ...(report.recommended_next_steps || []).map((s) => `   * ${s}`),
    '',
    `Disclaimer: ${report.disclaimer}`,
  ];
  return lines.join('\n');
}
