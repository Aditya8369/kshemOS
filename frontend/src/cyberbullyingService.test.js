import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  CYBERBULLYING_CATEGORY_OPTIONS,
  validateCaseForm,
} from './cyberbullyingService.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('validateCaseForm accepts valid case input and rejects invalid fields', () => {
  assert.equal(
    validateCaseForm({
      title: 'Harassment Case',
      platform: 'Instagram',
      description: 'Repeated threatening messages from fake account.',
      incident_date: '2026-12-18',
    }).valid,
    true
  );

  assert.equal(validateCaseForm({ title: 'ab', platform: 'X', description: 'Valid desc' }).valid, false);
  assert.equal(validateCaseForm({ title: 'Valid', platform: '', description: 'Valid desc' }).valid, false);
  assert.equal(validateCaseForm({ title: 'Valid', platform: 'X', description: 'abc' }).valid, false);
});

test('CYBERBULLYING_CATEGORY_OPTIONS includes all 7 expected categories', () => {
  assert.equal(CYBERBULLYING_CATEGORY_OPTIONS.length, 7);
});

test('CyberbullyingCenterView includes emergency 112/1930 banner and accessible labels', () => {
  const viewPath = path.join(__dirname, 'components', 'CyberbullyingCenterView.jsx');
  const source = fs.readFileSync(viewPath, 'utf8');

  assert.match(source, /112/);
  assert.match(source, /1930/);
  assert.match(source, /cybercrime\.gov\.in/);
  assert.match(source, /htmlFor="cb-case-title"/);
  assert.match(source, /role="alert"/);
});
