import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (rel) => readFileSync(join(here, rel), 'utf8');

test('useIncidentFeed derives and returns feed source', () => {
  const hook = read('components/incidentDashboard/useIncidentFeed.js');
  assert.match(hook, /feedSource|source/, 'hook must track provenance');
  assert.match(hook, /return\s*\{[^}]*source/s, 'hook must return source');
});

test('OfficerCommandCenter pill reflects provenance, never unconditional HQ Synced', () => {
  const occ = read('components/OfficerCommandCenter.jsx');
  assert.match(occ, /feedSource|source\s*===\s*'backend'/);
  assert.match(occ, /Local Cache|Field Mode|Offline/);
  // The synced label may only render behind a live-backend condition.
  const syncedIdx = occ.indexOf('HQ Synced Feed');
  assert.ok(syncedIdx > -1);
  const before = occ.slice(Math.max(0, syncedIdx - 1200), syncedIdx);
  assert.match(before, /source|live|backend/i, 'synced label must be conditional on source');
});
