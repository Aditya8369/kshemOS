/**
 * Client service for Financial Fraud Money Flow Reconstruction (/api/money-flow).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

function authHeaders(token) {
  const clean = String(token || '').trim();
  return clean ? { Authorization: `Bearer ${clean}` } : {};
}

async function parseJson(resp) {
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = data?.detail || data?.message || `Request failed with status ${resp.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data;
}

export async function previewMoneyFlowDatasetApi(file, columnMapping = null, token = '') {
  const formData = new FormData();
  formData.append('file', file);
  if (columnMapping) formData.append('column_mapping_json', JSON.stringify(columnMapping));

  const resp = await fetch(`${API_BASE}/api/money-flow/datasets/preview`, {
    method: 'POST',
    headers: authHeaders(token),
    body: formData,
  });
  return parseJson(resp);
}

export async function ingestMoneyFlowDatasetApi(caseId, file, columnMapping = null, token = '') {
  const formData = new FormData();
  formData.append('case_id', caseId);
  formData.append('file', file);
  if (columnMapping) formData.append('column_mapping_json', JSON.stringify(columnMapping));

  const resp = await fetch(`${API_BASE}/api/money-flow/datasets/ingest`, {
    method: 'POST',
    headers: authHeaders(token),
    body: formData,
  });
  return parseJson(resp);
}

export async function reconstructMoneyFlowApi(datasetId, filters = {}, token = '') {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') params.set(k, String(v));
  });
  const qs = params.toString();
  const url = `${API_BASE}/api/money-flow/datasets/${encodeURIComponent(datasetId)}/reconstruct${qs ? `?${qs}` : ''}`;
  const resp = await fetch(url, { headers: authHeaders(token) });
  return parseJson(resp);
}

export async function exportMoneyFlowReportApi(datasetId, token = '') {
  const resp = await fetch(
    `${API_BASE}/api/money-flow/datasets/${encodeURIComponent(datasetId)}/report`,
    { headers: authHeaders(token) }
  );
  return parseJson(resp);
}
