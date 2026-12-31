/**
 * Deterministic version-conflict classification and structured base/local/server diff utilities
 * for offline incident synchronization.
 */

export function isVersionConflictStatus(status) {
  return status === 409 || status === 412;
}

const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype']);

function isPlainObject(val) {
  if (val === null || typeof val !== 'object' || Array.isArray(val)) return false;
  const proto = Object.getPrototypeOf(val);
  return proto === Object.prototype || proto === null;
}

function isSafeKey(key) {
  return typeof key === 'string' && key.length > 0 && !FORBIDDEN_KEYS.has(key);
}

function cloneValue(val) {
  if (val === null || typeof val !== 'object') return val;
  if (Array.isArray(val)) return val.map(cloneValue);
  const out = {};
  for (const k of Object.keys(val).sort()) {
    if (!isSafeKey(k)) continue;
    out[k] = cloneValue(val[k]);
  }
  return out;
}

function valuesEqual(a, b) {
  if (a === b) return true;
  if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object') return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const keysA = Object.keys(a).sort();
  const keysB = Object.keys(b).sort();
  if (keysA.length !== keysB.length) return false;
  return keysA.every((k, i) => k === keysB[i] && valuesEqual(a[k], b[k]));
}

export function computeStructuredDiff(base = {}, local = {}, server = {}) {
  const safeBase = base && typeof base === 'object' ? base : {};
  const safeLocal = local && typeof local === 'object' ? local : {};
  const safeServer = server && typeof server === 'object' ? server : {};

  const allKeys = Array.from(
    new Set([
      ...Object.keys(safeBase),
      ...Object.keys(safeLocal),
      ...Object.keys(safeServer),
    ])
  ).sort();

  return allKeys.map((field) => {
    const baseVal = field in safeBase ? cloneValue(safeBase[field]) : undefined;
    const localVal = field in safeLocal ? cloneValue(safeLocal[field]) : baseVal;
    const serverVal = field in safeServer ? cloneValue(safeServer[field]) : baseVal;

    const localChanged = !valuesEqual(localVal, baseVal);
    const serverChanged = !valuesEqual(serverVal, baseVal);
    const hasConflict = localChanged && serverChanged && !valuesEqual(localVal, serverVal);

    return {
      field,
      base: baseVal,
      local: localVal,
      server: serverVal,
      localChanged,
      serverChanged,
      hasConflict,
    };
  });
}

function getOwnSafe(obj, key) {
  return isPlainObject(obj) && isSafeKey(key) && Object.hasOwn(obj, key);
}

function mergeArrayUnion(baseArr = [], localArr = [], serverArr = []) {
  const result = [];
  const pushUnique = (item) => {
    if (!result.some((existing) => valuesEqual(existing, item))) {
      result.push(cloneValue(item));
    }
  };
  for (const item of baseArr) {
    const inLocal = localArr.some((x) => valuesEqual(x, item));
    const inServer = serverArr.some((x) => valuesEqual(x, item));
    if (inLocal && inServer) {
      pushUnique(item);
    }
  }
  for (const item of localArr) pushUnique(item);
  for (const item of serverArr) pushUnique(item);
  return result;
}

function collectNestedDiff(base, local, server, prefix, depth, maxDepth, arrayStrategy, out) {
  const allKeys = Array.from(
    new Set([
      ...(isPlainObject(base) ? Object.keys(base) : []),
      ...(isPlainObject(local) ? Object.keys(local) : []),
      ...(isPlainObject(server) ? Object.keys(server) : []),
    ])
  )
    .filter(isSafeKey)
    .sort();

  for (const key of allKeys) {
    const path = prefix ? `${prefix}.${key}` : key;
    const hasBase = getOwnSafe(base, key);
    const hasLocal = getOwnSafe(local, key);
    const hasServer = getOwnSafe(server, key);

    const baseVal = hasBase ? base[key] : undefined;
    const localVal = hasLocal ? local[key] : undefined;
    const serverVal = hasServer ? server[key] : undefined;

    const allObjects =
      depth < maxDepth &&
      isPlainObject(localVal) &&
      isPlainObject(serverVal) &&
      (baseVal === undefined || isPlainObject(baseVal));

    const canRecurse =
      depth < maxDepth &&
      (allObjects ||
        (isPlainObject(baseVal) &&
          (localVal === undefined || isPlainObject(localVal)) &&
          (serverVal === undefined || isPlainObject(serverVal)) &&
          (isPlainObject(localVal) || isPlainObject(serverVal))));

    if (canRecurse) {
      collectNestedDiff(
        isPlainObject(baseVal) ? baseVal : {},
        isPlainObject(localVal) ? localVal : {},
        isPlainObject(serverVal) ? serverVal : {},
        path,
        depth + 1,
        maxDepth,
        arrayStrategy,
        out
      );
      continue;
    }

    const clonedBase = hasBase ? cloneValue(baseVal) : undefined;
    const clonedLocal = hasLocal ? cloneValue(localVal) : undefined;
    const clonedServer = hasServer ? cloneValue(serverVal) : undefined;

    const localDeleted = hasBase && !hasLocal;
    const serverDeleted = hasBase && !hasServer;
    const localChanged = hasBase ? !hasLocal || !valuesEqual(clonedLocal, clonedBase) : hasLocal;
    const serverChanged = hasBase ? !hasServer || !valuesEqual(clonedServer, clonedBase) : hasServer;

    let hasConflict = localChanged && serverChanged && !valuesEqual(clonedLocal, clonedServer);
    if (
      hasConflict &&
      arrayStrategy === 'union' &&
      Array.isArray(clonedLocal) &&
      Array.isArray(clonedServer) &&
      (clonedBase === undefined || Array.isArray(clonedBase))
    ) {
      hasConflict = false;
    }

    out.push({
      path,
      base: clonedBase,
      local: clonedLocal,
      server: clonedServer,
      localDeleted,
      serverDeleted,
      localChanged,
      serverChanged,
      hasConflict,
    });
  }
}

