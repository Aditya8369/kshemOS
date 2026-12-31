const STORAGE_PREFIX = 'kshemos:';

function isQuotaError(err) {
  if (!err) return false;
  return (
    err.name === 'QuotaExceededError' ||
    err.name === 'NS_ERROR_DOM_QUOTA_REACHED' ||
    err.code === 22 ||
    err.code === 1014
  );
}

/**
 * Remove expired `kshemos:*` entries from localStorage and return the count removed.
 */
export function pruneExpiredEntries(nowMs = Date.now(), storage = globalThis.localStorage) {
  if (!storage || typeof storage.key !== 'function' || typeof storage.length !== 'number') {
    return 0;
  }

  const keysToRemove = [];
  for (let i = 0; i < storage.length; i += 1) {
    const k = storage.key(i);
    if (!k || !k.startsWith(STORAGE_PREFIX)) continue;
    try {
      const raw = storage.getItem(k);
      if (!raw) continue;
      const entry = JSON.parse(raw);
      if (
        entry &&
        typeof entry === 'object' &&
        entry.expiresAt !== null &&
        entry.expiresAt !== undefined &&
        (!Number.isFinite(entry.expiresAt) || entry.expiresAt <= nowMs)
      ) {
        keysToRemove.push(k);
      }
    } catch {
      keysToRemove.push(k);
    }
  }

  let removed = 0;
  for (const k of keysToRemove) {
    try {
      storage.removeItem(k);
      removed += 1;
    } catch {
      // Ignore individual removal failures.
    }
  }
  return removed;
}

/**
 * Persist versioned state and return structured diagnostics.
 * Automatically prunes expired entries and retries once on QuotaExceededError.
 */
export function savePersistedStateDetailed(key, data, version = 1, ttlMs = null) {
  if (!key || !Number.isInteger(version) || version < 1) {
    throw new Error('A valid key and positive schema version are required');
  }

  const now = Date.now();
  const entry = {
    version,
    data,
    expiresAt: ttlMs ? now + ttlMs : null,
  };

  let serialized;
  try {
    serialized = JSON.stringify(entry);
  } catch {
    return { ok: false, errorCode: 'serialization_error', prunedCount: 0 };
  }

  const storageKey = `${STORAGE_PREFIX}${key}`;
  try {
    localStorage.setItem(storageKey, serialized);
    return { ok: true, errorCode: null, prunedCount: 0 };
  } catch (err) {
    if (isQuotaError(err)) {
      const prunedCount = pruneExpiredEntries(now);
      try {
        localStorage.setItem(storageKey, serialized);
        return { ok: true, errorCode: null, prunedCount };
      } catch (retryErr) {
        return {
          ok: false,
          errorCode: isQuotaError(retryErr) ? 'quota_exceeded' : 'storage_unavailable',
          prunedCount,
        };
      }
    }
    return { ok: false, errorCode: 'storage_unavailable', prunedCount: 0 };
  }
}

export function savePersistedState(key, data, version = 1, ttlMs = null) {
  return savePersistedStateDetailed(key, data, version, ttlMs).ok;
}

export function loadPersistedState(key, options = {}) {
  const {
    version = 1,
    validate = () => true,
    fallback = null,
    migrate = null,
  } = options;

  if (!key || !Number.isInteger(version) || version < 1) {
    return fallback;
  }

  const storageKey = `${STORAGE_PREFIX}${key}`;

  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return fallback;

    const entry = JSON.parse(raw);

    if (
      !entry ||
      typeof entry !== 'object' ||
      !Number.isInteger(entry.version) ||
      entry.version < 1 ||
      !Object.hasOwn(entry, 'data')
    ) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    if (entry.expiresAt !== null && entry.expiresAt !== undefined && (
      !Number.isFinite(entry.expiresAt) ||
      entry.expiresAt <= Date.now()
    )) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    let payload = entry.data;

    if (entry.version !== version) {
      if (typeof migrate !== 'function') {
        localStorage.removeItem(storageKey);
        return fallback;
      }
      const migrated = migrate(entry.data, entry.version, version);
      if (migrated === undefined || !validate(migrated)) {
        localStorage.removeItem(storageKey);
        return fallback;
      }
      payload = migrated;
      const remainingTtl =
        entry.expiresAt !== null && entry.expiresAt !== undefined
          ? Math.max(1, entry.expiresAt - Date.now())
          : null;
      savePersistedStateDetailed(key, payload, version, remainingTtl);
      return payload;
    }

    if (!validate(payload)) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    return payload;
  } catch {
    try {
      localStorage.removeItem(storageKey);
    } catch {
      // Storage may be unavailable.
    }
    return fallback;
  }
}

export function removePersistedState(key) {
  if (!key) return;
  try {
    localStorage.removeItem(`${STORAGE_PREFIX}${key}`);
  } catch {
    // Storage may be unavailable.
  }
}

/**
 * Subscribe to cross-tab `storage` updates for a specific `kshemos:*` key.
 * Returns an unsubscribe callback.
 */
export function subscribePersistedState(key, callback, options = {}) {
  const {
    version = 1,
    validate = () => true,
    target = globalThis.window ?? globalThis,
  } = options;

  if (!key || typeof callback !== 'function' || !target || typeof target.addEventListener !== 'function') {
    return () => {};
  }

  const storageKey = `${STORAGE_PREFIX}${key}`;
  const listener = (event) => {
    if (!event || event.key !== storageKey) return;
    if (event.newValue === null || event.newValue === undefined) {
      callback(null, { removed: true, key });
      return;
    }
    try {
      const entry = JSON.parse(event.newValue);
      if (
        !entry ||
        typeof entry !== 'object' ||
        entry.version !== version ||
        !Object.hasOwn(entry, 'data')
      ) {
        return;
      }
      if (
        entry.expiresAt !== null &&
        entry.expiresAt !== undefined &&
        (!Number.isFinite(entry.expiresAt) || entry.expiresAt <= Date.now())
      ) {
        return;
      }
      if (!validate(entry.data)) return;
      callback(entry.data, { removed: false, key, version: entry.version });
    } catch {
      // Ignore malformed cross-tab payloads.
    }
  };

  target.addEventListener('storage', listener);
  return () => {
    if (typeof target.removeEventListener === 'function') {
      target.removeEventListener('storage', listener);
    }
  };
}
