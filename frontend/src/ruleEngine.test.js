import test from 'node:test';
import assert from 'node:assert/strict';
import { analyzeScamTranscript, askCitizenAssistantLocally } from './ruleEngine.js';

test('flags digital arrest language as critical', () => {
  const result = analyzeScamTranscript(
    'This is the CBI. You are under digital arrest and must transfer the verification amount now.',
    'CBI officer'
  );

  assert.equal(result.risk_band, 'critical');
  assert.ok(result.risk_score >= 75);
  assert.ok(result.matched_patterns.some((pattern) => pattern.includes('digital arrest')));
});

test('keeps benign language low-risk', () => {
  const result = analyzeScamTranscript(
    'I am calling to confirm your loan appointment for tomorrow afternoon.',
    'bank officer'
  );

  assert.equal(result.risk_band, 'low');
  assert.ok(result.risk_score < 25);
});

test('answers broader scam-style questions with a useful safety response', () => {
  const answer = askCitizenAssistantLocally(
    'I received a customs message asking for payment to release a parcel and avoid a court notice.',
    'English'
  );

  assert.match(answer, /customs|parcel|official|verify/i);
});

test('provides explainable evidence for triggered detection rules', () => {
  const result = analyzeScamTranscript(
    'This is the CBI. You are under digital arrest. Do not disconnect. Transfer the verification amount now.',
    'CBI officer'
  );

  assert.ok(Array.isArray(result.rule_trace));
  assert.equal(result.rule_trace.length, 10);
  assert.ok(result.rule_trace.some((rule) => rule.matched && rule.contribution > 0));
  assert.ok(result.rule_trace.filter((rule) => rule.matched).every((rule) => rule.explanation.length > 0));
  assert.equal(result.risk_summary.score, result.risk_score);
  assert.equal(result.risk_summary.risk_band, result.risk_band);
});

test('explains unmatched rules without adding risk contributions', () => {
  const result = analyzeScamTranscript(
    'I am calling to confirm your appointment for tomorrow afternoon.',
    'local service'
  );

  assert.ok(result.rule_trace.every((rule) => rule.explanation.length > 0));
  assert.ok(result.rule_trace.filter((rule) => !rule.matched).every((rule) => rule.contribution === 0 && rule.matched_terms.length === 0));
  assert.equal(result.risk_summary.triggered_rules, 0);
});
