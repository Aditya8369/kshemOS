import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  analyzeEmail,
  formatForensicReportText,
} from './cyberFeatures/phishDetect.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('analyzeEmail remains backward compatible for quick text checks', () => {
  const res = analyzeEmail(
    { name: 'Security Team', email: 'support@outlook.com' },
    'Urgent: Account Suspended',
    'Verify your account immediately by clicking http://evil.xyz/login',
    ''
  );
  assert.ok(res.risk_score > 0);
  assert.ok(Array.isArray(res.signals));
});

test('formatForensicReportText formats structured EML forensic report', () => {
  const text = formatForensicReportText({
    filename: 'sample.eml',
    sha256: 'abc123',
    risk_level: 'High Risk',
    risk_score: 85,
    metadata: { from_raw: 'spoof@evil.xyz', subject: 'Urgent' },
    authentication_analysis: { spf: { status: 'fail', meaning: 'SPF failed' } },
    findings: [{ severity: 'high', title: 'SPF Fail', description: 'SPF failed' }],
    iocs: { urls: ['https://evil.xyz'], domains: ['evil.xyz'], ips: [], emails: [] },
    disclaimer: 'Heuristic indicators only.',
  });
  assert.match(text, /KshemOS PhishDetect/);
  assert.match(text, /sample\.eml/);
  assert.match(text, /SPF: fail/);
});

test('PhishDetectView includes EML upload, Vault toggle, and accessible labels', () => {
  const viewPath = path.join(__dirname, 'components', 'PhishDetectView.jsx');
  const source = fs.readFileSync(viewPath, 'utf8');

  assert.match(source, /htmlFor="phish-eml-file"/);
  assert.match(source, /Digital Evidence Vault/);
  assert.match(source, /Export Report/);
});
