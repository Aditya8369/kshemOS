import test from 'node:test';
import assert from 'node:assert/strict';

import { validateUpiIntentStrict } from './qrGuardian.js';

test('validateUpiIntentStrict validates pay, collect, duplicates, and malformed URIs', () => {
  const pay = validateUpiIntentStrict('upi://pay?pa=shop@okaxis&pn=Shop&am=100&cu=INR');
  assert.equal(pay.valid, true);
  assert.equal(pay.risk_band, 'low');

  const collect = validateUpiIntentStrict('upi://collect?pa=refund@ybl&pn=Cashback');
  assert.equal(collect.valid, true);
  assert.equal(collect.risk_band, 'critical');

  const dup = validateUpiIntentStrict('upi://pay?pa=a@upi&pa=b@upi');
  assert.equal(dup.valid, false);

  const bad = validateUpiIntentStrict('https://example.com');
  assert.equal(bad.valid, false);
});
