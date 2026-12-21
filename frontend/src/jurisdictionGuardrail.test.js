import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  countActiveIncidentsForArea,
  validateBoundaryLocally,
} from './jurisdictionStore.js';

const here = dirname(fileURLToPath(import.meta.url));

function installStorage(incidents) {
  globalThis.localStorage = {
    getItem: (k) => (k === 'kshemos.incidents.v1' ? JSON.stringify(incidents) : null),
    setItem: () => {},
    removeItem: () => {},
  };
  globalThis.window = { localStorage: globalThis.localStorage };
}

test('countActiveIncidentsForArea counts open incidents in the area region', () => {
  installStorage([
    { id: 'INC-1', region: 'Central Zone', status: 'new' },
    { id: 'INC-2', region: 'Central Zone', status: 'in_progress' },
    { id: 'INC-3', region: 'Central Zone', status: 'resolved' },
    { id: 'INC-4', region: 'North Zone', status: 'new' },
  ]);
  try {
    assert.equal(
      countActiveIncidentsForArea({ region: 'Central Zone' }),
      2,
    );
    assert.equal(countActiveIncidentsForArea({ region: 'North Zone' }), 1);
    assert.equal(countActiveIncidentsForArea(null), 0);
  } finally {
    delete globalThis.window;
    delete globalThis.localStorage;
  }
});

test('guardrail fires on real counts: deactivation and low capacity', () => {
  const existing = {
    id: 'SA-1',
    region: 'Central Zone',
    status: 'active',
    radius_km: 10,
    capacity_limit_points: 40,
  };
  const deactivated = validateBoundaryLocally(existing, { ...existing, status: 'inactive' }, 5);
  assert.equal(deactivated.requiresReview, true);

  const lowCapacity = validateBoundaryLocally(existing, { ...existing, capacity_limit_points: 10 }, 5);
  assert.equal(lowCapacity.requiresReview, true);
});

test('no call site forges the active-case count', () => {
  for (const rel of [
    'jurisdictionStore.js',
    'components/jurisdiction/ServiceAreaMapManager.jsx',
    'components/jurisdiction/JurisdictionConfigView.jsx',
  ]) {
    const source = readFileSync(join(here, rel), 'utf8');
    assert.doesNotMatch(
      source,
      /validateBoundaryLocally\([^)]*,\s*2\s*\)/,
      `${rel} must not pass a hardcoded count of 2`,
    );
    assert.doesNotMatch(
      source,
      /validateBoundary\([^)]*,\s*2\s*\)/,
      `${rel} must not pass a hardcoded count of 2`,
    );
  }
});
