/**
 * Deterministic version-conflict classification and structured base/local/server diff utilities
 * for offline incident synchronization.
 */

export function isVersionConflictStatus(status) {
  return status === 409 || status === 412;
}

function cloneValue(val) {
  if (val === null || typeof val !== 'object') return val;
  if (Array.isArray(val)) return val.map(cloneValue);
  const out = {};
  for (const k of Object.keys(val).sort()) {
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
