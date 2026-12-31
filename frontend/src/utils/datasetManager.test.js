import test from 'node:test';
import assert from 'node:assert/strict';

import {
  DATASET_STORAGE_KEY,
  DATASET_QUARANTINE_KEY,
  DATASET_SCHEMA_VERSION,
  validateDatasetRecord,
  parseJsonDataset,
  mergeDatasetRecords,
  exportDatasetJson,
  exportDatasetCsv,
  computeDatasetChecksum,
  saveCustomDataset,
  loadCustomDataset,
  loadCustomDatasetWithStatus,
} from './datasetManager.js';

const sample = {
  id: 'test-scam-1',
  title: 'Fake bank alert',
  type: 'suspicious',
  category: 'Banking',
  scenario: 'Your account will be blocked. Share your OTP.',
  warningSigns: ['Requests OTP', 'Creates urgency'],
  safeResponse: 'Never share your OTP.',
};

test('validates and normalizes a valid record', () => {
  assert.equal(validateDatasetRecord(sample).id, sample.id);
});

test('rejects invalid record types and missing fields', () => {
  assert.throws(() => validateDatasetRecord(null), /expected a JSON object/);
  assert.throws(() => validateDatasetRecord({ id: 'x' }), /missing required field/);
  assert.throws(
    () => validateDatasetRecord({ ...sample, type: 'unknown' }),
    /suspicious.*benign/
  );
});

test('parses valid JSON arrays and rejects malformed JSON', () => {
  assert.equal(parseJsonDataset(JSON.stringify([sample])).length, 1);
  assert.throws(() => parseJsonDataset('{invalid'), /Invalid JSON/);
  assert.throws(() => parseJsonDataset('{}'), /JSON array/);
  assert.throws(() => parseJsonDataset('[]'), /empty/);
});

test('rejects the entire import if any record is invalid', () => {
  assert.throws(
    () => parseJsonDataset(JSON.stringify([sample, { id: 'bad' }])),
    /Record 2/
  );
});

test('merges new records without overwriting existing records', () => {
  const incoming = [
    sample,
    { ...sample, id: 'test-scam-2', title: 'Another example', scenario: 'A different scenario.' },
  ];

  const result = mergeDatasetRecords([], incoming);
  assert.equal(result.added, 2);
  assert.equal(result.records.length, 2);
});

test('skips exact duplicates', () => {
  const result = mergeDatasetRecords([sample], [sample]);
  assert.equal(result.added, 0);
  assert.equal(result.skipped, 1);
  assert.equal(result.records.length, 1);
});

test('rejects conflicting duplicate IDs without mutating existing records', () => {
  const original = [sample];
  assert.throws(
    () => mergeDatasetRecords(original, [{ ...sample, title: 'Changed title' }]),
    /conflicts/
  );
  assert.equal(original[0].title, sample.title);
});

test('JSON export can be imported again', () => {
  const exported = exportDatasetJson([sample]);
  assert.deepEqual(parseJsonDataset(exported), [sample]);
});

test('CSV export escapes quotes and includes headers', () => {
  const csv = exportDatasetCsv([{ ...sample, title: 'Caller says "urgent"' }]);
  assert.match(csv, /^id,title,type,category/);
  assert.match(csv, /""urgent""/);
});

test('persists custom records through injected storage', () => {
  const values = new Map();
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };

  saveCustomDataset([sample], storage);
  assert.deepEqual(loadCustomDataset(storage), [sample]);
});

test('migrates legacy v0 array and v1 envelope to versioned v2 envelope with checksum', () => {
  const values = new Map();
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };

  // Legacy v0 raw array
  storage.setItem(DATASET_STORAGE_KEY, JSON.stringify([sample]));
  const resV0 = loadCustomDatasetWithStatus(storage);
  assert.equal(resV0.status, 'migrated');
  assert.equal(resV0.fromVersion, 0);
  assert.equal(resV0.schemaVersion, DATASET_SCHEMA_VERSION);
  assert.deepEqual(resV0.records, [sample]);

  const savedEnvelope = JSON.parse(values.get(DATASET_STORAGE_KEY));
  assert.equal(savedEnvelope.schemaVersion, DATASET_SCHEMA_VERSION);
  assert.equal(savedEnvelope.checksum, computeDatasetChecksum([sample]));

  // Legacy v1 envelope
  storage.setItem(DATASET_STORAGE_KEY, JSON.stringify({ schemaVersion: 1, records: [sample] }));
  const resV1 = loadCustomDatasetWithStatus(storage);
  assert.equal(resV1.status, 'migrated');
  assert.equal(resV1.fromVersion, 1);
  assert.deepEqual(resV1.records, [sample]);
});

test('quarantines corrupted JSON and checksum-mismatched payloads and recovers cleanly', () => {
  const values = new Map();
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };

  // Corrupted JSON
  storage.setItem(DATASET_STORAGE_KEY, '{corrupt json');
  const recoveredJson = loadCustomDatasetWithStatus(storage);
  assert.equal(recoveredJson.status, 'recovered');
  assert.equal(recoveredJson.recovered, true);
  assert.equal(recoveredJson.quarantined, true);
  assert.deepEqual(recoveredJson.records, []);
  const quarantine1 = JSON.parse(values.get(DATASET_QUARANTINE_KEY));
  assert.equal(quarantine1.raw, '{corrupt json');

  // Checksum mismatch
  saveCustomDataset([sample], storage);
  const tampered = JSON.parse(values.get(DATASET_STORAGE_KEY));
  tampered.records[0].title = 'Tampered title';
  storage.setItem(DATASET_STORAGE_KEY, JSON.stringify(tampered));

  const recoveredChecksum = loadCustomDatasetWithStatus(storage);
  assert.equal(recoveredChecksum.status, 'recovered');
  assert.equal(recoveredChecksum.quarantined, true);
  assert.match(recoveredChecksum.reason, /checksum mismatch/i);
  assert.deepEqual(recoveredChecksum.records, []);
});
