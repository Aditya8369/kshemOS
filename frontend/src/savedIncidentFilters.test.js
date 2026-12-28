import test from 'node:test';
import assert from 'node:assert/strict';
import {
  getSavedIncidentFilters,
  saveIncidentFilter,
  updateIncidentFilter,
  deleteIncidentFilter,
} from './savedIncidentFilters.js';

function createStorage() {
  const data = new Map();
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
  };
}

test('saves and retrieves filters for an analyst', () => {
  const storage = createStorage();
  const filters = { severity: 'critical', region: 'North Zone' };

  const saved = saveIncidentFilter('analyst-1', 'Critical North', filters, storage);

  assert.equal(saved.name, 'Critical North');
  assert.deepEqual(getSavedIncidentFilters('analyst-1', storage)[0].filters, filters);
});

test('isolates saved filters between analysts', () => {
  const storage = createStorage();

  saveIncidentFilter('analyst-1', 'My filter', { severity: 'high' }, storage);

  assert.equal(getSavedIncidentFilters('analyst-2', storage).length, 0);
});

test('rejects duplicate names without regard to case', () => {
  const storage = createStorage();

  saveIncidentFilter('analyst-1', 'Critical Cases', {}, storage);

  assert.throws(
    () => saveIncidentFilter('analyst-1', 'critical cases', {}, storage),
    /already exists/
  );
});

test('updates and renames a saved filter', () => {
  const storage = createStorage();
  const saved = saveIncidentFilter('analyst-1', 'Old name', {}, storage);

  const updated = updateIncidentFilter(
    'analyst-1',
    saved.id,
    'New name',
    { severity: 'critical' },
    storage
  );

  assert.equal(updated.name, 'New name');
  assert.deepEqual(updated.filters, { severity: 'critical' });
});

test('deletes a saved filter', () => {
  const storage = createStorage();
  const saved = saveIncidentFilter('analyst-1', 'Temporary', {}, storage);

  deleteIncidentFilter('analyst-1', saved.id, storage);

  assert.equal(getSavedIncidentFilters('analyst-1', storage).length, 0);
});

test('does not allow saving without an analyst identity', () => {
  assert.throws(
    () => saveIncidentFilter('', 'Anonymous filter', {}),
    /analyst session/
  );
});
