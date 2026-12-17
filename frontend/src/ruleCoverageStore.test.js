import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createEmptyCoverage,
  applyCoverageAnalysis,
  getCoverageStats,
} from './ruleCoverageStore.js';

const definitions = [
  { id: 'threat:a', name: 'a', category: 'threat' },
  { id: 'threat:b', name: 'b', category: 'threat' },
  { id: 'payment:c', name: 'c', category: 'payment' },
];

test('empty coverage has zero triggered rules', () => {
  const stats = getCoverageStats(definitions, createEmptyCoverage());
  assert.equal(stats.total, 3);
  assert.equal(stats.triggered, 0);
  assert.equal(stats.neverTriggered, 3);
  assert.equal(stats.coveragePercent, 0);
});

test('analysis records unique matched rules', () => {
  const coverage = applyCoverageAnalysis(
    createEmptyCoverage(),
    ['threat:a', 'threat:a', 'payment:c']
  );

  const stats = getCoverageStats(definitions, coverage);
  assert.equal(coverage.analyses, 1);
  assert.equal(stats.triggered, 2);
  assert.equal(stats.neverTriggered, 1);
  assert.equal(stats.coveragePercent, 67);
});

test('frequent rules are ordered by match count', () => {
  let coverage = createEmptyCoverage();

  coverage = applyCoverageAnalysis(coverage, ['threat:a', 'payment:c']);
  coverage = applyCoverageAnalysis(coverage, ['threat:a']);

  const stats = getCoverageStats(definitions, coverage);
  assert.equal(stats.frequent[0].id, 'threat:a');
  assert.equal(stats.frequent[0].count, 2);
});

test('empty definitions do not produce invalid percentages', () => {
  const stats = getCoverageStats([], createEmptyCoverage());
  assert.equal(stats.total, 0);
  assert.equal(stats.coveragePercent, 0);
});
