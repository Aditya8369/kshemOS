/**
 * Client service for Android Permission Abuse & Spyware Risk Auditor (/api/permission-auditor).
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

export async function getPermissionAuditorRulesApi() {
  return parseJson(await fetch(`${API_BASE}/api/permission-auditor/rules`));
}

export async function analyzePermissionReportApi(file, token = '') {
  const formData = new FormData();
  formData.append('file', file);
  return parseJson(
    await fetch(`${API_BASE}/api/permission-auditor/analyze`, {
      method: 'POST',
      headers: authHeaders(token),
      body: formData,
    })
  );
}

export async function listPermissionAuditHistoryApi(token) {
  return parseJson(
    await fetch(`${API_BASE}/api/permission-auditor/history`, {
      headers: authHeaders(token),
    })
  );
}

export async function getPermissionAuditDetailApi(analysisId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/permission-auditor/${encodeURIComponent(analysisId)}`, {
      headers: authHeaders(token),
    })
  );
}

export async function deletePermissionAuditApi(analysisId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/permission-auditor/${encodeURIComponent(analysisId)}`, {
      method: 'DELETE',
      headers: authHeaders(token),
    })
  );
}
