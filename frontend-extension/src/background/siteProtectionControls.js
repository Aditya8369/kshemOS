/**
 * Per-site protection controls, origin normalization, and permission transparency
 * for the Citizen Digital Safety Guardian browser extension.
 */

export const PERMISSION_JUSTIFICATIONS = {
  storage: 'Stores your global pause state and trusted-site preferences locally without page content.',
  tabs: 'Displays the effective protection status for the active tab.',
  downloads: 'Detects suspicious remote-access tool installers before execution.',
  activeTab: 'Inspects the current tab URL only when you open the extension popup.',
};

export function normalizeOrigin(input) {
  if (!input || typeof input !== 'string') return null;
  try {
    const parsed = new URL(input.trim());
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
    if (parsed.hostname.includes('xn--')) return null;
    return parsed.origin.toLowerCase();
  } catch {
    return null;
  }
}

export function createDefaultSettings() {
  return {
    globalPaused: false,
    allowlistedOrigins: [],
    features: {
      linkScanner: true,
      remoteAccessGuard: true,
      upiShield: true,
    },
  };
}

export function addAllowlistedSite(settings, rawUrl) {
  const origin = normalizeOrigin(rawUrl);
  if (!origin) {
    throw new Error('Invalid or unsupported site origin; only http/https origins are allowed.');
  }
  const next = new Set(settings.allowlistedOrigins || []);
  next.add(origin);
  return { ...settings, allowlistedOrigins: Array.from(next).sort() };
}

export function removeAllowlistedSite(settings, rawUrl) {
  const origin = normalizeOrigin(rawUrl);
  if (!origin) return settings;
  return {
    ...settings,
    allowlistedOrigins: (settings.allowlistedOrigins || []).filter((o) => o !== origin),
  };
}

export function getEffectiveTabProtection(settings, tabUrl) {
  if (settings.globalPaused) {
    return { active: false, reason: 'global_paused', warning: 'All protections are paused globally.' };
  }
  const origin = normalizeOrigin(tabUrl);
  if (!origin) {
    return { active: false, reason: 'unsupported_scheme', warning: 'Protection applies to http/https pages only.' };
  }
  if ((settings.allowlistedOrigins || []).includes(origin)) {
    return {
      active: false,
      reason: 'site_allowlisted',
      origin,
      warning: 'Checks are paused for this trusted site, which reduces protection.',
    };
  }
  return { active: true, reason: 'protected', origin, warning: null };
}
