/**
 * Client service for Cybercrime Victim Recovery Journey & Action Tracker (/api/recovery).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

export const INCIDENT_CATEGORY_OPTIONS = [
  { id: 'upi_payment_fraud', label: 'UPI / Payment Fraud', description: 'Unauthorized UPI collect/pay requests, QR scams, or fake merchant payments.' },
  { id: 'online_banking_fraud', label: 'Online Banking Fraud', description: 'Unauthorized netbanking, IMPS/NEFT/RTGS, or card transactions.' },
  { id: 'phishing_fake_website', label: 'Phishing or Fake Websites', description: 'Deceptive links, lookalike banking/government portals, or fake KYC pages.' },
  { id: 'social_media_compromise', label: 'Social Media Account Compromise', description: 'Hacked WhatsApp, Instagram, Facebook, Telegram, or email accounts.' },
  { id: 'identity_theft', label: 'Identity Theft (Aadhaar / PAN / KYC)', description: 'Misuse of Aadhaar, PAN, SIM swap, or unauthorized loan openings.' },
  { id: 'otp_credential_theft', label: 'OTP or Credential Theft', description: 'Tricked into sharing an OTP, banking password, or verification code.' },
  { id: 'remote_access_scam', label: 'Remote Access / Screen-Sharing Scam', description: 'Installed AnyDesk, TeamViewer, QuickSupport, or unknown APK apps.' },
  { id: 'investment_job_scam', label: 'Investment or Job Scam', description: 'Fake trading apps, task scams, or fraudulent job/loan processing fees.' },
  { id: 'other_cybercrime', label: 'Other Cybercrime', description: 'Digital arrest threats, impersonation, or other online fraud.' },
];

export const ACTION_CATEGORY_LABELS = {
  immediate_actions: 'Immediate Actions',
  financial_protection: 'Financial Protection',
  official_reporting: 'Official Reporting',
  account_security: 'Account Security',
  device_security: 'Device Security',
  follow_up_actions: 'Follow-up Actions',
};

export function validateRecoveryAssessment(form) {
  if (!form || !form.incident_category) {
    return { valid: false, error: 'Please select an incident category to generate your recovery plan.' };
  }
  const known = INCIDENT_CATEGORY_OPTIONS.some((c) => c.id === form.incident_category);
  if (!known) {
    return { valid: false, error: 'Selected incident category is not supported.' };
  }
  if (form.incident_date && !/^\d{4}-\d{2}-\d{2}$/.test(form.incident_date)) {
    return { valid: false, error: 'Incident date must be in YYYY-MM-DD format.' };
  }
  if (form.follow_up_date && !/^\d{4}-\d{2}-\d{2}$/.test(form.follow_up_date)) {
    return { valid: false, error: 'Follow-up date must be in YYYY-MM-DD format.' };
  }
  if (form.summary_note && form.summary_note.length > 500) {
    return { valid: false, error: 'Summary note must be 500 characters or fewer.' };
  }
  return { valid: true, error: null };
}

function authHeaders(token) {
  const headers = { 'Content-Type': 'application/json' };
  const clean = String(token || '').trim();
  if (clean) {
    headers.Authorization = `Bearer ${clean}`;
  }
  return headers;
}

async function parseJson(response) {
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const detail = data?.detail || data?.message || `Request failed with status ${response.status}`;
    const err = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    err.status = response.status;
    throw err;
  }
  return data;
}

export async function getRecoveryCategoriesApi() {
  const resp = await fetch(`${API_BASE}/api/recovery/categories`);
  return parseJson(resp);
}

export async function listRecoveryJourneysApi(token) {
  const resp = await fetch(`${API_BASE}/api/recovery/journeys`, {
    method: 'GET',
    headers: authHeaders(token),
  });
  return parseJson(resp);
}

export async function createRecoveryJourneyApi(payload, token) {
  const resp = await fetch(`${API_BASE}/api/recovery/journeys`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function getRecoveryJourneyApi(journeyId, token) {
  const resp = await fetch(`${API_BASE}/api/recovery/journeys/${encodeURIComponent(journeyId)}`, {
    method: 'GET',
    headers: authHeaders(token),
  });
  return parseJson(resp);
}

export async function updateRecoveryJourneyApi(journeyId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/recovery/journeys/${encodeURIComponent(journeyId)}`, {
    method: 'PATCH',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function updateRecoveryActionStatusApi(journeyId, actionId, status, token) {
  const resp = await fetch(
    `${API_BASE}/api/recovery/journeys/${encodeURIComponent(journeyId)}/actions/${encodeURIComponent(actionId)}`,
    {
      method: 'PATCH',
      headers: authHeaders(token),
      body: JSON.stringify({ status }),
    }
  );
  return parseJson(resp);
}

export async function addRecoveryNoteApi(journeyId, payload, token) {
  const resp = await fetch(
    `${API_BASE}/api/recovery/journeys/${encodeURIComponent(journeyId)}/notes`,
    {
      method: 'POST',
      headers: authHeaders(token),
      body: JSON.stringify(payload),
    }
  );
  return parseJson(resp);
}

export async function deleteRecoveryJourneyApi(journeyId, token) {
  const resp = await fetch(`${API_BASE}/api/recovery/journeys/${encodeURIComponent(journeyId)}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  });
  return parseJson(resp);
}
