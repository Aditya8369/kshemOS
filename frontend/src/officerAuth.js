/*
 * Shared officer credential lifecycle for gated stores.
 *
 * Single writer/reader contract: the token lives under one sessionStorage
 * key; prompting happens at most once per page session (reset on clear);
 * every gated store reads through here instead of hardcoding the key or
 * depending on the incident feed having prompted first (issue #524).
 */

export const OFFICER_API_TOKEN_KEY = 'kshemos.officer-api-token';

let authPromptShown = false;

export function getOfficerToken() {
  try {
    return globalThis.sessionStorage?.getItem(OFFICER_API_TOKEN_KEY)?.trim() || '';
  } catch {
    return '';
  }
}

export function promptForOfficerToken() {
  const existing = getOfficerToken();
  if (existing) return existing;
  if (typeof globalThis.window === 'undefined' || authPromptShown) return '';
  authPromptShown = true;
  const entered = globalThis.window.prompt?.('Enter the Officer API bearer token')?.trim() || '';
  if (entered) {
    try {
      globalThis.sessionStorage?.setItem(OFFICER_API_TOKEN_KEY, entered);
    } catch {
      // Session storage unavailable — token still returned for this call.
    }
    return entered;
  }
  return '';
}

export function clearOfficerToken() {
  try {
    globalThis.sessionStorage?.removeItem(OFFICER_API_TOKEN_KEY);
  } catch {
    // Ignore unavailable storage.
  }
  authPromptShown = false;
}

export function officerAuthHeaders() {
  const token = getOfficerToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}
