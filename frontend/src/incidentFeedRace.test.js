import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (rel) => readFileSync(join(here, rel), 'utf8');

test('useIncidentFeed sequences refreshes so stale responses cannot clobber newer state', () => {
  const hook = read('components/incidentDashboard/useIncidentFeed.js');
  assert.match(hook, /requestId|sequence|seq/i, 'hook must sequence requests');
  assert.match(hook, /requestId !== requestSeqRef\.current/, 'superseded requests must be dropped');
});

test('OCC incidents tab has exactly one active poller (OCC owns it, dashboard receives props)', () => {
  const occ = read('components/OfficerCommandCenter.jsx');
  assert.match(occ, /<IncidentDashboardView[^>]*externalFeed=/, 'OCC must pass its feed down');
  const dashboard = read('components/IncidentDashboardView.jsx');
  assert.match(dashboard, /useIncidentFeed\(\{ enabled: !externalFeed \}\)/, 'dashboard poller must disable when external feed present');
});
