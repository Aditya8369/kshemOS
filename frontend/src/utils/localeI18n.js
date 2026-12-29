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

function escapeHtmlValue(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function extractTemplatePlaceholders(template) {
  const placeholders = new Set();
  if (typeof template !== 'string') return placeholders;
  // Detect stray unescaped braces
  const stripped = template.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, (_, key) => {
    placeholders.add(key);
    return '';
  });
  if (stripped.includes('{') || stripped.includes('}')) {
    throw new Error(`Malformed placeholder in template: ${template}`);
  }
  return placeholders;
}

export function resolveWithFallback(key, locale = DEFAULT_LOCALE, vars = null) {
  const requestedLocale = typeof locale === 'string' && locale.trim() ? locale.trim() : DEFAULT_LOCALE;
  const supported = SUPPORTED_LOCALES.includes(requestedLocale);
  let activeLocale = supported ? requestedLocale : DEFAULT_LOCALE;
  let fallbackUsed = !supported;

  const activeDict = TRANSLATION_RESOURCES[activeLocale] || {};
  const baseDict = TRANSLATION_RESOURCES[DEFAULT_LOCALE] || {};

  let raw;
  if (Object.prototype.hasOwnProperty.call(activeDict, key)) {
    raw = activeDict[key];
  } else if (Object.prototype.hasOwnProperty.call(baseDict, key)) {
    raw = baseDict[key];
    activeLocale = DEFAULT_LOCALE;
    fallbackUsed = true;
  } else {
    raw = key;
    activeLocale = DEFAULT_LOCALE;
    fallbackUsed = true;
  }

  const missingVariables = [];
  let value = raw;
  if (vars && typeof vars === 'object' && typeof raw === 'string') {
    value = raw.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, (_, name) => {
      if (Object.prototype.hasOwnProperty.call(vars, name) && vars[name] !== undefined && vars[name] !== null) {
        return escapeHtmlValue(vars[name]);
      }
      if (!missingVariables.includes(name)) missingVariables.push(name);
      return `{${name}}`;
    });
  }

  return {
    value,
    locale: activeLocale,
    requestedLocale,
    fallbackUsed,
    missingVariables,
  };
}

export function validateTranslationTemplates(resources = TRANSLATION_RESOURCES, baseLocale = DEFAULT_LOCALE) {
  const errors = [];
  const baseDict = resources[baseLocale] || {};
  const baseKeys = Object.keys(baseDict);
  const basePlaceholders = {};

  for (const key of baseKeys) {
    try {
      basePlaceholders[key] = extractTemplatePlaceholders(baseDict[key]);
    } catch (err) {
      errors.push({ locale: baseLocale, key, error: err.message });
    }
  }

  for (const [loc, dict] of Object.entries(resources)) {
    if (loc === baseLocale) continue;
    for (const key of baseKeys) {
      if (!Object.prototype.hasOwnProperty.call(dict, key)) {
        errors.push({ locale: loc, key, error: 'Missing translation key' });
        continue;
      }
      let locPlaceholders;
      try {
        locPlaceholders = extractTemplatePlaceholders(dict[key]);
      } catch (err) {
        errors.push({ locale: loc, key, error: err.message });
        continue;
      }
      const expected = basePlaceholders[key] || new Set();
      for (const name of expected) {
        if (!locPlaceholders.has(name)) {
          errors.push({ locale: loc, key, error: `Missing placeholder {${name}}` });
        }
      }
      for (const name of locPlaceholders) {
        if (!expected.has(name)) {
          errors.push({ locale: loc, key, error: `Unexpected placeholder {${name}}` });
        }
      }
    }
  }

  return { valid: errors.length === 0, errors };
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
