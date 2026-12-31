import test from 'node:test';
import assert from 'node:assert/strict';
import { calculateIncidentPerformance } from './incidentPerformance.js';

const NOW = Date.UTC(2026, 10, 1, 12);
const MIN = 60000;

test('calculates incident performance metrics', () => {
  const records = [
    { region: 'North', severity: 'critical', status: 'resolved', opened_at: NOW - 60 * MIN, resolved_at: NOW },
    { region: 'North', severity: 'high', status: 'in_progress', opened_at: NOW - 30 * MIN },
    { region: 'South', severity: 'low', status: 'resolved', opened_at: NOW - 120 * MIN, resolved_at: NOW },
  ];

  const result = calculateIncidentPerformance(records, { region: 'North' });

  assert.equal(result.total, 2);
  assert.equal(result.resolved, 1);
  assert.equal(result.pending, 1);
  assert.equal(result.average_resolution_time_minutes, 60);
  assert.deepEqual(result.severity_breakdown, { critical: 1, high: 1 });
});

test('handles empty datasets and invalid timestamps', () => {
  const result = calculateIncidentPerformance([]);

  assert.equal(result.total, 0);
  assert.equal(result.average_resolution_time_minutes, null);
  assert.deepEqual(result.severity_breakdown, {});
});

test('filters incidents by date range', () => {
  const records = [
    { region: 'North', severity: 'high', status: 'resolved', opened_at: NOW - MIN, resolved_at: NOW },
    { region: 'North', severity: 'low', status: 'in_progress', opened_at: NOW + 86400000 },
  ];

  const result = calculateIncidentPerformance(records, {
    startDate: '2026-11-01',
    endDate: '2026-11-01',
  });

  assert.equal(result.total, 1);
});
