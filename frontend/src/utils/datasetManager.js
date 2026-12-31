export const DATASET_STORAGE_KEY = 'kshemos_custom_scam_examples';
export const DATASET_QUARANTINE_KEY = 'kshemos_custom_scam_examples_quarantine';
export const DATASET_SCHEMA_VERSION = 2;

const REQUIRED_FIELDS = [
  'id',
  'title',
  'type',
  'category',
  'scenario',
  'warningSigns',
  'safeResponse',
];

export function validateDatasetRecord(record, index = 0) {
  const label = `Record ${index + 1}`;

  if (!record || typeof record !== 'object' || Array.isArray(record)) {
    throw new Error(`${label}: expected a JSON object.`);
  }

  for (const field of REQUIRED_FIELDS) {
    if (!(field in record)) {
      throw new Error(`${label}: missing required field "${field}".`);
    }
  }

  for (const field of ['id', 'title', 'category', 'scenario', 'safeResponse']) {
    if (typeof record[field] !== 'string' || !record[field].trim()) {
      throw new Error(`${label}: "${field}" must be a non-empty string.`);
    }
  }

  if (!['suspicious', 'benign'].includes(record.type)) {
    throw new Error(`${label}: "type" must be "suspicious" or "benign".`);
  }

  if (
    !Array.isArray(record.warningSigns) ||
    record.warningSigns.length === 0 ||
    !record.warningSigns.every((item) => typeof item === 'string' && item.trim())
  ) {
    throw new Error(`${label}: "warningSigns" must be a non-empty array of strings.`);
  }

  return {
    ...record,
    id: record.id.trim(),
    title: record.title.trim(),
    category: record.category.trim(),
    scenario: record.scenario.trim(),
    safeResponse: record.safeResponse.trim(),
    warningSigns: record.warningSigns.map((item) => item.trim()),
  };
}

export function parseJsonDataset(jsonText) {
  let parsed;

  try {
    parsed = JSON.parse(jsonText);
  } catch (error) {
    throw new Error(`Invalid JSON: ${error.message}`);
  }

  if (!Array.isArray(parsed)) {
    throw new Error('Dataset must be a JSON array of scam example records.');
  }

  if (parsed.length === 0) {
    throw new Error('Dataset is empty. Add at least one record.');
  }

  return parsed.map((record, index) => validateDatasetRecord(record, index));
}

export function mergeDatasetRecords(existing = [], incoming = []) {
  const records = [...existing];
  const ids = new Map(records.map((record) => [record.id.toLowerCase(), record]));
  const content = new Set(
    records.map((record) =>
      `${record.type}|${record.category.toLowerCase()}|${record.scenario.toLowerCase()}`
    )
  );

  let added = 0;
  let skipped = 0;

  for (const record of incoming) {
    const normalized = validateDatasetRecord(record, added + skipped);
    const key = normalized.id.toLowerCase();
    const existingRecord = ids.get(key);

    if (existingRecord) {
      if (JSON.stringify(existingRecord) !== JSON.stringify(normalized)) {
        throw new Error(
          `Duplicate ID "${normalized.id}" conflicts with an existing record. No records were imported.`
        );
      }
      skipped++;
      continue;
    }

    const contentKey =
      `${normalized.type}|${normalized.category.toLowerCase()}|${normalized.scenario.toLowerCase()}`;

    if (content.has(contentKey)) {
      skipped++;
      continue;
    }

    records.push(normalized);
    ids.set(key, normalized);
    content.add(contentKey);
    added++;
  }

  return { records, added, skipped };
}

export function exportDatasetJson(records) {
  return JSON.stringify(records, null, 2);
}

export function exportDatasetCsv(records) {
  const headers = [
    'id',
    'title',
    'type',
    'category',
    'scenario',
    'warningSigns',
    'safeResponse',
  ];

  const escape = (value) => {
    const text = Array.isArray(value) ? value.join(' | ') : String(value ?? '');
    return `"${text.replace(/"/g, '""')}"`;
  };

  return [
    headers.join(','),
    ...records.map((record) => headers.map((header) => escape(record[header])).join(',')),
  ].join('\r\n');
}

