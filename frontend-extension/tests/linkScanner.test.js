import test from 'node:test';
import assert from 'node:assert/strict';
import { isSuspiciousHref } from '../src/content/linkScanner.js';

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
