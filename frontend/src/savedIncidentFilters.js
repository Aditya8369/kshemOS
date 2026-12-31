const STORAGE_PREFIX = 'kshemos.savedIncidentFilters.v1';

function getStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}

function analystKey(token) {
  const value = String(token || '').trim();
  if (!value) return null;

  // Store a deterministic identifier, never the analyst token itself.
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `${(hash >>> 0).toString(16)}-${value.length}`;
}

function readFilters(token, storage = getStorage()) {
  const key = analystKey(token);
  if (!key || !storage) return [];

  try {
    const parsed = JSON.parse(storage.getItem(`${STORAGE_PREFIX}.${key}`) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeFilters(token, filters, storage = getStorage()) {
  const key = analystKey(token);
  if (!key) throw new Error('An analyst session is required to save filters.');
  if (!storage) throw new Error('Local storage is unavailable.');

  storage.setItem(`${STORAGE_PREFIX}.${key}`, JSON.stringify(filters));
}

function normalizeName(name) {
  return String(name || '').trim().replace(/\s+/g, ' ');
}

function assertUniqueName(filters, name, excludeId = null) {
  const normalized = normalizeName(name);
  if (!normalized) throw new Error('Enter a name for this saved filter.');

  if (filters.some((item) =>
    item.id !== excludeId && item.name.toLowerCase() === normalized.toLowerCase()
  )) {
    throw new Error('A saved filter with this name already exists.');
  }

  return normalized;
}

export function getSavedIncidentFilters(token, storage) {
  return readFilters(token, storage);
}

export function saveIncidentFilter(token, name, filters, storage) {
  const current = readFilters(token, storage);
  const normalized = assertUniqueName(current, name);
  const item = {
    id: globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`,
    name: normalized,
    filters: { ...filters },
    updatedAt: Date.now(),
  };

  writeFilters(token, [...current, item], storage);
  return item;
}

export function updateIncidentFilter(token, id, name, filters, storage) {
  const current = readFilters(token, storage);
  const index = current.findIndex((item) => item.id === id);
  if (index < 0) throw new Error('Saved filter not found.');

  const normalized = assertUniqueName(current, name, id);
  const updated = {
    ...current[index],
    name: normalized,
    filters: { ...filters },
    updatedAt: Date.now(),
  };

  const next = current.map((item) => item.id === id ? updated : item);
  writeFilters(token, next, storage);
  return updated;
}

export function deleteIncidentFilter(token, id, storage) {
  const current = readFilters(token, storage);
  const next = current.filter((item) => item.id !== id);
  writeFilters(token, next, storage);
  return next;
}
