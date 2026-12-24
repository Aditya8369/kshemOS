/**
 * Client service for Official Identity & Contact Authenticity Verifier (/api/identity-verifier).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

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

export async function verifyOfficialIdentifierApi(identifier_type, value, token = '') {
  const resp = await fetch(`${API_BASE}/api/identity-verifier/verify`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ identifier_type, value }),
  });
  return parseJson(resp);
}

export async function searchIdentityRegistryApi({ q = '', category = '', status = '' } = {}) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (category) params.set('category', category);
  if (status) params.set('status', status);
  const qs = params.toString();
  const resp = await fetch(`${API_BASE}/api/identity-verifier/registry${qs ? `?${qs}` : ''}`);
  return parseJson(resp);
}

export async function getIdentityVerificationHistoryApi(token) {
  const resp = await fetch(`${API_BASE}/api/identity-verifier/history`, {
    headers: authHeaders(token, false),
  });
  return parseJson(resp);
}

export async function addIdentityRegistryOrgApi(payload, token) {
  const resp = await fetch(`${API_BASE}/api/identity-verifier/registry`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}
