import test from 'node:test';
import assert from 'node:assert/strict';
import { calculatePriorityStats } from './incidentPriorityStats.js';

test('counts incidents across all four priority levels', () => {
  const incidents = [
    { severity: 'critical' },
    { severity: 'critical' },
    { severity: 'high' },
    { severity: 'medium' },
    { severity: 'low' },
  ];

  assert.deepEqual(calculatePriorityStats(incidents), {
    critical: 2,
    high: 1,
    medium: 1,
    low: 1,
  });
});

test('returns zero counts for an empty dataset', () => {
  assert.deepEqual(calculatePriorityStats([]), {
    critical: 0,
    high: 0,
    medium: 0,
    low: 0,
  });
});

test('handles missing and unknown severity values', () => {
  assert.deepEqual(
    calculatePriorityStats([
      {},
      { severity: 'unknown' },
      { severity: 'high' },
    ]),
    { critical: 0, high: 1, medium: 0, low: 0 },
  );
});

test('recalculates counts when incident priorities change', () => {
  const incidents = [
    { id: '1', severity: 'low' },
    { id: '2', severity: 'high' },
  ];

  assert.equal(calculatePriorityStats(incidents).low, 1);

  incidents[0].severity = 'critical';

  assert.deepEqual(calculatePriorityStats(incidents), {
    critical: 1,
    high: 1,
    medium: 0,
    low: 0,
  });
});
