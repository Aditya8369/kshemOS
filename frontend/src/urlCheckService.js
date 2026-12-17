/**
 * Client service for Scam Website & URL Reputation Checker (/api/url-check).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

const ALLOWED_PROTOCOLS = new Set(['http:', 'https:']);

export function validateUrlInput(rawUrl) {
  const value = String(rawUrl || '').trim();
  if (!value) {
    return { valid: false, error: 'Please enter or paste a website URL to check.' };
  }
  if (value.length > 2048) {
    return { valid: false, error: 'URL exceeds maximum allowed length of 2048 characters.' };
  }
  if (/\s/.test(value)) {
    return { valid: false, error: 'URL must not contain spaces or line breaks.' };
  }

  let parsed;
  try {
    parsed = new URL(value);
  } catch {
    return {
      valid: false,
      error: 'Enter a valid URL starting with http:// or https:// (for example, https://example.com).',
    };
  }

  const protocol = parsed.protocol.toLowerCase();
  if (!ALLOWED_PROTOCOLS.has(protocol)) {
    return {
      valid: false,
      error: `Unsupported protocol "${protocol}". Only http:// and https:// URLs are supported.`,
    };
  }

  if (!parsed.hostname) {
    return { valid: false, error: 'URL is missing a valid domain name or IP address.' };
  }

  return { valid: true, normalizedUrl: value, protocol: protocol.replace(':', ''), error: null };
}

function authHeaders(token) {
  const headers = { 'Content-Type': 'application/json' };
  const cleanToken = String(token || '').trim();
  if (cleanToken) {
    headers.Authorization = `Bearer ${cleanToken}`;
  }
  return headers;
}

async function parseJsonResponse(response) {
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

export async function analyzeUrlApi(url, token = '') {
  const response = await fetch(`${API_BASE}/api/url-check/analyze`, {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ url }),
  });
  return parseJsonResponse(response);
}

export async function getUrlHistoryApi({ limit = 10, offset = 0, token = '' } = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  const response = await fetch(`${API_BASE}/api/url-check/history?${params.toString()}`, {
    method: 'GET',
    headers: authHeaders(token),
  });
  return parseJsonResponse(response);
}

export async function getUrlHistoryDetailApi(analysisId, token = '') {
  const response = await fetch(
    `${API_BASE}/api/url-check/history/${encodeURIComponent(analysisId)}`,
    {
      method: 'GET',
      headers: authHeaders(token),
    }
  );
  return parseJsonResponse(response);
}

export async function deleteUrlHistoryApi(analysisId, token = '') {
  const response = await fetch(
    `${API_BASE}/api/url-check/history/${encodeURIComponent(analysisId)}`,
    {
      method: 'DELETE',
      headers: authHeaders(token),
    }
  );
  return parseJsonResponse(response);
}