/**
 * Recursively diff base, local, and server objects into deterministic dot-path entries.
 */
export function computeNestedDiff(base = {}, local = {}, server = {}, options = {}) {
  const maxDepth = Number.isInteger(options.maxDepth) && options.maxDepth >= 0 ? options.maxDepth : 10;
  const arrayStrategy = options.arrayStrategy === 'union' ? 'union' : 'replace';

  const safeBase = isPlainObject(base) ? base : {};
  const safeLocal = isPlainObject(local) ? local : {};
  const safeServer = isPlainObject(server) ? server : {};

  const entries = [];
  collectNestedDiff(safeBase, safeLocal, safeServer, '', 0, maxDepth, arrayStrategy, entries);
  return entries;
}

function setNestedPath(target, path, value) {
  const parts = String(path).split('.').filter(isSafeKey);
  if (parts.length === 0) return;
  let curr = target;
  for (let i = 0; i < parts.length - 1; i += 1) {
    const key = parts[i];
    if (!isPlainObject(curr[key])) {
      curr[key] = {};
    }
    curr = curr[key];
  }
  curr[parts[parts.length - 1]] = cloneValue(value);
}

function deleteNestedPath(target, path) {
  const parts = String(path).split('.').filter(isSafeKey);
  if (parts.length === 0) return;
  let curr = target;
  for (let i = 0; i < parts.length - 1; i += 1) {
    const key = parts[i];
    if (!isPlainObject(curr[key])) return;
    curr = curr[key];
  }
  delete curr[parts[parts.length - 1]];
}

/**
 * Deterministically merge base, local, and server objects using nested path diffs
 * and optional per-path or global conflict resolution strategies.
 */
export function resolveThreeWayMerge(
  base = {},
  local = {},
  server = {},
  resolutions = {},
  options = {}
) {
  const strategy =
    options.strategy === 'prefer_local' || options.strategy === 'prefer_server'
      ? options.strategy
      : 'none';
  const arrayStrategy = options.arrayStrategy === 'union' ? 'union' : 'replace';
  const safeResolutions = isPlainObject(resolutions) ? resolutions : {};

  const merged = isPlainObject(base) ? cloneValue(base) : {};
  const entries = computeNestedDiff(base, local, server, {
    maxDepth: options.maxDepth,
    arrayStrategy,
  });

  const unresolvedConflicts = [];
  const appliedChanges = [];

  for (const entry of entries) {
    if (!entry.localChanged && !entry.serverChanged) continue;

    if (entry.hasConflict) {
      const explicitChoice = getOwnSafe(safeResolutions, entry.path)
        ? safeResolutions[entry.path]
        : null;
      const choice =
        explicitChoice === 'local' || explicitChoice === 'server' || explicitChoice === 'base'
          ? explicitChoice
          : strategy === 'prefer_local'
            ? 'local'
            : strategy === 'prefer_server'
              ? 'server'
              : null;

      if (!choice) {
        unresolvedConflicts.push(entry);
        continue;
      }

      if (choice === 'local') {
        if (entry.localDeleted) deleteNestedPath(merged, entry.path);
        else setNestedPath(merged, entry.path, entry.local);
        appliedChanges.push({ path: entry.path, source: 'local', resolved: true });
      } else if (choice === 'server') {
        if (entry.serverDeleted) deleteNestedPath(merged, entry.path);
        else setNestedPath(merged, entry.path, entry.server);
        appliedChanges.push({ path: entry.path, source: 'server', resolved: true });
      } else {
        if (entry.base === undefined) deleteNestedPath(merged, entry.path);
        else setNestedPath(merged, entry.path, entry.base);
        appliedChanges.push({ path: entry.path, source: 'base', resolved: true });
      }
      continue;
    }

    if (
      arrayStrategy === 'union' &&
      entry.localChanged &&
      entry.serverChanged &&
      Array.isArray(entry.local) &&
      Array.isArray(entry.server)
    ) {
      const combined = mergeArrayUnion(
        Array.isArray(entry.base) ? entry.base : [],
        entry.local,
        entry.server
      );
      setNestedPath(merged, entry.path, combined);
      appliedChanges.push({ path: entry.path, source: 'union', resolved: false });
      continue;
    }

    if (entry.localChanged && !entry.serverChanged) {
      if (entry.localDeleted) deleteNestedPath(merged, entry.path);
      else setNestedPath(merged, entry.path, entry.local);
      appliedChanges.push({ path: entry.path, source: 'local', resolved: false });
    } else if (entry.serverChanged && !entry.localChanged) {
      if (entry.serverDeleted) deleteNestedPath(merged, entry.path);
      else setNestedPath(merged, entry.path, entry.server);
      appliedChanges.push({ path: entry.path, source: 'server', resolved: false });
    } else {
      // Both changed identically
      if (entry.localDeleted) deleteNestedPath(merged, entry.path);
      else setNestedPath(merged, entry.path, entry.local);
      appliedChanges.push({ path: entry.path, source: 'both', resolved: false });
    }
  }

  return {
    merged,
    unresolvedConflicts,
    appliedChanges,
  };
}
