/**
 * kshemOS Citizen Digital Safety Guardian - Accessibility Settings Module
 *
 * Persists and validates Voice-First Accessibility preferences in chrome.storage.local.
 * Voice Mode is strictly OFF by default to protect user privacy.
 */

export const SETTINGS_STORAGE_KEY = 'kshemosAccessibilitySettings';

export const DEFAULT_ACCESSIBILITY_SETTINGS = Object.freeze({
  voiceModeEnabled: false,
  selectedVoice: '',
  speechRate: 1.0,
  preferredLanguage: 'en-IN',
  autoReadCriticalWarnings: true,
});

export const SUPPORTED_LANGUAGES = Object.freeze([
  { code: 'en-IN', label: 'English (India)' },
  { code: 'en-US', label: 'English (US)' },
  { code: 'en-GB', label: 'English (UK)' },
  { code: 'hi-IN', label: 'Hindi (India)' },
  { code: 'ta-IN', label: 'Tamil (India)' },
  { code: 'te-IN', label: 'Telugu (India)' },
  { code: 'bn-IN', label: 'Bengali (India)' },
  { code: 'mr-IN', label: 'Marathi (India)' },
]);

/**
 * Clamp speech rate to a safe, intelligible range [0.5, 2.0].
 * @param {number|string} rate
 * @returns {number}
 */
export function sanitizeSpeechRate(rate) {
  const num = Number(rate);
  if (!Number.isFinite(num)) return DEFAULT_ACCESSIBILITY_SETTINGS.speechRate;
  return Math.min(2.0, Math.max(0.5, Math.round(num * 10) / 10));
}

/**
 * Resolve preferred language to a supported BCP-47 tag, falling back gracefully.
 * @param {string} lang
 * @returns {string}
 */
export function sanitizeLanguage(lang) {
  if (typeof lang !== 'string' || !lang.trim()) {
    return DEFAULT_ACCESSIBILITY_SETTINGS.preferredLanguage;
  }
  const trimmed = lang.trim();
  const exact = SUPPORTED_LANGUAGES.find(
    (entry) => entry.code.toLowerCase() === trimmed.toLowerCase()
  );
  if (exact) return exact.code;

  const base = trimmed.split('-')[0].toLowerCase();
  const baseMatch = SUPPORTED_LANGUAGES.find((entry) =>
    entry.code.toLowerCase().startsWith(`${base}-`)
  );
  return baseMatch ? baseMatch.code : DEFAULT_ACCESSIBILITY_SETTINGS.preferredLanguage;
}

/**
 * Merge and validate partial settings against defaults.
 * @param {Partial<typeof DEFAULT_ACCESSIBILITY_SETTINGS>} raw
 */
export function normalizeSettings(raw = {}) {
  const source = raw && typeof raw === 'object' ? raw : {};
  return {
    voiceModeEnabled: Boolean(source.voiceModeEnabled ?? DEFAULT_ACCESSIBILITY_SETTINGS.voiceModeEnabled),
    selectedVoice: typeof source.selectedVoice === 'string' ? source.selectedVoice : '',
    speechRate: sanitizeSpeechRate(source.speechRate),
    preferredLanguage: sanitizeLanguage(source.preferredLanguage),
    autoReadCriticalWarnings:
      source.autoReadCriticalWarnings === undefined
        ? DEFAULT_ACCESSIBILITY_SETTINGS.autoReadCriticalWarnings
        : Boolean(source.autoReadCriticalWarnings),
  };
}

function getDefaultStorage() {
  if (typeof chrome !== 'undefined' && chrome.storage && chrome.storage.local) {
    return chrome.storage.local;
  }
  return null;
}

/**
 * Load accessibility settings from Chrome storage (or provided storage mock).
 * @param {object|null} storage
 * @returns {Promise<typeof DEFAULT_ACCESSIBILITY_SETTINGS>}
 */
export async function loadSettings(storage = getDefaultStorage()) {
  if (!storage || typeof storage.get !== 'function') {
    return { ...DEFAULT_ACCESSIBILITY_SETTINGS };
  }

  return new Promise((resolve) => {
    try {
      storage.get([SETTINGS_STORAGE_KEY], (result) => {
        const stored = result ? result[SETTINGS_STORAGE_KEY] : undefined;
        resolve(normalizeSettings(stored));
      });
    } catch {
      resolve({ ...DEFAULT_ACCESSIBILITY_SETTINGS });
    }
  });
}

/**
 * Save accessibility settings (merged with existing stored values).
 * @param {Partial<typeof DEFAULT_ACCESSIBILITY_SETTINGS>} partial
 * @param {object|null} storage
 * @returns {Promise<typeof DEFAULT_ACCESSIBILITY_SETTINGS>}
 */
export async function saveSettings(partial, storage = getDefaultStorage()) {
  const current = await loadSettings(storage);
  const next = normalizeSettings({ ...current, ...(partial || {}) });

  if (!storage || typeof storage.set !== 'function') {
    return next;
  }

  return new Promise((resolve) => {
    try {
      storage.set({ [SETTINGS_STORAGE_KEY]: next }, () => resolve(next));
    } catch {
      resolve(next);
    }
  });
}

/**
 * Subscribe to settings changes from other extension contexts.
 * @param {(nextSettings: typeof DEFAULT_ACCESSIBILITY_SETTINGS) => void} callback
 * @returns {() => void} Unsubscribe function
 */
export function onSettingsChanged(callback) {
  if (
    typeof chrome === 'undefined' ||
    !chrome.storage ||
    !chrome.storage.onChanged ||
    typeof callback !== 'function'
  ) {
    return () => {};
  }

  const listener = (changes, areaName) => {
    if (areaName === 'local' && changes[SETTINGS_STORAGE_KEY]) {
      callback(normalizeSettings(changes[SETTINGS_STORAGE_KEY].newValue));
    }
  };
  chrome.storage.onChanged.addListener(listener);
  return () => chrome.storage.onChanged.removeListener(listener);
}
