export const SCAM_CHECK_HISTORY_KEY = 'kshemos.scam-check-history.v1';
export const MAX_HISTORY_ENTRIES = 20;

function getDefaultStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}

function sanitizeClaimLabel(value) {
  const cleaned = String(value || '')
    .replace(/\d{4,}/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 40);
  return cleaned || 'Unspecified caller';
}

export function createScamCheckSummary(result, claimLabel = '', now = Date.now()) {
  if (!result || typeof result !== 'object') return null;

  const score = Number(result.risk_score);
  return {
    id: `CHK-${now}-${Math.floor(Math.random() * 1000)}`,
    checkedAt: now,
    riskScore: Number.isFinite(score) ? Math.max(0, Math.min(100, Math.round(score))) : 0,
    riskBand: String(result.risk_band || 'low').toLowerCase(),
    matchedCount: Array.isArray(result.matched_patterns) ? result.matched_patterns.length : 0,
    claimLabel: sanitizeClaimLabel(claimLabel),
  };
}

export function loadScamCheckHistory(storage = getDefaultStorage()) {
  if (!storage || typeof storage.getItem !== 'function') return [];
  try {
    const raw = storage.getItem(SCAM_CHECK_HISTORY_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((entry) => entry && typeof entry === 'object' && typeof entry.id === 'string')
      .slice(0, MAX_HISTORY_ENTRIES)
      .map((entry) => ({
        id: entry.id,
        checkedAt: Number(entry.checkedAt) || 0,
        riskScore: Math.max(0, Math.min(100, Number(entry.riskScore) || 0)),
        riskBand: String(entry.riskBand || 'low').toLowerCase(),
        matchedCount: Math.max(0, Number(entry.matchedCount) || 0),
        claimLabel: sanitizeClaimLabel(entry.claimLabel),
      }));
  } catch {
    return [];
  }
}

export function recordScamCheckSummary(history, result, claimLabel = '', { now = Date.now(), storage = getDefaultStorage() } = {}) {
  const entry = createScamCheckSummary(result, claimLabel, now);
  if (!entry) return Array.isArray(history) ? history : [];

  const next = [entry, ...(Array.isArray(history) ? history : [])].slice(0, MAX_HISTORY_ENTRIES);
  if (storage && typeof storage.setItem === 'function') {
    try {
      storage.setItem(SCAM_CHECK_HISTORY_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota or access errors
    }
  }
  return next;
}

export function clearScamCheckHistory(storage = getDefaultStorage()) {
  if (storage && typeof storage.removeItem === 'function') {
    try {
      storage.removeItem(SCAM_CHECK_HISTORY_KEY);
    } catch {
      // Ignore storage access errors
    }
  }
  return [];
}
