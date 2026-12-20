import test from 'node:test';
import assert from 'node:assert/strict';
import { getScamAnalysisErrorMessage } from './scamAnalysisState.js';

test('returns the original error message', () => {
  assert.equal(
    getScamAnalysisErrorMessage(new Error('Service unavailable')),
    'Service unavailable'
  );
});

test('returns fallback for empty errors', () => {
  assert.equal(
    getScamAnalysisErrorMessage(new Error('')),
    'Scam analysis failed. Please try again.'
  );
});

test('returns fallback for non-Error values', () => {
  assert.equal(
    getScamAnalysisErrorMessage(null),
    'Scam analysis failed. Please try again.'
  );
});
