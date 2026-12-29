const STORAGE_PREFIX = 'kshemos:';

export function savePersistedState(key, data, version = 1, ttlMs = null) {
  if (!key || !Number.isInteger(version) || version < 1) {
    throw new Error('A valid key and positive schema version are required');
  }

  const entry = {
    version,
    data,
    expiresAt: ttlMs ? Date.now() + ttlMs : null,
  };

  try {
    localStorage.setItem(
      `${STORAGE_PREFIX}${key}`,
      JSON.stringify(entry),
    );
    return true;
  } catch {
    return false;
  }
}

export function loadPersistedState(key, options = {}) {
  const { version = 1, validate = () => true, fallback = null } = options;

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
      entry.version !== version ||
      !Object.hasOwn(entry, 'data')
    ) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    if (entry.expiresAt !== null && (
      !Number.isFinite(entry.expiresAt) ||
      entry.expiresAt <= Date.now()
    )) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    if (!validate(entry.data)) {
      localStorage.removeItem(storageKey);
      return fallback;
    }

    return entry.data;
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
