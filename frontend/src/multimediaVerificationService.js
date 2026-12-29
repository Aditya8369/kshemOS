/**
 * Client service for Multimedia Manipulation & Context Verification Engine (/api/multimedia-verification).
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

export async function uploadMultimediaEvidenceApi(file, incidentId = '', token = '') {
  const formData = new FormData();
  formData.append('file', file);
  if (incidentId) formData.append('incident_id', incidentId);
  return parseJson(
    await fetch(`${API_BASE}/api/multimedia-verification/upload`, {
      method: 'POST',
      headers: authHeaders(token, false),
      body: formData,
    })
  );
}

export async function analyzeMultimediaEvidenceApi(evidenceId, context = {}, token = '') {
  return parseJson(
    await fetch(`${API_BASE}/api/multimedia-verification/${encodeURIComponent(evidenceId)}/analyze`, {
      method: 'POST',
      headers: authHeaders(token),
      body: JSON.stringify(context),
    })
  );
}

export async function listMultimediaHistoryApi({ limit = 20, offset = 0 } = {}, token = '') {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return parseJson(
    await fetch(`${API_BASE}/api/multimedia-verification/history?${params.toString()}`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function getMultimediaReportApi(evidenceId, token = '') {
  return parseJson(
    await fetch(`${API_BASE}/api/multimedia-verification/${encodeURIComponent(evidenceId)}/report`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function deleteMultimediaEvidenceApi(evidenceId, token = '') {
  return parseJson(
    await fetch(`${API_BASE}/api/multimedia-verification/${encodeURIComponent(evidenceId)}`, {
      method: 'DELETE',
      headers: authHeaders(token, false),
    })
  );
}
