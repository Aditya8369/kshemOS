export const DATASET_STORAGE_KEY = 'kshemos_custom_scam_examples';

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

export function loadCustomDataset(storage = globalThis.localStorage) {
  try {
    const raw = storage?.getItem(DATASET_STORAGE_KEY);
    return raw ? parseJsonDataset(raw) : [];
  } catch {
    return [];
  }
}

export function saveCustomDataset(records, storage = globalThis.localStorage) {
  const validated = records.map((record, index) =>
    validateDatasetRecord(record, index)
  );

  if (!storage) {
    throw new Error('Browser storage is unavailable.');
  }

  storage.setItem(DATASET_STORAGE_KEY, JSON.stringify(validated));
  return validated;
}