export function computeDatasetChecksum(records) {
  const text = JSON.stringify(records);
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

function buildEnvelope(records) {
  return {
    schemaVersion: DATASET_SCHEMA_VERSION,
    records,
    checksum: computeDatasetChecksum(records),
    updatedAt: new Date().toISOString(),
  };
}

export function migrateDatasetEnvelope(parsed) {
  // Legacy v0: raw JSON array
  if (Array.isArray(parsed)) {
    const validated = parsed.map((record, index) => validateDatasetRecord(record, index));
    return {
      records: validated,
      fromVersion: 0,
      migrated: true,
    };
  }

  if (!parsed || typeof parsed !== 'object') {
    throw new Error('Stored dataset payload must be an array or versioned envelope object.');
  }

  const version = Number(parsed.schemaVersion);
  if (!Number.isInteger(version) || version < 1 || version > DATASET_SCHEMA_VERSION) {
    throw new Error(`Unsupported dataset schemaVersion: ${parsed.schemaVersion}`);
  }

  if (!Array.isArray(parsed.records)) {
    throw new Error('Dataset envelope "records" must be an array.');
  }

  if (version === DATASET_SCHEMA_VERSION) {
    if (typeof parsed.checksum !== 'string' || !parsed.checksum) {
      throw new Error('Dataset envelope is missing integrity checksum.');
    }
    const expected = computeDatasetChecksum(parsed.records);
    if (parsed.checksum !== expected) {
      throw new Error('Dataset integrity checksum mismatch.');
    }
    const validated = parsed.records.map((record, index) => validateDatasetRecord(record, index));
    return {
      records: validated,
      fromVersion: DATASET_SCHEMA_VERSION,
      migrated: false,
    };
  }

  // Forward migration from v1 -> v2
  const validated = parsed.records.map((record, index) => validateDatasetRecord(record, index));
  return {
    records: validated,
    fromVersion: version,
    migrated: true,
  };
}

export function loadCustomDatasetWithStatus(storage = globalThis.localStorage) {
  const raw = storage?.getItem(DATASET_STORAGE_KEY);
  if (!raw) {
    return {
      records: [],
      status: 'empty',
      schemaVersion: DATASET_SCHEMA_VERSION,
      fromVersion: null,
      migrated: false,
      recovered: false,
      quarantined: false,
      reason: null,
    };
  }

  try {
    const parsed = JSON.parse(raw);
    const result = migrateDatasetEnvelope(parsed);
    if (result.migrated && storage?.setItem) {
      storage.setItem(DATASET_STORAGE_KEY, JSON.stringify(buildEnvelope(result.records)));
    }
    return {
      records: result.records,
      status: result.migrated ? 'migrated' : 'ok',
      schemaVersion: DATASET_SCHEMA_VERSION,
      fromVersion: result.fromVersion,
      migrated: result.migrated,
      recovered: false,
      quarantined: false,
      reason: null,
    };
  } catch (error) {
    const reason = error?.message || 'Unknown dataset corruption';
    let quarantined = false;
    try {
      if (storage?.setItem) {
        storage.setItem(
          DATASET_QUARANTINE_KEY,
          JSON.stringify({
            quarantinedAt: new Date().toISOString(),
            reason,
            raw,
          })
        );
        quarantined = true;
        storage.setItem(DATASET_STORAGE_KEY, JSON.stringify(buildEnvelope([])));
      }
    } catch {
      // Storage may be read-only or full; still fail safe to empty array
    }
    return {
      records: [],
      status: 'recovered',
      schemaVersion: DATASET_SCHEMA_VERSION,
      fromVersion: null,
      migrated: false,
      recovered: true,
      quarantined,
      reason,
    };
  }
}

export function loadCustomDataset(storage = globalThis.localStorage) {
  return loadCustomDatasetWithStatus(storage).records;
}

export function saveCustomDataset(records, storage = globalThis.localStorage) {
  const validated = records.map((record, index) =>
    validateDatasetRecord(record, index)
  );

  if (!storage) {
    throw new Error('Browser storage is unavailable.');
  }

  storage.setItem(DATASET_STORAGE_KEY, JSON.stringify(buildEnvelope(validated)));
  return validated;
}
