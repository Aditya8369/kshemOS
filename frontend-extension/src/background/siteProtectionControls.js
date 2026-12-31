/**
 * Per-site protection controls, origin normalization, and permission transparency
 * for the Citizen Digital Safety Guardian browser extension.
 */

export const MAX_ALLOWLIST_ENTRIES = 100;

export const PERMISSION_JUSTIFICATIONS = {
  storage: 'Stores your global pause state and trusted-site preferences locally without page content.',
  tabs: 'Displays the effective protection status for the active tab.',
  downloads: 'Detects suspicious remote-access tool installers before execution.',
  activeTab: 'Inspects the current tab URL only when you open the extension popup.',
};

export function classifyOrigin(input) {
  if (!input || typeof input !== 'string') {
    return { valid: false, origin: null, kind: 'invalid', warning: 'Origin must be a non-empty string.' };
  }
  try {
    const parsed = new URL(input.trim());
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return { valid: false, origin: null, kind: 'unsupported_scheme', warning: 'Only http/https origins are supported.' };
    }
    const origin = parsed.origin.toLowerCase();
    if (parsed.hostname.toLowerCase().includes('xn--')) {
      return {
        valid: true,
        origin,
        kind: 'punycode_idn',
        warning: 'Internationalized (punycode) domain detected; verify carefully before trusting.',
      };
    }
    return { valid: true, origin, kind: 'standard', warning: null };
  } catch {
    return { valid: false, origin: null, kind: 'invalid', warning: 'Malformed URL origin.' };
  }
}

export function normalizeOrigin(input) {
  const info = classifyOrigin(input);
  if (!info.valid || info.kind === 'punycode_idn') return null;
  return info.origin;
}

export function createDefaultSettings() {
  return {
    globalPaused: false,
    allowlistedOrigins: [],
    allowlistEntries: [],
    features: {
      linkScanner: true,
      remoteAccessGuard: true,
      upiShield: true,
    },
  };
}

function normalizeEntry(entry) {
  if (typeof entry === 'string') {
    const origin = normalizeOrigin(entry);
    return origin ? { origin, expiresAt: null, features: null, reason: null } : null;
  }
  if (!entry || typeof entry !== 'object') return null;
  const origin = normalizeOrigin(entry.origin);
  if (!origin) return null;
  const expiresAt =
    entry.expiresAt !== null && entry.expiresAt !== undefined && Number.isFinite(entry.expiresAt)
      ? entry.expiresAt
      : null;
  const features =
    entry.features && typeof entry.features === 'object' ? { ...entry.features } : null;
  return {
    origin,
    expiresAt,
    features,
    reason: typeof entry.reason === 'string' ? entry.reason : null,
  };
}

function isEntryActive(entry, nowMs) {
  if (!entry) return false;
  if (entry.expiresAt === null || entry.expiresAt === undefined) return true;
  return Number.isFinite(entry.expiresAt) && entry.expiresAt > nowMs;
}

export function pruneExpiredAllowlistEntries(settings, nowMs = Date.now()) {
  const rawEntries = Array.isArray(settings?.allowlistEntries) ? settings.allowlistEntries : [];
  const activeEntries = rawEntries
    .map(normalizeEntry)
    .filter((entry) => isEntryActive(entry, nowMs));

  const legacyOrigins = Array.isArray(settings?.allowlistedOrigins) ? settings.allowlistedOrigins : [];
  const mergedMap = new Map();

  for (const originStr of legacyOrigins) {
    const normalized = normalizeEntry(originStr);
    if (normalized) {
      mergedMap.set(normalized.origin, normalized);
    }
  }
  for (const entry of activeEntries) {
    mergedMap.set(entry.origin, entry);
  }

  const prunedEntries = Array.from(mergedMap.values()).sort((a, b) => a.origin.localeCompare(b.origin));
  const fullPauseOrigins = prunedEntries
    .filter((e) => !e.features)
    .map((e) => e.origin);

  return {
    ...settings,
    allowlistEntries: prunedEntries,
    allowlistedOrigins: fullPauseOrigins,
  };
}

