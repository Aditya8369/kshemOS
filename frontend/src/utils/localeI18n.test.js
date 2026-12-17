import test from 'node:test';
import assert from 'node:assert/strict';
import {
  t,
  resolveLocale,
  findMissingTranslationKeys,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatCurrency,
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
