import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { validateUrlInput } from './urlCheckService.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('validateUrlInput accepts valid http and https URLs', () => {
  const httpsRes = validateUrlInput('https://sbi.co.in/login');
  assert.equal(httpsRes.valid, true);
  assert.equal(httpsRes.protocol, 'https');

  const httpRes = validateUrlInput('http://example.com/path?a=1');
  assert.equal(httpRes.valid, true);
  assert.equal(httpRes.protocol, 'http');
});

test('validateUrlInput rejects empty, malformed, and unsafe protocols', () => {
  assert.equal(validateUrlInput('').valid, false);
  assert.equal(validateUrlInput('not-a-url').valid, false);
  assert.equal(validateUrlInput('javascript:alert(1)').valid, false);
  assert.equal(validateUrlInput('file:///etc/passwd').valid, false);
  assert.equal(validateUrlInput('data:text/html,hello').valid, false);
  assert.equal(validateUrlInput('https://bad url.com').valid, false);
});

test('LinkShieldView uses accessible labels, risk levels, and no hardcoded secrets', () => {
  const viewPath = path.join(__dirname, 'components', 'LinkShieldView.jsx');
  const source = fs.readFileSync(viewPath, 'utf8');

  assert.match(source, /htmlFor="url-reputation-input"/);
  assert.match(source, /role="progressbar"/);
  assert.match(source, /role="alert"/);
  assert.match(source, /High Risk/);
  assert.match(source, /Medium Risk/);
  assert.match(source, /Low Risk/);
  assert.doesNotMatch(source, /GOOGLE_SAFE_BROWSING_API_KEY|VIRUSTOTAL_API_KEY/);
});
