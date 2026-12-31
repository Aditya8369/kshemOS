import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addAllowlistedSite,
  classifyOrigin,
  createDefaultSettings,
  getEffectiveTabProtection,
  normalizeOrigin,
  pruneExpiredAllowlistEntries,
  removeAllowlistedSite,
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

test('supports TTL expiry, per-feature pauses, and IDN classification', () => {
  const idn = classifyOrigin('https://xn--sbi-90a.com/login');
  assert.equal(idn.valid, true);
  assert.equal(idn.kind, 'punycode_idn');

  const now = 1_000_000;
  let settings = createDefaultSettings();
  settings = addAllowlistedSite(settings, 'https://temp.example.com', {
    nowMs: now,
    ttlMs: 5_000,
  });

  assert.equal(getEffectiveTabProtection(settings, 'https://temp.example.com', now + 1_000).active, false);
  assert.equal(getEffectiveTabProtection(settings, 'https://temp.example.com', now + 6_000).active, true);

  const pruned = pruneExpiredAllowlistEntries(settings, now + 6_000);
  assert.equal(pruned.allowlistEntries.length, 0);

  settings = addAllowlistedSite(settings, 'https://partial.example.com', {
    nowMs: now,
    features: { linkScanner: false },
  });
  const partial = getEffectiveTabProtection(settings, 'https://partial.example.com', now + 1_000);
  assert.equal(partial.active, true);
  assert.equal(partial.reason, 'site_feature_paused');
  assert.equal(partial.effectiveFeatures.linkScanner, false);
  assert.equal(partial.effectiveFeatures.remoteAccessGuard, true);
});
