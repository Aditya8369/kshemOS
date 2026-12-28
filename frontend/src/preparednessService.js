/**
 * Client service for Digital Emergency Preparedness Planner (/api/preparedness).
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

export async function getPreparednessDashboardApi(token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/dashboard`, { headers: authHeaders(token, false) }));
}

export async function listPreparednessAssetsApi({ category = '', q = '' } = {}, token = '') {
  const params = new URLSearchParams();
  if (category) params.set('category', category);
  if (q) params.set('q', q);
  const qs = params.toString();
  return parseJson(await fetch(`${API_BASE}/api/preparedness/assets${qs ? `?${qs}` : ''}`, { headers: authHeaders(token, false) }));
}

export async function createPreparednessAssetApi(payload, token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/assets`, { method: 'POST', headers: authHeaders(token), body: JSON.stringify(payload) }));
}

export async function updatePreparednessAssetApi(assetId, payload, token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/assets/${encodeURIComponent(assetId)}`, { method: 'PUT', headers: authHeaders(token), body: JSON.stringify(payload) }));
}

export async function deletePreparednessAssetApi(assetId, token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/assets/${encodeURIComponent(assetId)}`, { method: 'DELETE', headers: authHeaders(token, false) }));
}

export async function listPreparednessPlansApi(token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/plans`, { headers: authHeaders(token, false) }));
}

export async function updatePreparednessPlanProgressApi(planId, payload, token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/plans/${encodeURIComponent(planId)}/progress`, { method: 'PUT', headers: authHeaders(token), body: JSON.stringify(payload) }));
}

export async function recordPreparednessReviewApi(notes, token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/reviews`, { method: 'POST', headers: authHeaders(token), body: JSON.stringify({ notes }) }));
}

export async function exportPreparednessPlanApi(token) {
  return parseJson(await fetch(`${API_BASE}/api/preparedness/export`, { headers: authHeaders(token, false) }));
}
