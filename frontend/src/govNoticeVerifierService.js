/**
 * Client service for Government Notice Authenticity & Legal Obligation Verifier (/api/gov-notice-verifier).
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

export async function analyzeGovNoticeApi(file, noticeText = '', token = '') {
  const formData = new FormData();
  formData.append('file', file);
  if (noticeText) formData.append('notice_text', noticeText);
  return parseJson(
    await fetch(`${API_BASE}/api/gov-notice-verifier/analyze`, {
      method: 'POST',
      headers: authHeaders(token, false),
      body: formData,
    })
  );
}

export async function listGovNoticeHistoryApi(token) {
  return parseJson(
    await fetch(`${API_BASE}/api/gov-notice-verifier/history`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function updateGovNoticeObligationApi(noticeId, obligationId, status, token) {
  return parseJson(
    await fetch(
      `${API_BASE}/api/gov-notice-verifier/${encodeURIComponent(noticeId)}/obligations/${encodeURIComponent(obligationId)}`,
      {
        method: 'PATCH',
        headers: authHeaders(token),
        body: JSON.stringify({ status }),
      }
    )
  );
}

export async function getGovNoticeReportApi(noticeId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/gov-notice-verifier/${encodeURIComponent(noticeId)}/report`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function deleteGovNoticeApi(noticeId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/gov-notice-verifier/${encodeURIComponent(noticeId)}`, {
      method: 'DELETE',
      headers: authHeaders(token, false),
    })
  );
}
