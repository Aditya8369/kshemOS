import test from 'node:test';
import assert from 'node:assert/strict';
import {
  normalizeOrigin,
  createDefaultSettings,
  addAllowlistedSite,
  removeAllowlistedSite,
  getEffectiveTabProtection,
} from '../src/background/siteProtectionControls.js';

test('normalizes http/https origins and rejects invalid or punycode hosts', () => {
  assert.equal(normalizeOrigin('https://Example.COM/path?a=1'), 'https://example.com');
  assert.equal(normalizeOrigin('javascript:alert(1)'), null);
  assert.equal(normalizeOrigin('https://xn--sbi-90a.com/'), null);
});

test('manages per-site allowlist and effective tab protection state', () => {
  let settings = createDefaultSettings();
  settings = addAllowlistedSite(settings, 'https://trusted.gov.in/portal');
  assert.deepEqual(settings.allowlistedOrigins, ['https://trusted.gov.in']);

  const paused = getEffectiveTabProtection(settings, 'https://trusted.gov.in/other');
  assert.equal(paused.active, false);
  assert.equal(paused.reason, 'site_allowlisted');

  const subdomain = getEffectiveTabProtection(settings, 'https://evil.trusted.gov.in/');
  assert.equal(subdomain.active, true);

  settings = removeAllowlistedSite(settings, 'https://trusted.gov.in');
  assert.equal(getEffectiveTabProtection(settings, 'https://trusted.gov.in/').active, true);
});
