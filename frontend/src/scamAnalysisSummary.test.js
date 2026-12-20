import test from 'node:test';
import assert from 'node:assert/strict';
import { buildScamAnalysisSummary } from './scamAnalysisSummary.js';

test('builds a complete scam analysis summary', () => {
  const result = {
    risk_score: 85,
    risk_band: 'High Risk',
    recommendation: 'Do not share personal information.',
    rule_trace: [
      { label: 'Urgency pressure', matched: true },
      { label: 'Unmatched rule', matched: false },
    ],
  };

  const evidence = [
    { keyword: 'pay immediately', category: 'urgency' },
    { keyword: 'share OTP', category: 'payment' },
  ];

  const summary = buildScamAnalysisSummary(result, evidence);

  assert.match(summary, /Risk Score: 85/);
  assert.match(summary, /Risk Category: High Risk/);
  assert.match(summary, /pay immediately/);
  assert.match(summary, /share OTP/);
  assert.match(summary, /Urgency pressure/);
  assert.match(summary, /Do not share personal information/);
  assert.doesNotMatch(summary, /Unmatched rule/);
});

test('handles missing analysis details', () => {
  const summary = buildScamAnalysisSummary({});

  assert.match(summary, /Risk Score: N\/A/);
  assert.match(summary, /Risk Category: N\/A/);
  assert.match(summary, /Matched Patterns: None detected/);
  assert.match(summary, /No recommendation available/);
});

test('removes duplicate matched patterns', () => {
  const summary = buildScamAnalysisSummary(
    { rule_trace: [{ label: 'Urgency', matched: true }] },
    [{ keyword: 'Urgency' }]
  );

  assert.equal((summary.match(/Urgency/g) || []).length, 1);
});