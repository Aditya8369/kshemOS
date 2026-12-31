import test from 'node:test';
import assert from 'node:assert/strict';

import {
  DEFAULT_LOCALE,
  t,
  resolveLocale,
  findMissingTranslationKeys,
  formatDateTime,
  formatLocaleDate,
  formatNumber,
  formatPercent,
  formatCurrency,
  formatCurrencyINR,
  formatPlural,
  resolveWithFallback,
  validateTranslationTemplates,
} from './localeI18n.js';

test('resolves supported locales and falls back to default', () => {
  assert.equal(resolveLocale('hi-IN'), 'hi-IN');
  assert.equal(resolveLocale('fr-FR'), 'en-IN');
  assert.equal(t('nav.citizenPortal', 'hi-IN'), 'नागरिक पोर्टल');
  assert.equal(t('nav.citizenPortal', 'unknown'), 'Citizen Portal');
  assert.deepEqual(findMissingTranslationKeys(), {});
});

test('formats numbers, percentages, dates, and explicit-currency amounts', () => {
  assert.ok(formatNumber(12345, 'en-IN').length > 0);
  assert.ok(formatPercent(0.854, 'en-IN').includes('85.4'));
  assert.ok(formatDateTime('2026-12-16T10:00:00Z', 'en-IN').length > 0);
  assert.ok(formatCurrency(5000, 'INR', 'en-IN').includes('5,000'));
  assert.throws(() => formatCurrency(5000, '', 'en-IN'));
});

test('builtin translation templates pass validation', () => {
  const result = validateTranslationTemplates();
  assert.equal(result.valid, true);
  assert.deepEqual(result.errors, []);
});

test('validateTranslationTemplates catches missing placeholders and malformed braces', () => {
  const badResources = {
    'en-IN': {
      greeting: 'Alert for {scam_type}: call {helpline}',
    },
    'hi-IN': {
      greeting: 'Alert for {scam_type}',
    },
  };
  const missingResult = validateTranslationTemplates(badResources, 'en-IN');
  assert.equal(missingResult.valid, false);
  assert.ok(missingResult.errors.some((e) => e.error.includes('helpline')));

  const malformedResources = {
    'en-IN': {
      greeting: 'Alert {broken',
    },
    'hi-IN': {
      greeting: 'ok',
    },
  };
  const malformedResult = validateTranslationTemplates(malformedResources, 'en-IN');
  assert.equal(malformedResult.valid, false);
  assert.ok(malformedResult.errors.some((e) => e.error.includes('Malformed')));
});

test('resolveWithFallback returns deterministic fallback metadata for unsupported locale', () => {
  const supported = resolveWithFallback('common.loading', 'hi-IN');
  assert.equal(supported.locale, 'hi-IN');
  assert.equal(supported.fallbackUsed, false);

  const unsupported = resolveWithFallback('common.loading', 'fr-FR');
  assert.equal(unsupported.locale, DEFAULT_LOCALE);
  assert.equal(unsupported.requestedLocale, 'fr-FR');
  assert.equal(unsupported.fallbackUsed, true);
  assert.equal(unsupported.value, 'Loading...');
});

test('resolveWithFallback handles missing keys gracefully without throwing', () => {
  const missing = resolveWithFallback('nonexistent.key', 'hi-IN');
  assert.equal(missing.value, 'nonexistent.key');
  assert.equal(missing.fallbackUsed, true);
  assert.equal(missing.locale, DEFAULT_LOCALE);
});

test('resolveLocale supports BCP-47 tags, underscores, and case-insensitive matching', () => {
  assert.equal(resolveLocale('hi'), 'hi-IN');
  assert.equal(resolveLocale('hi_IN'), 'hi-IN');
  assert.equal(resolveLocale('HI-in'), 'hi-IN');
  assert.equal(resolveLocale('en-US'), 'en-IN');
  assert.equal(resolveLocale('fr-FR'), 'en-IN');
  assert.equal(resolveLocale(null), 'en-IN');
});

test('formatPlural, formatCurrencyINR, and formatLocaleDate handle valid and invalid inputs', () => {
  assert.equal(
    formatPlural(0, { zero: 'No alerts', one: '{count} alert', other: '{count} alerts' }, 'en-IN'),
    'No alerts',
  );
  assert.equal(
    formatPlural(1, { one: '{count} alert', other: '{count} alerts' }, 'en-IN'),
    '1 alert',
  );
  assert.equal(
    formatPlural(3, { one: '{count} alert', other: '{count} alerts' }, 'en-IN'),
    '3 alerts',
  );
  assert.ok(formatCurrencyINR(2500, 'en-IN').includes('2,500'));
  assert.equal(formatCurrencyINR(NaN, 'en-IN'), '');
  assert.equal(formatCurrencyINR(null, 'en-IN'), '');
  assert.ok(formatLocaleDate('2026-12-16T10:00:00Z', 'en-IN').length > 0);
  assert.equal(formatLocaleDate('not-a-date', 'en-IN'), '');
  assert.equal(formatLocaleDate(null, 'en-IN'), '');
});
