/*

 * Mobile offline sync queue for field units.

 *

 * Responders in the field may lose connectivity at any time. This queue:

 * - Persists field incident drafts locally, encrypted at rest.

 * - Gives every queued change a stable operation ID and client timestamp.

 * - Orders operations by authoring time and chains expected versions so a

 *   later offline edit never conflicts with an earlier one from the same unit.

 * - Synchronises through the batch endpoint, which makes retries idempotent.

 * - Detects version conflicts and captures remote state for manual resolution.

 * - Retains a capped audit trail of synced operations for responder confidence.

 */



import { promptForOfficerToken, clearOfficerToken } from './officerAuth.js';
import { planIncidentMerge } from './incidentDashboard.js';

import {
  getCachedJson,
  loadJson,
  purgeSecureDrafts,
  removeCached,
  saveJson,
} from './secureDraftStore.js';
import {
  OFFLINE_DATA_KEYS,
  applyHistoryRetention,
  applySyncDiagnosticsRetention,
  describePurge,
} from './offlineDataPolicy.js';

export const SYNC_QUEUE_KEY = 'kshemos.sync_queue.v1';

export const SYNC_HISTORY_KEY = 'kshemos.sync_history.v1';

export const SYNC_DIAGNOSTICS_KEY = 'kshemos.sync_diagnostics.v1';

export const SIMULATED_OFFLINE_KEY = 'kshemos.simulated_offline.v1';

export const SYNC_STATUS_CHANGED_EVENT = 'kshemos:sync-status-changed';

export const LOCAL_INCIDENT_PREFIX = 'INC-PENDING-';


/* Other draft-bearing records that must live in encrypted storage too. */
export const ENCRYPTED_DRAFT_KEYS = [
  SYNC_QUEUE_KEY,
  SYNC_HISTORY_KEY,
  SYNC_DIAGNOSTICS_KEY,
  'kshemos.cache.incidents.v2',
  'kshemos.incidents.v1',
  'kshemos.staffing.v1',
];



const BASE_URL = import.meta.env?.VITE_API_URL || '';



const legacyMemory = new Map();

const legacyFallback = {
  getItem: (k) => legacyMemory.get(k) ?? null,
  setItem: (k, v) => legacyMemory.set(k, String(v)),
  removeItem: (k) => legacyMemory.delete(k),
  clear: () => legacyMemory.clear(),
};

let injectedStorage = null;

let simulatedOffline = false;

let isSyncing = false;

let hydrationPromise = null;



/* ------------------------------------------------------------------ */
/* Storage (injected for tests; encrypted IndexedDB in the browser)    */
/* ------------------------------------------------------------------ */

export function setSyncStorage(custom) {
  injectedStorage = custom;
}

function legacyStore() {
  if (injectedStorage) return injectedStorage;

  try {
    if (
      typeof globalThis.localStorage?.getItem === 'function' &&
      typeof globalThis.localStorage?.setItem === 'function'
    ) {
      return globalThis.localStorage;
    }
  } catch {
    // fall through
  }

  return legacyFallback;
}