export function addAllowlistedSite(settings, rawUrl, options = {}) {
  const origin = normalizeOrigin(rawUrl);
  if (!origin) {
    throw new Error('Invalid or unsupported site origin; only http/https origins are allowed.');
  }
  const nowMs = Number.isFinite(options.nowMs) ? options.nowMs : Date.now();
  const maxEntries =
    Number.isInteger(options.maxEntries) && options.maxEntries > 0
      ? options.maxEntries
      : MAX_ALLOWLIST_ENTRIES;
  const ttlMs =
    Number.isFinite(options.ttlMs) && options.ttlMs > 0
      ? options.ttlMs
      : null;
  const expiresAt = ttlMs ? nowMs + ttlMs : null;
  const features =
    options.features && typeof options.features === 'object' ? { ...options.features } : null;
  const reason = typeof options.reason === 'string' ? options.reason : null;

  const cleaned = pruneExpiredAllowlistEntries(settings, nowMs);
  const existing = cleaned.allowlistEntries.filter((e) => e.origin !== origin);

  if (existing.length >= maxEntries) {
    throw new Error(`Allowlist limit exceeded (max ${maxEntries} origins).`);
  }

  const nextEntries = [
    ...existing,
    { origin, expiresAt, features, reason },
  ].sort((a, b) => a.origin.localeCompare(b.origin));

  const fullPauseOrigins = nextEntries
    .filter((e) => !e.features)
    .map((e) => e.origin);

  return {
    ...cleaned,
    allowlistEntries: nextEntries,
    allowlistedOrigins: fullPauseOrigins,
  };
}

export function removeAllowlistedSite(settings, rawUrl) {
  const origin = normalizeOrigin(rawUrl);
  if (!origin) return settings;
  return {
    ...settings,
    allowlistedOrigins: (settings.allowlistedOrigins || []).filter((o) => o !== origin),
    allowlistEntries: (settings.allowlistEntries || []).filter((e) => e?.origin !== origin),
  };
}

export function getEffectiveTabProtection(settings, tabUrl, nowMs = Date.now()) {
  const baseFeatures = {
    linkScanner: true,
    remoteAccessGuard: true,
    upiShield: true,
    ...(settings?.features || {}),
  };

  if (settings?.globalPaused) {
    return {
      active: false,
      reason: 'global_paused',
      warning: 'All protections are paused globally.',
      effectiveFeatures: { linkScanner: false, remoteAccessGuard: false, upiShield: false },
    };
  }

  const classification = classifyOrigin(tabUrl);
  if (!classification.valid) {
    return {
      active: false,
      reason: 'unsupported_scheme',
      warning: 'Protection applies to http/https pages only.',
      effectiveFeatures: { linkScanner: false, remoteAccessGuard: false, upiShield: false },
    };
  }

  if (classification.kind === 'punycode_idn') {
    return {
      active: true,
      reason: 'protected_idn_warning',
      origin: classification.origin,
      originKind: classification.kind,
      warning: classification.warning,
      effectiveFeatures: { ...baseFeatures },
    };
  }

  const origin = classification.origin;
  const activeEntries = (Array.isArray(settings?.allowlistEntries) ? settings.allowlistEntries : [])
    .map(normalizeEntry)
    .filter((entry) => isEntryActive(entry, nowMs));

  const matchingEntry = activeEntries.find((entry) => entry.origin === origin);

  if (matchingEntry) {
    if (matchingEntry.features) {
      const effectiveFeatures = { ...baseFeatures };
      for (const [featureKey, paused] of Object.entries(matchingEntry.features)) {
        if (featureKey in effectiveFeatures && paused === false) {
          effectiveFeatures[featureKey] = false;
        }
      }
      const anyActive = Object.values(effectiveFeatures).some(Boolean);
      return {
        active: anyActive,
        reason: anyActive ? 'site_feature_paused' : 'site_allowlisted',
        origin,
        originKind: classification.kind,
        expiresAt: matchingEntry.expiresAt,
        warning: 'Some checks are paused for this site, which reduces protection.',
        effectiveFeatures,
      };
    }

    return {
      active: false,
      reason: 'site_allowlisted',
      origin,
      originKind: classification.kind,
      expiresAt: matchingEntry.expiresAt,
      warning: 'Checks are paused for this trusted site, which reduces protection.',
      effectiveFeatures: { linkScanner: false, remoteAccessGuard: false, upiShield: false },
    };
  }

  // Backward-compatibility check for legacy allowlistedOrigins without allowlistEntries
  if (
    !Array.isArray(settings?.allowlistEntries) &&
    (settings?.allowlistedOrigins || []).includes(origin)
  ) {
    return {
      active: false,
      reason: 'site_allowlisted',
      origin,
      originKind: classification.kind,
      warning: 'Checks are paused for this trusted site, which reduces protection.',
      effectiveFeatures: { linkScanner: false, remoteAccessGuard: false, upiShield: false },
    };
  }

  return {
    active: true,
    reason: 'protected',
    origin,
    originKind: classification.kind,
    warning: null,
    effectiveFeatures: { ...baseFeatures },
  };
}
