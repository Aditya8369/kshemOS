import test from 'node:test';
import assert from 'node:assert/strict';
import { analyzeHref, isSuspiciousHref } from '../src/content/linkScanner.js';

test('flags punycode homograph domains', () => {
  assert.equal(isSuspiciousHref('https://xn--sbi-90a.com/login'), true);
});

test('flags userinfo credential-masking URLs', () => {
  assert.equal(isSuspiciousHref('https://sbi.co.in@evil.example/kyc'), true);
});

test('flags raw IPv4 URLs with protected brand keywords in path', () => {
  assert.equal(isSuspiciousHref('http://198.51.100.12/hdfc-kyc-update'), true);
});

test('flags deep subdomain spoofing with protected brand keyword', () => {
  assert.equal(isSuspiciousHref('https://sbi.co.in.verify-account.example.com/'), true);
});

test('allows legitimate official domains', () => {
  assert.equal(isSuspiciousHref('https://www.onlinesbi.sbi/'), false);
  assert.equal(isSuspiciousHref('https://cybercrime.gov.in/'), false);
});

test('analyzeHref detects homoglyph lookalikes and unwraps redirect wrappers', () => {
  const homoglyph = analyzeHref('https://sb1-kyc.com/verify');
  assert.equal(homoglyph.suspicious, true);
  assert.ok(homoglyph.score >= 35);
  assert.ok(homoglyph.reasons.some((r) => r.startsWith('lookalike_brand:')));

  const wrapped = analyzeHref(
    'https://portal.example.org/out?redirect=https%3A%2F%2Fsbi.co.in%40evil.example%2Fkyc'
  );
  assert.equal(wrapped.suspicious, true);
  assert.equal(wrapped.unwrappedTarget, 'https://sbi.co.in@evil.example/kyc');
  assert.ok(wrapped.reasons.includes('suspicious_redirect_target'));
});

test('ignores malformed IPv4 octets outside 0-255', () => {
  const invalidIp = analyzeHref('http://999.999.999.999/hdfc-kyc');
  assert.equal(invalidIp.reasons.includes('raw_ipv4_brand_lure'), false);
});