function readJsonFromLegacy(key, fallback) {
  try {
    const raw = legacyStore()?.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJsonToLegacy(key, value) {
  try {
    legacyStore()?.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage write issues (private mode, quota)
  }
}

async function migrateLegacyPlaintext() {
  if (injectedStorage) return;

  try {
    const legacy = globalThis.localStorage;
    if (!legacy) return;

    for (const key of ENCRYPTED_DRAFT_KEYS) {
      const raw = legacy.getItem(key);
      if (!raw) continue;

      const alreadySecure = await loadJson(key, null);
      if (alreadySecure === null) {
        const parsed = JSON.parse(raw);
        await saveJson(key, parsed);
      }

      // Remove the plaintext copy once the encrypted copy exists.
      legacy.removeItem(key);
    }
  } catch {
    // A malformed legacy payload must not block app start.
  }
}

/**
 * Load encrypted drafts into the synchronous cache. Call before first render.
 */
export function hydrateSyncQueue() {
  if (injectedStorage) return Promise.resolve();

  if (!hydrationPromise) {
    hydrationPromise = (async () => {
      await migrateLegacyPlaintext();

      await loadJson(SYNC_QUEUE_KEY, []);
      const history = await loadJson(SYNC_HISTORY_KEY, []);
      const trimmed = applyHistoryRetention(history);
      if (!Array.isArray(history) || trimmed.length !== history.length) {
        await saveJson(SYNC_HISTORY_KEY, trimmed);
      }

      const diagnostics = await loadJson(SYNC_DIAGNOSTICS_KEY, []);
      const retainedDiagnostics = normalizeSyncDiagnostics(diagnostics);
      if (JSON.stringify(retainedDiagnostics) !== JSON.stringify(diagnostics)) {
        await saveJson(SYNC_DIAGNOSTICS_KEY, retainedDiagnostics);
      }

      // Hydrate the cached feed and local fallback records so the first render
      // can read them synchronously from the encrypted cache.
      await loadJson('kshemos.cache.incidents.v2', null);
      await loadJson('kshemos.incidents.v1', []);
      await loadJson('kshemos.staffing.v1', []);

      try {
        simulatedOffline =
          globalThis.localStorage?.getItem(SIMULATED_OFFLINE_KEY) === 'true';
      } catch {
        simulatedOffline = false;
      }
    })();
  }

  return hydrationPromise;
}

function readQueue() {
  if (injectedStorage) return readJsonFromLegacy(SYNC_QUEUE_KEY, []);
  return getCachedJson(SYNC_QUEUE_KEY, []);
}

function writeQueue(queue) {
  if (injectedStorage) {
    writeJsonToLegacy(SYNC_QUEUE_KEY, queue);
  } else {
    saveJson(SYNC_QUEUE_KEY, queue);
  }

  emitSyncChange();
}

const DIAGNOSTIC_STATUSES = new Set(['pending', 'syncing', 'failed', 'conflict', 'synced']);
const DIAGNOSTIC_OUTCOMES = new Set([
  'attempt_started',
  'success',
  'replayed_success',
  'retryable_transport_failure',
  'server_failure',
  'missing_result',
  'conflict_requires_resolution',
  'automatic_rebase',
  'already_current',
  'conflict_resolved_without_write',
  'conflict_rebased_by_user',
]);
const DIAGNOSTIC_ERROR_CATEGORIES = new Set([
  'transport',
  'http_4xx',
  'http_5xx',
  'http_other',
  'missing_result',
  'version_conflict',
  'server_rejected',
]);

function sanitizeSyncDiagnostic(entry) {
  if (!entry || typeof entry !== 'object' || Array.isArray(entry)) return null;

  const timestamp = Number(entry.timestamp);
  if (
    !Number.isFinite(timestamp) ||
    !DIAGNOSTIC_STATUSES.has(entry.fromStatus) ||
    !DIAGNOSTIC_STATUSES.has(entry.toStatus) ||
    !DIAGNOSTIC_OUTCOMES.has(entry.outcome) ||
    !['create', 'update'].includes(entry.action)
  ) {
    return null;
  }

  const queueId =
    typeof entry.queueId === 'string' && /^[A-Za-z0-9_-]{1,80}$/.test(entry.queueId)
      ? entry.queueId
      : '';
  const retryCount = Number(entry.retryCount);

  return {
    queueId,
    action: entry.action,
    fromStatus: entry.fromStatus,
    toStatus: entry.toStatus,
    retryCount: Number.isFinite(retryCount) ? Math.max(0, Math.floor(retryCount)) : 0,
    outcome: entry.outcome,
    errorCategory: DIAGNOSTIC_ERROR_CATEGORIES.has(entry.errorCategory)
      ? entry.errorCategory
      : null,
    timestamp,
  };
}

function normalizeSyncDiagnostics(diagnostics, now = Date.now()) {
  if (!Array.isArray(diagnostics)) return [];

  const sanitized = diagnostics.map(sanitizeSyncDiagnostic).filter(Boolean);
  return applySyncDiagnosticsRetention(sanitized, now);
}

function writeSyncDiagnostics(diagnostics, now = Date.now()) {
  const retained = normalizeSyncDiagnostics(diagnostics, now);

  if (injectedStorage) {
    writeJsonToLegacy(SYNC_DIAGNOSTICS_KEY, retained);
  } else {
    saveJson(SYNC_DIAGNOSTICS_KEY, retained);
  }

  emitSyncChange();
}

function buildSyncDiagnostic(
  item,
  {
    fromStatus = item.status || 'pending',
    toStatus,
    outcome,
    errorCategory = null,
    retryCount = item.retryCount || 0,
  },
) {
  return {
    queueId: item.queueId,
    action: item.action,
    fromStatus,
    toStatus,
    retryCount,
    outcome,
    errorCategory,
    timestamp: Date.now(),
  };
}

function appendSyncDiagnostics(entries) {
  if (!entries.length) return;
  writeSyncDiagnostics([...readSyncDiagnostics(), ...entries]);
}

function readHistory() {
  if (injectedStorage) return readJsonFromLegacy(SYNC_HISTORY_KEY, []);
  return getCachedJson(SYNC_HISTORY_KEY, []);
}

function readSyncDiagnostics() {
  if (injectedStorage) return readJsonFromLegacy(SYNC_DIAGNOSTICS_KEY, []);
  return getCachedJson(SYNC_DIAGNOSTICS_KEY, []);
}

function writeHistory(history) {
  const retained = applyHistoryRetention(history);

  if (injectedStorage) {
    writeJsonToLegacy(SYNC_HISTORY_KEY, retained);
  } else {
    saveJson(SYNC_HISTORY_KEY, retained);
  }

  emitSyncChange();
}



/* ------------------------------------------------------------------ */
/* Connectivity                                                        */
/* ------------------------------------------------------------------ */

export function isSimulatedOffline() {
  return simulatedOffline;
}

export function setSimulatedOffline(value) {
  simulatedOffline = Boolean(value);

  try {
    if (simulatedOffline) {
      legacyStore()?.setItem(SIMULATED_OFFLINE_KEY, 'true');
    } else {
      legacyStore()?.removeItem(SIMULATED_OFFLINE_KEY);
    }
  } catch {
    // Ignore storage errors in test or private mode
  }

  emitSyncChange();

  if (!simulatedOffline && isOnline()) {
    processSyncQueue();
  }
}

export function isOnline() {
  if (simulatedOffline) return false;

  if (typeof navigator !== 'undefined' && typeof navigator.onLine === 'boolean') {
    return navigator.onLine;
  }

  return true;
}

export function emitSyncChange() {
  if (typeof globalThis.dispatchEvent === 'function' && typeof Event === 'function') {
    globalThis.dispatchEvent(new Event(SYNC_STATUS_CHANGED_EVENT));
  }
}



/* ------------------------------------------------------------------ */
/* Queue reads                                                         */
/* ------------------------------------------------------------------ */

export function getSyncQueue() {
  const queue = readQueue();
  return Array.isArray(queue) ? queue : [];
}

export function getSyncHistory() {
  const history = readHistory();
  return Array.isArray(history) ? history : [];
}

export function getSyncDiagnostics() {
  return normalizeSyncDiagnostics(readSyncDiagnostics());
}

export function getPendingCount() {
  return getSyncQueue().filter((item) => item.status === 'pending' || item.status === 'syncing').length;
}

export function getConflictCount() {
  return getSyncQueue().filter((item) => item.status === 'conflict').length;
}

export function getFailedCount() {
  return getSyncQueue().filter((item) => item.status === 'failed').length;
}

export function localIncidentIdFor(queueId) {
  return `${LOCAL_INCIDENT_PREFIX}${String(queueId).slice(-8)}`;
}



/* ------------------------------------------------------------------ */
/* Enqueue                                                             */
/* ------------------------------------------------------------------ */

export function createOperationId() {
  try {
    if (typeof globalThis.crypto?.randomUUID === 'function') {
      return globalThis.crypto.randomUUID();
    }
  } catch {
    // fall through to a non-crypto identifier
  }

  return `op-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function nextQueueId() {
  return `Q-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
}

let lastQueuedAt = 0;

/**
 * Monotonic local timestamp: two edits queued in the same millisecond still
 * retain their authoring order.
 */
function nextQueuedAt() {
  const now = Date.now();
  lastQueuedAt = now > lastQueuedAt ? now : lastQueuedAt + 1;
  return lastQueuedAt;
}

export function enqueueUpdate({ incidentId, changes, baseIncident, operationId = null }) {
  const queue = getSyncQueue();
  const queueId = nextQueueId();
  const queuedAt = nextQueuedAt();

  const newItem = {
    queueId,
    operationId: operationId || createOperationId(),
    action: 'update',
    incidentId,
    changes,
    baseVersion: baseIncident?.version ?? 1,
    baseSnapshot: baseIncident || null,
    status: 'pending',
    queuedAt,
    clientTimestamp: queuedAt,
    retryCount: 0,
    error: null,
    serverConflictData: null,
    force: false,
  };

  writeQueue([...queue, newItem]);

  return newItem;
}

export function enqueueCreate({ input, operationId = null }) {
  const queue = getSyncQueue();
  const queueId = nextQueueId();
  const queuedAt = nextQueuedAt();

  const newItem = {
    queueId,
    operationId: operationId || createOperationId(),
    action: 'create',
    incidentId: null,
    localIncidentId: localIncidentIdFor(queueId),
    input,
    status: 'pending',
    queuedAt,
    clientTimestamp: queuedAt,
    retryCount: 0,
    error: null,
    serverConflictData: null,
    force: false,
  };

  writeQueue([...queue, newItem]);

  return newItem;
}

export function discardQueueItem(queueId) {
  const queue = getSyncQueue();
  writeQueue(queue.filter((i) => i.queueId !== queueId));
}

export function retryQueueItem(queueId) {
  const queue = getSyncQueue();

  const updated = queue.map((item) => {
    if (item.queueId === queueId && item.status !== 'conflict') {
      return { ...item, status: 'pending', error: null };
    }

    return item;
  });

  writeQueue(updated);

  if (isOnline()) {
    return processSyncQueue();
  }

  return Promise.resolve({ synced: 0, conflicts: 0, failed: 0, offline: true });
}

export function clearSyncHistory() {
  writeHistory([]);
}

export function clearSyncDiagnostics() {
  writeSyncDiagnostics([]);
}



/* ------------------------------------------------------------------ */
/* Conflict resolution                                                 */
/* ------------------------------------------------------------------ */

function rebase(item, server, changes, mode, choices = {}) {
  return {
    ...item, changes, baseVersion: server.version, baseSnapshot: server,
    operationId: createOperationId(), force: false, status: 'pending',
    retryCount: 0, error: null, serverConflictData: null,
    resolutions: [...(item.resolutions || []), {
      mode, previousOperationId: item.operationId, reviewedVersion: server.version,
      fields: Object.keys(changes), at: Date.now(),
      choices: mode === 'fields' ? { ...choices } : undefined,
    }],
  };
}

function validSnapshot(item, server) {
  return server?.id === item.incidentId && Number.isSafeInteger(server?.version) &&
    server.version > 0;
}

function finishWithoutWrite(item, server, mode, fromStatus = item.status || 'pending') {
  writeHistory([{ ...item, status: 'synced', resolution: mode, syncedAt: Date.now(),
    confirmedIncident: server }, ...getSyncHistory()]);
  appendSyncDiagnostics([
    buildSyncDiagnostic(item, {
      fromStatus,
      toStatus: 'synced',
      outcome: mode === 'already_current' ? 'already_current' : 'conflict_resolved_without_write',
      errorCategory: 'version_conflict',
    }),
  ]);
  discardQueueItem(item.queueId);
}

export async function resolveConflict(queueId, resolution, choices = {}, reviewedVersion) {
  const item = getSyncQueue().find(i => i.queueId === queueId);
  if (!item) throw new Error('Queue item not found');
  const server = item.serverConflictData?.serverIncident;
  if (reviewedVersion !== undefined && reviewedVersion !== server?.version) {
    throw new Error('The incident changed. Reopen the conflict to review it.');
  }
  if (resolution === 'keep_server') {
    finishWithoutWrite(item, server, 'discarded_local');
    return { resolved: true, action: 'discarded_local' };
  }
  if (!validSnapshot(item, server) || item.status !== 'conflict') {
    throw new Error('A versioned server snapshot is required.');
  }
  const { patch, conflicts } = planIncidentMerge(item.changes, server, item.baseSnapshot);
  if (resolution === 'fields') {
    for (const field of Object.keys(conflicts)) {
      if (choices[field] === 'local') patch[field] = item.changes[field];
      else if (choices[field] !== 'server') throw new Error('Choose a value for every conflict.');
    }
  } else if (resolution === 'keep_mine' || resolution === 'merge') {
    for (const field of Object.keys(conflicts)) patch[field] = item.changes[field];
    if (resolution === 'merge') {
      for (const field of ['status', 'severity', 'assigned_to', 'linked_account', 'notes']) {
        if (choices?.[field] != null) patch[field] = choices[field];
      }
    }
  } else throw new Error('Unknown conflict resolution');

  if (!Object.keys(patch).length) {
    finishWithoutWrite(item, server, resolution);
    return { resolved: true };
  }
  updateQueueItem(queueId, current => rebase(current, server, patch, resolution, choices));
  appendSyncDiagnostics([
    buildSyncDiagnostic(item, {
      toStatus: 'pending',
      outcome: 'conflict_rebased_by_user',
      errorCategory: 'version_conflict',
      retryCount: 0,
    }),
  ]);
  return processSyncQueue({ targetQueueId: queueId });
}

/* ------------------------------------------------------------------ */
/* Batch sync                                                          */
/* ------------------------------------------------------------------ */

function ensureOperationIds() {
  let changed = false;

  const queue = getSyncQueue().map((item) => {
    if (item.operationId) return item;

    changed = true;
    return {
      ...item,
      operationId: createOperationId(),
      clientTimestamp: item.clientTimestamp ?? item.queuedAt ?? Date.now(),
    };
  });

  if (changed) writeQueue(queue);

  return queue;
}

function buildSyncItems(items) {
  return items.map((item) => {
    if (item.action === 'create') {
      return {
        queue_id: item.queueId,
        operation_id: item.operationId,
        action: 'create',
        local_incident_id: item.localIncidentId || localIncidentIdFor(item.queueId),
        create_payload: {
          ...item.input,
          operation_id: item.operationId,
        },
        client_timestamp: item.clientTimestamp ?? item.queuedAt,
        force: false,
      };
    }

    return {
      queue_id: item.queueId,
      operation_id: item.operationId,
      action: 'update',
      incident_id: item.incidentId,
      changes: {
        ...item.changes,
        operation_id: item.operationId,
      },
      expected_version: Number(item.baseVersion) || 1,
      client_timestamp: item.clientTimestamp ?? item.queuedAt,
      force: false,
    };
  });
}

function markItems(selected, mutate) {
  const ids = new Set(selected.map((item) => item.queueId));
  const queue = getSyncQueue().map((item) =>
    ids.has(item.queueId) ? { ...item, ...mutate(item) } : item,
  );

  writeQueue(queue);
}

function remapLocalIds(localIncidentId, serverIncidentId) {
  if (!localIncidentId || !serverIncidentId) return;

  const queue = getSyncQueue().map((item) => {
    if (item.incidentId !== localIncidentId) return item;

    return { ...item, incidentId: serverIncidentId };
  });

  writeQueue(queue);
}

export async function processSyncQueue({ force = false, targetQueueId = null } = {}) {
  if (!isOnline()) {
    return { synced: 0, conflicts: 0, failed: 0, offline: true };
  }

  if (isSyncing) {
    return { syncing: true };
  }

  isSyncing = true;
  emitSyncChange();

  try {
    ensureOperationIds();

    const queue = getSyncQueue();

    const itemsToProcess = queue.filter(item => {
      if (targetQueueId && item.queueId !== targetQueueId) return false;
      return item.status === 'pending' || (force && item.status === 'failed');
    });

    if (itemsToProcess.length === 0) {
      return { synced: 0, conflicts: 0, failed: 0 };
    }

    // Never predict a later edit's version before the preceding write succeeds.
    const remaining = new Set(itemsToProcess.map(item => item.queueId));
    const totals = { synced: 0, conflicts: 0, failed: 0, replayed: 0 };
    while (remaining.size && isOnline()) {
      const seen = new Set();
      const batch = [...getSyncQueue()].sort((a, b) =>
        (a.clientTimestamp ?? a.queuedAt) - (b.clientTimestamp ?? b.queuedAt)
      ).filter(item => {
        if (item.action === 'update') {
          if (seen.has(item.incidentId)) return false;
          seen.add(item.incidentId);
        }
        return remaining.has(item.queueId);
      });
      if (!batch.length) break;
      for (const item of batch) remaining.delete(item.queueId);
      const result = await sendBatch(batch, true);
      if (result.revoked) return result;
      for (const key of Object.keys(totals)) totals[key] += result[key] || 0;
    }
    return totals;
  } finally {
    isSyncing = false;
    emitSyncChange();
  }
}

async function sendBatch(itemsToProcess, allowRetry) {
  const retries = [];
  const payload = { items: buildSyncItems(itemsToProcess) };

  const token = promptForOfficerToken();

  let response;

  appendSyncDiagnostics(
    itemsToProcess.map((item) =>
      buildSyncDiagnostic(item, {
        toStatus: 'syncing',
        outcome: 'attempt_started',
      }),
    ),
  );

  try {
    response = await fetch(`${BASE_URL}/api/incidents/sync`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
  } catch (networkError) {
    markItems(itemsToProcess, (item) => ({
      status: 'pending',
      retryCount: (item.retryCount || 0) + 1,
      error: networkError.message || 'Network disconnected during sync',
    }));

    appendSyncDiagnostics(
      itemsToProcess.map((item) =>
        buildSyncDiagnostic(item, {
          fromStatus: 'syncing',
          toStatus: 'pending',
          outcome: 'retryable_transport_failure',
          errorCategory: 'transport',
          retryCount: (item.retryCount || 0) + 1,
        }),
      ),
    );

    return { synced: 0, conflicts: 0, failed: itemsToProcess.length };
  }

  if (response.status === 401) {
    clearOfficerToken();
    await clearOfflineData('session_revoked');
    return { synced: 0, conflicts: 0, failed: 0, revoked: true };
  }

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message =
      typeof body.detail === 'string'
        ? body.detail
        : `Sync failed with status ${response.status}`;

    markItems(itemsToProcess, (item) => ({
      status: 'failed',
      retryCount: (item.retryCount || 0) + 1,
      error: message,
    }));

    const errorCategory =
      response.status >= 500
        ? 'http_5xx'
        : response.status >= 400
          ? 'http_4xx'
          : 'http_other';
    appendSyncDiagnostics(
      itemsToProcess.map((item) =>
        buildSyncDiagnostic(item, {
          fromStatus: 'syncing',
          toStatus: 'failed',
          outcome: 'server_failure',
          errorCategory,
          retryCount: (item.retryCount || 0) + 1,
        }),
      ),
    );

    return { synced: 0, conflicts: 0, failed: itemsToProcess.length };
  }

  const body = await response.json();
  const results = Array.isArray(body.results) ? body.results : [];
  const byQueueId = new Map(results.map((result) => [result.queue_id, result]));

  const historyEntries = [];
  const diagnosticEntries = [];
  const counts = { synced: 0, conflicts: 0, failed: 0, replayed: 0 };

  for (const item of itemsToProcess) {
    const result = byQueueId.get(item.queueId);

    if (!result) {
      counts.failed += 1;
      updateQueueItem(item.queueId, (current) => ({
        ...current,
        status: 'failed',
        retryCount: (current.retryCount || 0) + 1,
        error: 'Server returned no result for this queued change',
      }));
      diagnosticEntries.push(
        buildSyncDiagnostic(item, {
          fromStatus: 'syncing',
          toStatus: 'failed',
          outcome: 'missing_result',
          errorCategory: 'missing_result',
          retryCount: (item.retryCount || 0) + 1,
        }),
      );
      continue;
    }

    if (result.status === 'applied') {
      counts.synced += 1;
      if (result.replayed) counts.replayed += 1;

      if (item.action === 'create') {
        const localId =
          item.localIncidentId || localIncidentIdFor(item.queueId);
        remapLocalIds(localId, result.incident?.id);
      }

      historyEntries.push({
        ...item,
        status: 'synced',
        syncedAt: Date.now(),
        confirmedIncident: result.incident,
        replayed: Boolean(result.replayed),
      });
      diagnosticEntries.push(
        buildSyncDiagnostic(item, {
          fromStatus: 'syncing',
          toStatus: 'synced',
          outcome: result.replayed ? 'replayed_success' : 'success',
        }),
      );

      if (item.action === 'update' && validSnapshot(item, result.incident) &&
          result.incident.version === item.baseVersion + 1) {
        const next = nextPendingEdit(item);
        if (next && !item.resolutions?.length && next.baseVersion === item.baseVersion) {
          updateQueueItem(next.queueId, current => ({
            ...current, baseVersion: result.incident.version, baseSnapshot: result.incident,
          }));
        }
      }
      deleteQueueItem(item.queueId);
    } else if (result.status === 'conflict') {
      const server = result.server_incident || {};
      const { patch, conflicts } = planIncidentMerge(item.changes, server, item.baseSnapshot);
      const fields = Object.keys(conflicts);
      if (allowRetry && !item.resolutions?.length && item.action === 'update' && validSnapshot(item, server) &&
          validSnapshot(item, item.baseSnapshot) && server.version > item.baseVersion && !fields.length) {
        if (!Object.keys(patch).length) {
          finishWithoutWrite(item, server, 'already_current', 'syncing');
          counts.synced += 1;
        } else {
          const next = rebase(item, server, patch, 'automatic');
          updateQueueItem(item.queueId, () => next);
          diagnosticEntries.push(
            buildSyncDiagnostic(item, {
              fromStatus: 'syncing',
              toStatus: 'pending',
              outcome: 'automatic_rebase',
              errorCategory: 'version_conflict',
              retryCount: 0,
            }),
          );
          retries.push(next);
        }
        continue;
      }
      counts.conflicts += 1;
      markQueueItemConflict(item.queueId, {
        serverIncident: server,
        conflictingFields: fields,
        message: result.error,
        diagnosticFromStatus: 'syncing',
      });
    } else {
      counts.failed += 1;

      updateQueueItem(item.queueId, (current) => ({
        ...current,
        status: 'failed',
        retryCount: (current.retryCount || 0) + 1,
        error: result.error || 'Server rejected the update',
      }));
      diagnosticEntries.push(
        buildSyncDiagnostic(item, {
          fromStatus: 'syncing',
          toStatus: 'failed',
          outcome: 'server_failure',
          errorCategory: 'server_rejected',
          retryCount: (item.retryCount || 0) + 1,
        }),
      );
    }
  }

  if (historyEntries.length > 0) {
    writeHistory([...historyEntries].reverse().concat(getSyncHistory()));
  }

  appendSyncDiagnostics(diagnosticEntries);

  if (retries.length && isOnline()) {
    const next = await sendBatch(retries, false);
    if (next.revoked) return next;
    for (const key of Object.keys(counts)) counts[key] += next[key] || 0;
  }
  return counts;
}

function nextPendingEdit(item) {
  return getSyncQueue().filter(other => other.incidentId === item.incidentId &&
    other.queueId !== item.queueId && other.status === 'pending' && !other.retryCount)
    .sort((a, b) => a.queuedAt - b.queuedAt)[0];
}

function deleteQueueItem(queueId) {
  writeQueue(getSyncQueue().filter((item) => item.queueId !== queueId));
}

function updateQueueItem(queueId, mutate) {
  writeQueue(
    getSyncQueue().map((item) => (item.queueId === queueId ? mutate(item) : item)),
  );
}



export function markQueueItemConflict(
  queueId,
  {
    serverIncident = {},
    conflictingFields = [],
    message = null,
    diagnosticFromStatus = null,
  } = {},
) {
  const item = getSyncQueue().find((queued) => queued.queueId === queueId);
  updateQueueItem(queueId, (current) => ({
    ...current,
    status: 'conflict',
    serverConflictData: {
      serverIncident,
      conflictingFields,
      message:
        message || 'Server incident was modified by another officer',
    },
  }));
  if (item) {
    appendSyncDiagnostics([
      buildSyncDiagnostic(item, {
        fromStatus: diagnosticFromStatus || item.status || 'pending',
        toStatus: 'conflict',
        outcome: 'conflict_requires_resolution',
        errorCategory: 'version_conflict',
      }),
    ]);
  }
}



/* ------------------------------------------------------------------ */
/* Local-data cleanup policy                                           */
/* ------------------------------------------------------------------ */

/**
 * Remove all locally stored field data. Call on explicit logout, on a 401
 * from the API (device/session revocation), or from the "wipe device" action.
 * A 403 means the caller lacks permission for this action, not that the
 * session is revoked, so drafts are preserved in that case.
 */
export async function clearOfflineData(reason = 'manual') {
  const queueSize = getSyncQueue().length;
  const historySize = getSyncHistory().length;
  const diagnosticsSize = getSyncDiagnostics().length;

  try {
    if (injectedStorage) {
      for (const key of OFFLINE_DATA_KEYS) {
        injectedStorage.removeItem?.(key);
      }
    } else {
      await purgeSecureDrafts();
    }
  } catch {
    // Continue: a partial wipe must still clear what it can.
  }

  for (const key of OFFLINE_DATA_KEYS) {
    removeCached(key);

    try {
      globalThis.localStorage?.removeItem(key);
    } catch {
      // ignore
    }
  }

  simulatedOffline = false;

  // Allow a later hydration (for example after signing back in) to reload.
  hydrationPromise = null;

  try {
    legacyStore()?.removeItem(SIMULATED_OFFLINE_KEY);
  } catch {
    // ignore
  }

  emitSyncChange();

  return {
    reason,
    clearedQueue: queueSize,
    clearedHistory: historySize,
    clearedDiagnostics: diagnosticsSize,
    message: describePurge(reason),
  };
}

export async function purgeExpiredLocalData(now = Date.now()) {
  const history = getSyncHistory();
  const trimmed = applyHistoryRetention(history, now);
  const removed = history.length - trimmed.length;

  if (removed > 0) {
    if (injectedStorage) {
      writeJsonToLegacy(SYNC_HISTORY_KEY, trimmed);
    } else {
      saveJson(SYNC_HISTORY_KEY, trimmed);
    }
  }

  const diagnostics = readSyncDiagnostics();
  const retainedDiagnostics = normalizeSyncDiagnostics(diagnostics, now);
  const diagnosticsRemoved =
    (Array.isArray(diagnostics) ? diagnostics.length : 0) - retainedDiagnostics.length;
  if (
    diagnosticsRemoved > 0 ||
    JSON.stringify(retainedDiagnostics) !== JSON.stringify(diagnostics)
  ) {
    writeSyncDiagnostics(retainedDiagnostics, now);
  }

  return { removed, diagnosticsRemoved };
}



/* ------------------------------------------------------------------ */
/* Automatic sync on reconnect                                         */
/* ------------------------------------------------------------------ */

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => {
    if (!isSimulatedOffline()) {
      emitSyncChange();
      processSyncQueue();
    }
  });

  window.addEventListener('offline', () => {
    emitSyncChange();
  });
}
