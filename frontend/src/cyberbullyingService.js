/**
 * Client service for Cyberbullying & Digital Extortion Response Center (/api/cyberbullying).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

export const CYBERBULLYING_CATEGORY_OPTIONS = [
  { id: 'cyberbullying_harassment', label: 'Cyberbullying & Repeated Harassment' },
  { id: 'cyberstalking', label: 'Cyberstalking & Unwanted Contact' },
  { id: 'threats_intimidation', label: 'Online Threats & Intimidation' },
  { id: 'sextortion_blackmail', label: 'Sextortion & Digital Blackmail' },
  { id: 'social_media_impersonation', label: 'Social Media Impersonation' },
  { id: 'image_based_abuse', label: 'Image-Based Abuse & Non-Consensual Threats' },
  { id: 'fake_profile_harassment', label: 'Fake Profiles & Targeted Harassment' },
];

export function validateCaseForm(form) {
  if (!form?.title || form.title.trim().length < 3) {
    return { valid: false, error: 'Case title must be at least 3 characters.' };
  }
  if (!form?.platform || !form.platform.trim()) {
    return { valid: false, error: 'Please specify the platform where the incident occurred.' };
  }
  if (!form?.description || form.description.trim().length < 5) {
    return { valid: false, error: 'Incident description must be at least 5 characters.' };
  }
  if (form.incident_date && !/^\d{4}-\d{2}-\d{2}$/.test(form.incident_date)) {
    return { valid: false, error: 'Incident date must be in YYYY-MM-DD format.' };
  }
  return { valid: true, error: null };
}

function authHeaders(token, isJson = true) {
  const headers = {};
  if (isJson) headers['Content-Type'] = 'application/json';
  const clean = String(token || '').trim();
  if (clean) headers.Authorization = `Bearer ${clean}`;
  return headers;
}

async function parseJson(resp) {
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = data?.detail || data?.message || `Request failed with status ${resp.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data;
}

export async function listCyberbullyingCasesApi(token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases`, {
    headers: authHeaders(token),
  });
  return parseJson(resp);
}

export async function createCyberbullyingCaseApi(payload, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function getCyberbullyingCaseApi(caseId, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}`, {
    headers: authHeaders(token),
  });
  return parseJson(resp);
}

export async function updateCyberbullyingCaseApi(caseId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}`, {
    method: 'PATCH',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function addCyberbullyingIncidentApi(caseId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}/incidents`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function attachCyberbullyingEvidenceApi(caseId, { file, evidence_type, source_url, notes }, token) {
  const formData = new FormData();
  formData.append('evidence_type', evidence_type || 'screenshot');
  formData.append('source_url', source_url || '');
  formData.append('notes', notes || '');
  if (file) formData.append('file', file);

  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}/evidence`, {
    method: 'POST',
    headers: authHeaders(token, false),
    body: formData,
  });
  return parseJson(resp);
}

export async function classifyCyberbullyingTextApi(caseId, description, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}/classify`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ description }),
  });
  return parseJson(resp);
}

export async function generateCyberbullyingComplaintApi(caseId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/cyberbullying/cases/${encodeURIComponent(caseId)}/complaint-draft`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}
