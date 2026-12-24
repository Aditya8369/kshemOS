/**
 * Client service for SIM-Swap & Account Takeover Early Warning Center (/api/sim-swap-warning).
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

export async function ingestSimSwapEventApi(payload, token) {
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/events`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function listSimSwapEventsApi(filters = {}, token = '') {
  const params = new URLSearchParams();
  if (filters.event_type) params.set('event_type', filters.event_type);
  if (filters.category) params.set('category', filters.category);
  const qs = params.toString();
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/events${qs ? `?${qs}` : ''}`, {
    headers: authHeaders(token, false),
  });
  return parseJson(resp);
}

export async function runSimSwapAnalysisApi(options = {}, token = '') {
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/analyze`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify(options),
  });
  return parseJson(resp);
}

export async function listSimSwapAlertsApi(token) {
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/alerts`, {
    headers: authHeaders(token, false),
  });
  return parseJson(resp);
}

export async function updateSimSwapAlertApi(alertId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/alerts/${encodeURIComponent(alertId)}`, {
    method: 'PATCH',
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  return parseJson(resp);
}

export async function getSimSwapOverviewApi(token) {
  const resp = await fetch(`${API_BASE}/api/sim-swap-warning/overview`, {
    headers: authHeaders(token, false),
  });
  return parseJson(resp);
}
