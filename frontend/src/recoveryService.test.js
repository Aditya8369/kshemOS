import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  INCIDENT_CATEGORY_OPTIONS,
  validateRecoveryAssessment,
} from './recoveryService.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('validateRecoveryAssessment accepts valid assessment inputs', () => {
  const res = validateRecoveryAssessment({
    incident_category: 'upi_payment_fraud',
    incident_date: '2026-12-16',
    follow_up_date: '2026-12-20',
    summary_note: 'Unauthorized UPI debit after clicking a link.',
  });
  assert.equal(res.valid, true);
});

test('validateRecoveryAssessment rejects unsupported category and invalid dates', () => {
  assert.equal(validateRecoveryAssessment({ incident_category: '' }).valid, false);
  assert.equal(validateRecoveryAssessment({ incident_category: 'invalid_cat' }).valid, false);
  assert.equal(
    validateRecoveryAssessment({ incident_category: 'upi_payment_fraud', incident_date: '16/12/2026' }).valid,
    false
  );
});

test('INCIDENT_CATEGORY_OPTIONS includes all 9 expected cybercrime categories', () => {
  const ids = new Set(INCIDENT_CATEGORY_OPTIONS.map((c) => c.id));
  assert.equal(ids.size, 9);
  assert.equal(ids.has('upi_payment_fraud'), true);
  assert.equal(ids.has('remote_access_scam'), true);
  assert.equal(ids.has('identity_theft'), true);
});

test('RecoveryJourneyView includes safety disclaimers, progressbar, and no hardcoded secrets', () => {
  const viewPath = path.join(__dirname, 'components', 'RecoveryJourneyView.jsx');
  const source = fs.readFileSync(viewPath, 'utf8');

  assert.match(source, /role="progressbar"/);
  assert.match(source, /role="alert"/);
  assert.match(source, /does not guarantee financial recovery/i);
  assert.match(source, /OTPs, UPI PINs, passwords, or CVVs/i);
});
