import test from 'node:test';
import assert from 'node:assert/strict';

import { createLocalEvidenceStore } from './evidenceStore.js';
import { createLocalJurisdictionStore } from './jurisdictionStore.js';

function quotaThrowingStorage() {
  return {
    getItem: () => null,
    setItem: () => {
      const err = new Error('QuotaExceededError');
      err.name = 'QuotaExceededError';
      throw err;
    },
    removeItem: () => {},
  };
}

test('evidence store reads back its own writes when storage.setItem throws', () => {
  const store = createLocalEvidenceStore(quotaThrowingStorage());
  const before = store.getEvidenceItems().length;
  const item = {
    file_name: 'quota-test.txt',
    case_id: 'CASE-QUOTA-1',
    category: 'document',
    raw_content: 'payload',
    source: 'manual',
  };
  const ingested = store.ingestEvidenceItem(item);
  const reread = store.getEvidenceItems({ caseId: 'CASE-QUOTA-1' });
  assert.ok(
    reread.some((i) => i.id === ingested.id),
    'shadowed write must be readable via the same store',
  );
  assert.equal(store.getEvidenceItems().length, before + 1);
});

test('jurisdiction store reads back its own writes when storage.setItem throws', () => {
  const store = createLocalJurisdictionStore(quotaThrowingStorage());
  const area = {
    id: 'SA-QUOTA-1',
    name: 'Quota Test Area',
    region: 'Central Zone',
    status: 'active',
    radius_km: 5,
  };
  store.saveServiceArea({ ...area }, { forceApply: true });
  const found = store.getServiceAreas().find((a) => a.id === 'SA-QUOTA-1');
  assert.ok(found, 'shadowed jurisdiction write must be readable');
});
