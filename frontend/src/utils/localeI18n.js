/**
 * Lightweight locale-aware formatting and English/Hindi translation resource framework.
 */

export const DEFAULT_LOCALE = 'en-IN';
export const SUPPORTED_LOCALES = ['en-IN', 'hi-IN'];

export const TRANSLATION_RESOURCES = {
  'en-IN': {
    'common.loading': 'Loading...',
    'common.empty': 'No records found.',
    'common.error': 'Something went wrong. Please try again.',
    'nav.citizenPortal': 'Citizen Portal',
    'nav.officerCenter': 'Officer Command Center',
    'validation.required': 'This field is required.',
  },
  'hi-IN': {
    'common.loading': 'लोड हो रहा है...',
    'common.empty': 'कोई रिकॉर्ड नहीं मिला।',
    'common.error': 'कुछ गलत हो गया। कृपया पुनः प्रयास करें।',
    'nav.citizenPortal': 'नागरिक पोर्टल',
    'nav.officerCenter': 'अधिकारी कमांड सेंटर',
    'validation.required': 'यह फ़ील्ड आवश्यक है।',
  },
};

export function resolveLocale(locale) {
  return SUPPORTED_LOCALES.includes(locale) ? locale : DEFAULT_LOCALE;
}

export function t(key, locale = DEFAULT_LOCALE) {
  const active = resolveLocale(locale);
  const dict = TRANSLATION_RESOURCES[active] || {};
  if (Object.prototype.hasOwnProperty.call(dict, key)) {
    return dict[key];
  }
  const fallback = TRANSLATION_RESOURCES[DEFAULT_LOCALE] || {};
  return Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
}

export function findMissingTranslationKeys() {
  const baseKeys = Object.keys(TRANSLATION_RESOURCES[DEFAULT_LOCALE]);
  const missing = {};
  for (const loc of SUPPORTED_LOCALES) {
    if (loc === DEFAULT_LOCALE) continue;
    const dict = TRANSLATION_RESOURCES[loc] || {};
    const diff = baseKeys.filter((k) => !Object.prototype.hasOwnProperty.call(dict, k));
    if (diff.length > 0) missing[loc] = diff;
  }
  return missing;
}

export function formatDateTime(isoTimestamp, locale = DEFAULT_LOCALE) {
  const dt = new Date(isoTimestamp);
  if (Number.isNaN(dt.getTime())) return '';
  return new Intl.DateTimeFormat(resolveLocale(locale), {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function formatNumber(value, locale = DEFAULT_LOCALE) {
  if (!Number.isFinite(Number(value))) return '';
  return new Intl.NumberFormat(resolveLocale(locale)).format(Number(value));
}

export function formatPercent(ratio, locale = DEFAULT_LOCALE) {
  if (!Number.isFinite(Number(ratio))) return '';
  return new Intl.NumberFormat(resolveLocale(locale), { style: 'percent', maximumFractionDigits: 1 }).format(
    Number(ratio),
  );
}

export function formatCurrency(amount, currencyCode, locale = DEFAULT_LOCALE) {
  if (!currencyCode || typeof currencyCode !== 'string') {
    throw new Error('Explicit currencyCode is required for currency formatting');
  }
  if (!Number.isFinite(Number(amount))) return '';
  return new Intl.NumberFormat(resolveLocale(locale), {
    style: 'currency',
    currency: currencyCode.toUpperCase(),
  }).format(Number(amount));
}
