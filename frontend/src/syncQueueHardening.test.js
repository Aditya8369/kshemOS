import test from 'node:test';
import { overlaySyncQueue, updateIncident } from './incidentStore.js';
import assert from 'node:assert/strict';
import {
  clearOfflineData,
  enqueueCreate,
  enqueueUpdate,
  getSyncDiagnostics,
  getSyncHistory,
  getSyncQueue,
  markQueueItemConflict,
  processSyncQueue,
  purgeExpiredLocalData,
  resolveConflict,
  retryQueueItem,
  setSyncStorage,
  SYNC_HISTORY_KEY,
  SYNC_DIAGNOSTICS_KEY,
  SYNC_QUEUE_KEY,
  clearSyncDiagnostics,
} from './syncQueue.js';
import {
  SYNCED_HISTORY_TTL_MS,
  SYNC_DIAGNOSTICS_LIMIT,
  SYNC_DIAGNOSTICS_TTL_MS,
} from './offlineDataPolicy.js';

function memoryStorage() {
  const store = new Map();
  return {
    store,
    getItem: (k) => store.get(k) ?? null,
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
    clear: () => store.clear(),
  };
}

let storage;

function resetStorage() {
  storage = memoryStorage();
  setSyncStorage(storage);
  globalThis.fetch = undefined;
}

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  };
}

function installedResponse(incidentById) {
  return (body) =>
    jsonResponse({
      applied_count: body.items.length,
      conflict_count: 0,
      failed_count: 0,
      replayed_count: 0,
      results: body.items.map((item) => ({
        queue_id: item.queue_id,
        operation_id: item.operation_id,
        status: 'applied',
        incident:
          incidentById[item.incident_id] ||
          incidentById[item.local_incident_id] || {
            id: 'INC-0001',
            version: 2,
          },
      })),
    });
}

test('a retried push reuses the same operation ID', async () => {
  resetStorage();

  const item = enqueueUpdate({
    incidentId: 'INC-0100',
    changes: { status: 'in_progress' },
    baseIncident: { id: 'INC-0100', version: 1 },
  });

  const operationId = item.operationId;
  assert.ok(operationId);

  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push(JSON.parse(options.body));
    throw new TypeError('network dropped');
  };

  const first = await processSyncQueue();
  assert.equal(first.failed, 1);
  assert.equal(calls[0].items[0].operation_id, operationId);
  assert.equal(
    getSyncDiagnostics().find((entry) => entry.outcome === 'retryable_transport_failure')
      .retryCount,
    1,
  );

  const queued = getSyncQueue()[0];
  assert.equal(queued.status, 'pending');
  assert.equal(queued.operationId, operationId, 'retry must keep the same ID');

  globalThis.fetch = async (url, options) => {
    calls.push(JSON.parse(options.body));
    return jsonResponse({
      applied_count: 1,
      conflict_count: 0,
      failed_count: 0,
      replayed_count: 0,
      results: [
        {
          queue_id: queued.queueId,
          operation_id: operationId,
          status: 'applied',
          incident: { id: 'INC-0100', version: 2 },
        },
      ],
    });
  };

  await retryQueueItem(queued.queueId);

  assert.equal(calls.length, 2);  assert.equal(calls[1].items[0].operation_id, operationId);
  assert.equal(getSyncQueue().length, 0);
  assert.equal(getSyncHistory().length, 1);
  assert.deepEqual(
    getSyncDiagnostics()
      .filter(({ outcome }) => outcome !== 'attempt_started')
      .map(({ queueId, outcome, retryCount, toStatus }) => ({
        queueId,
        outcome,
        retryCount,
        toStatus,
      })),
    [
      {
        queueId: item.queueId,
        outcome: 'retryable_transport_failure',
        retryCount: 1,
        toStatus: 'pending',
      },
      {
        queueId: item.queueId,
        outcome: 'success',
        retryCount: 1,
        toStatus: 'synced',
      },
    ],
  );
});

test('consecutive offline edits chain expected versions instead of conflicting', async () => {
  resetStorage();

  const first = enqueueUpdate({
    incidentId: 'INC-0200',
    changes: { severity: 'high' },
    baseIncident: { id: 'INC-0200', version: 1 },
  });
  const second = enqueueUpdate({
    incidentId: 'INC-0200',
    changes: { status: 'resolved' },
    baseIncident: { id: 'INC-0200', version: 1 },
  });

  const payload = { items: [] };
  globalThis.fetch = async (url, options) => {
    const batch = JSON.parse(options.body);
    assert.equal(batch.items.length, 1);
    payload.items.push(...batch.items);
    return installedResponse({
      'INC-0200': { id: 'INC-0200', version: payload.items.length + 1 },
    })(batch);
  };

  const result = await processSyncQueue();
  assert.equal(result.synced, 2);
  assert.equal(result.conflicts, 0);

  assert.deepEqual(
    payload.items.map((item) => item.expected_version),
    [1, 2],
  );
  assert.deepEqual(
    payload.items.map((item) => item.operation_id),
    [first.operationId, second.operationId],
  );
  assert.equal(getSyncQueue().length, 0);
});

test('out-of-order queue entries are sent by authoring timestamp', async () => {
  resetStorage();

  const earlier = enqueueUpdate({
    incidentId: 'INC-0300',
    changes: { severity: 'high' },
    baseIncident: { id: 'INC-0300', version: 1 },
  });
  const later = enqueueUpdate({
    incidentId: 'INC-0300',
    changes: { status: 'resolved' },
    baseIncident: { id: 'INC-0300', version: 2 },
  });

  // Force the in-memory queue into reverse array order while keeping the
  // authoring timestamps intact.
  storage.setItem(
    SYNC_QUEUE_KEY,
    JSON.stringify([
      { ...later, queuedAt: later.queuedAt, clientTimestamp: later.clientTimestamp },
      { ...earlier, queuedAt: earlier.queuedAt, clientTimestamp: earlier.clientTimestamp },
    ]),
  );

  const payload = { items: [] };
  globalThis.fetch = async (url, options) => {
    const batch = JSON.parse(options.body);
    assert.equal(batch.items.length, 1);
    payload.items.push(...batch.items);
    return installedResponse({})(batch);
  };

  await processSyncQueue();

  const severityIndex = payload.items.findIndex(
    (item) => item.changes?.severity === 'high',
  );
  const resolvedIndex = payload.items.findIndex(
    (item) => item.changes?.status === 'resolved',
  );

  assert.ok(severityIndex >= 0 && resolvedIndex >= 0);
  assert.ok(
    severityIndex < resolvedIndex,
    'earlier authored change should be applied first',
  );
  assert.equal(payload.items[severityIndex].expected_version, 1);
  assert.equal(payload.items[resolvedIndex].expected_version, 2);
});

test('offline create remaps dependent draft updates to the server ID', async () => {
  resetStorage();

  const created = enqueueCreate({
    input: {
      category: 'fraud_tx',
      description: 'Offline field draft',
      region: 'West Zone',
    },
  });
  const localId = created.localIncidentId;
  assert.ok(localId.startsWith('INC-PENDING-'));

  const dependent = enqueueUpdate({
    incidentId: localId,
    changes: { status: 'in_progress' },
    baseIncident: { id: localId, version: 1 },
  });

  globalThis.fetch = async () =>
    jsonResponse({
      applied_count: 1,
      conflict_count: 0,
      failed_count: 0,
      replayed_count: 0,
      results: [
        {
          queue_id: created.queueId,
          operation_id: created.operationId,
          status: 'applied',
          incident: { id: 'INC-0450', version: 1 },
        },
      ],
    });

  await processSyncQueue({ targetQueueId: created.queueId });

  const remaining = getSyncQueue().find((item) => item.queueId === dependent.queueId);
  assert.ok(remaining);
  assert.equal(remaining.incidentId, 'INC-0450');

  let payload;
  globalThis.fetch = async (url, options) => {
    payload = JSON.parse(options.body);
    return installedResponse({ 'INC-0450': { id: 'INC-0450', version: 2 } })(payload);
  };

  await processSyncQueue();

  assert.equal(payload.items[0].incident_id, 'INC-0450');
  assert.equal(payload.items[0].expected_version, 1);
});

test('merge resolution creates a fresh operation ID and sends merged fields', async () => {
  resetStorage();

  const item = enqueueUpdate({
    incidentId: 'INC-0500',
    changes: { status: 'in_progress', notes: 'Local note' },
    baseIncident: { id: 'INC-0500', version: 1 },
  });

  markQueueItemConflict(item.queueId, {
    serverIncident: { id: 'INC-0500', version: 2, status: 'escalated' },
    conflictingFields: ['status'],
    message: 'Server changed this incident',
  });

  let payload;
  globalThis.fetch = async (url, options) => {
    payload = JSON.parse(options.body);
    return installedResponse({ 'INC-0500': { id: 'INC-0500', version: 3 } })(payload);
  };

  await resolveConflict(item.queueId, 'merge', {
    status: 'triaged',
    notes: 'Local note',
  });

  const sent = payload.items[0];
  assert.notEqual(sent.operation_id, item.operationId);
  assert.equal(sent.force, false);
  assert.equal(sent.expected_version, 2);
  assert.equal(sent.changes.status, 'triaged');
  assert.equal(sent.changes.notes, 'Local note');
  assert.equal(getSyncQueue().length, 0);
});

test('a permission error keeps drafts, while a revoked session wipes them', async () => {
  resetStorage();

  enqueueUpdate({
    incidentId: 'INC-0700',
    changes: { status: 'in_progress' },
    baseIncident: { id: 'INC-0700', version: 1 },
  });

  globalThis.fetch = async () => jsonResponse({ detail: 'Access forbidden' }, 403);
  const forbidden = await processSyncQueue();

  assert.equal(forbidden.failed, 1);
  assert.equal(getSyncQueue().length, 1, '403 must not destroy drafts');

  globalThis.fetch = async () => jsonResponse({ detail: 'Unauthorized' }, 401);
  const revoked = await processSyncQueue({ force: true });

  assert.equal(revoked.revoked, true);
  assert.equal(getSyncQueue().length, 0, '401 must purge local data');
});

test('logout wipes encrypted drafts, history, diagnostics, and cached incident data', async () => {
  resetStorage();

  enqueueUpdate({
    incidentId: 'INC-0600',
    changes: { status: 'in_progress' },
    baseIncident: { id: 'INC-0600', version: 1 },
  });

  storage.setItem(
    SYNC_HISTORY_KEY,
    JSON.stringify([
      {
        queueId: 'Q-OLD',
        status: 'synced',
        syncedAt: Date.now(),
        confirmedIncident: { id: 'INC-0600', version: 2 },
      },
    ]),
  );
  storage.setItem('kshemos.cache.incidents.v2', '{"incidents":[]}');
  storage.setItem(
    SYNC_DIAGNOSTICS_KEY,
    JSON.stringify([
      {
        queueId: 'Q-DIAG',
        action: 'update',
        fromStatus: 'pending',
        toStatus: 'failed',
        retryCount: 1,
        outcome: 'server_failure',
        errorCategory: 'http_5xx',
        timestamp: Date.now(),
      },
    ]),
  );

  const result = await clearOfflineData('logout');

  assert.equal(result.clearedQueue, 1);
  assert.equal(result.clearedHistory, 1);
  assert.equal(result.clearedDiagnostics, 1);
  assert.equal(getSyncQueue().length, 0);
  assert.equal(getSyncHistory().length, 0);
  assert.equal(getSyncDiagnostics().length, 0);
  assert.equal(storage.getItem(SYNC_DIAGNOSTICS_KEY), null);
  assert.equal(storage.getItem('kshemos.cache.incidents.v2'), null);
});

test('sync diagnostics contain sanitized retry metadata and exclude private payloads', async () => {
  resetStorage();
  const item = enqueueUpdate({
    incidentId: 'INC-PRIVATE-42',
    changes: { notes: 'Informant name and phone +91 90000 12345' },
    baseIncident: { id: 'INC-PRIVATE-42', version: 1 },
  });
  globalThis.fetch = async () => {
    throw new TypeError('Network lost for +91 90000 12345 with bearer-secret');
  };

  await processSyncQueue();

  const diagnostic = getSyncDiagnostics().find(
    (entry) => entry.outcome === 'retryable_transport_failure',
  );
  assert.equal(diagnostic.queueId, item.queueId);
  assert.equal(diagnostic.action, 'update');
  assert.equal(diagnostic.fromStatus, 'syncing');
  assert.equal(diagnostic.toStatus, 'pending');
  assert.equal(diagnostic.retryCount, 1);
  assert.equal(diagnostic.outcome, 'retryable_transport_failure');
  assert.equal(diagnostic.errorCategory, 'transport');

  const serialized = storage.getItem(SYNC_DIAGNOSTICS_KEY);
  for (const privateValue of [
    'INC-PRIVATE-42',
    'Informant name',
    '+91 90000 12345',
    'bearer-secret',
    'Network lost',
  ]) {
    assert.equal(serialized.includes(privateValue), false);
  }
  assert.deepEqual(Object.keys(diagnostic).sort(), [
    'action',
    'errorCategory',
    'fromStatus',
    'outcome',
    'queueId',
    'retryCount',
    'timestamp',
    'toStatus',
  ]);
});

test('sync diagnostics distinguish conflicts that need user resolution', async () => {
  resetStorage();
  const item = enqueueUpdate({
    incidentId: 'INC-0300',
    changes: { status: 'in_progress' },
    baseIncident: { id: 'INC-0300', version: 1, status: 'open' },
  });
  globalThis.fetch = async () =>
    jsonResponse({
      results: [
        {
          queue_id: item.queueId,
          status: 'conflict',
          error: 'Private server details are not diagnostic metadata',
          server_incident: {
            id: 'INC-0300',
            version: 2,
            status: 'escalated',
            notes: 'Private note',
          },
        },
      ],
    });

  await processSyncQueue();

  const diagnostic = getSyncDiagnostics().find(
    (entry) => entry.outcome === 'conflict_requires_resolution',
  );
  assert.equal(diagnostic.outcome, 'conflict_requires_resolution');
  assert.equal(diagnostic.fromStatus, 'syncing');
  assert.equal(diagnostic.toStatus, 'conflict');
  assert.equal(diagnostic.errorCategory, 'version_conflict');
  assert.equal(storage.getItem(SYNC_DIAGNOSTICS_KEY).includes('Private note'), false);
  assert.equal(
    storage.getItem(SYNC_DIAGNOSTICS_KEY).includes('Private server details'),
    false,
  );
});

test('sync diagnostics expire, remain capped, and can be cleared', async () => {
  resetStorage();
  const now = Date.now();
  const record = (queueId, timestamp) => ({
    queueId,
    action: 'update',
    fromStatus: 'pending',
    toStatus: 'synced',
    retryCount: 0,
    outcome: 'success',
    errorCategory: null,
    timestamp,
  });
  const diagnostics = [
    record('Q-EXPIRED', now - SYNC_DIAGNOSTICS_TTL_MS - 1),
    ...Array.from({ length: SYNC_DIAGNOSTICS_LIMIT + 1 }, (_, index) =>
      record(`Q-${index}`, now - SYNC_DIAGNOSTICS_LIMIT + index),
    ),
  ];
  storage.setItem(SYNC_DIAGNOSTICS_KEY, JSON.stringify(diagnostics));

  const result = await purgeExpiredLocalData(now);

  assert.equal(result.diagnosticsRemoved, 2);
  assert.equal(getSyncDiagnostics().length, SYNC_DIAGNOSTICS_LIMIT);
  assert.equal(getSyncDiagnostics()[0].queueId, 'Q-1');
  clearSyncDiagnostics();
  assert.deepEqual(getSyncDiagnostics(), []);
});

test('synced history is retained for a bounded window only', async () => {
  resetStorage();

  const now = Date.now();
  storage.setItem(
    SYNC_HISTORY_KEY,
    JSON.stringify([
      { queueId: 'Q-NEW', status: 'synced', syncedAt: now - 1000 },
      {
        queueId: 'Q-STALE',
        status: 'synced',
        syncedAt: now - SYNCED_HISTORY_TTL_MS - 1000,
      },
    ]),
  );

  const result = await purgeExpiredLocalData(now);

  assert.equal(result.removed, 1);
  const remaining = JSON.parse(storage.getItem(SYNC_HISTORY_KEY));
  assert.deepEqual(
    remaining.map((entry) => entry.queueId),
    ['Q-NEW'],
  );
});

test('the sync batch sends the stored officer bearer token', async () => {
  resetStorage();

  const sessionStorage = memoryStorage();
  sessionStorage.setItem('kshemos.officer-api-token', 'officer-token-123');
  globalThis.sessionStorage = sessionStorage;

  try {
    enqueueUpdate({
      incidentId: 'INC-0800',
      changes: { status: 'in_progress' },
      baseIncident: { id: 'INC-0800', version: 1 },
    });

    let headers;
    globalThis.fetch = async (url, options) => {
      headers = options.headers;
      return installedResponse({ 'INC-0800': { id: 'INC-0800', version: 2 } })(
        JSON.parse(options.body),
      );
    };

    const result = await processSyncQueue();

    assert.equal(result.synced, 1);
    assert.equal(headers.Authorization, 'Bearer officer-token-123');
    assert.equal(headers['Content-Type'], 'application/json');
  } finally {
    delete globalThis.sessionStorage;
  }
});

const base = { id: 'INC-77', version: 1, status: 'new', severity: 'medium', assigned_to: null, notes: [] };

function simulateSync(changes, respond) {
  resetStorage();
  const item = enqueueUpdate({ incidentId: base.id, changes, baseIncident: base });
  const sent = [];
  globalThis.fetch = async (_, options) => {
    const [request] = JSON.parse(options.body).items;
    sent.push(request);
    return jsonResponse({ results: [{ queue_id: request.queue_id, ...respond(sent.length) }] });
  };
  return { sent, item };
}

function conflict(version, changes) {
  return { status: 'conflict', server_incident: { ...base, version, ...changes } };
}

test('independent edits rebase once and append a note without resending stale fields', async () => {
  const { sent } = simulateSync({ status: 'new', severity: 'high', notes: 'Field' }, n =>
    n === 1 ? conflict(2, { status: 'escalated', notes: ['HQ'] }) :
      { status: 'applied', incident: { ...base, version: 3, notes: ['HQ', 'Field'] } });
  const result = await processSyncQueue();
  assert.equal(result.synced, 1);
  assert.equal(sent.length, 2);
  assert.equal(sent[1].expected_version, 2);
  assert.equal(sent[1].force, false);
  assert.notEqual(sent[0].operation_id, sent[1].operation_id);
  assert.deepEqual(sent[1].changes, { severity: 'high', notes: 'Field', operation_id: sent[1].operation_id });
  assert.equal(getSyncHistory()[0].resolutions[0].mode, 'automatic');
});

test('identical values and an already appended note finish without a second write', async () => {
  const { sent } = simulateSync({ severity: 'high', notes: 'Seen' }, () =>
    conflict(2, { severity: 'high', notes: ['Seen'] }));
  await processSyncQueue();
  assert.equal(sent.length, 1);
  assert.equal(getSyncQueue().length, 0);
  assert.equal(getSyncHistory()[0].resolution, 'already_current');
});

test('manual review sends only selected fields and detects a further concurrent edit', async () => {
  const { item, sent } = simulateSync({ status: 'resolved', assigned_to: 'A', notes: 'Field' }, n =>
    conflict(n + 1, { status: n === 1 ? 'escalated' : 'in_progress', assigned_to: 'B' }));
  await processSyncQueue();
  assert.deepEqual(getSyncQueue()[0].serverConflictData.conflictingFields, ['status', 'assigned_to']);
  await assert.rejects(resolveConflict(item.queueId, 'fields', {}, 2), /Choose/);
  await resolveConflict(item.queueId, 'fields', { status: 'local', assigned_to: 'server' }, 2);
  assert.equal(sent[1].changes.assigned_to, undefined);
  assert.equal(sent[1].changes.status, 'resolved');
  assert.equal(sent[1].changes.notes, 'Field');
  assert.equal(sent[1].expected_version, 2);
  assert.equal(sent[1].force, false);
  assert.equal(getSyncQueue()[0].serverConflictData.serverIncident.version, 3);
  await assert.rejects(resolveConflict(item.queueId, 'keep_mine', {}, 2), /changed/);
});

test('a network failure during merge preserves the rebased operation for reconnect', async () => {
  const { sent } = simulateSync({ notes: 'Field' }, n => {
    if (n === 1) return conflict(2, { assigned_to: 'HQ' });
    if (n === 2) throw new Error('Disconnected');
    return { status: 'applied', incident: { ...base, version: 3 } };
  });
  await processSyncQueue();
  assert.equal(getSyncQueue()[0].status, 'pending');
  await processSyncQueue();
  assert.equal(sent[1].operation_id, sent[2].operation_id);
  assert.equal(getSyncQueue().length, 0);
});

test('a second version mismatch stops automatic retries and blocks dependent updates', async () => {
  const { sent } = simulateSync({ severity: 'high' }, n => conflict(n + 1, { assigned_to: 'HQ' }));
  enqueueUpdate({ incidentId: base.id, baseIncident: base, changes: { status: 'resolved' } });
  await processSyncQueue();
  await processSyncQueue();
  assert.equal(sent.length, 2);
  assert.deepEqual(getSyncQueue().map(i => i.status), ['conflict', 'pending']);
});

test('masked accounts require review even with matching visible suffixes', async () => {
  resetStorage();
  const snapshot = { ...base, linked_account: '****1234' };
  const item = enqueueUpdate({ incidentId: base.id, baseIncident: snapshot, changes: { linked_account: '' } });
  globalThis.fetch = async () => jsonResponse({
    results: [{ queue_id: item.queueId, ...conflict(2, { linked_account: '****1234' }) }],
  });
  await processSyncQueue();
  assert.deepEqual(getSyncQueue()[0].serverConflictData.conflictingFields, ['linked_account']);
});

test('pending notes appear once and dependent edits retain the confirmed version', async () => {
  resetStorage();
  await updateIncident(base.id, { notes: 'Field' }, 'offline', base);
  const [projected] = overlaySyncQueue([base]);
  assert.deepEqual(projected.notes, ['Field']);
  assert.equal(projected.version, 1);
  assert.deepEqual(base.notes, []);
  await updateIncident(base.id, { status: 'resolved', resolution_notes: 'Field investigation completed.' }, 'backend', projected);
  const [first, second] = getSyncQueue();
  assert.equal(second.baseVersion, 1);
  markQueueItemConflict(first.queueId, { serverIncident: { ...base, version: 2 } });
  const [shown] = overlaySyncQueue([base]);
  assert.equal(shown._syncStatus, 'conflict');
  assert.equal(shown._queueId, first.queueId);
  assert.deepEqual(shown.notes, ['Field']);
});

test('field choices retain safe edits and record the reviewed version in history', async () => {
  const { sent, item } = simulateSync({ assigned_to: 'A', status: 'resolved', severity: 'high' },
    n => n === 1 ? conflict(2, { assigned_to: 'B', status: 'escalated' }) :
      { status: 'applied', incident: { ...base, version: 3, assigned_to: 'B', status: 'resolved', severity: 'high' } });
  await processSyncQueue();
  const choices = { assigned_to: 'server', status: 'local' };
  await resolveConflict(item.queueId, 'fields', choices, 2);
  assert.deepEqual(sent[1].changes, { status: 'resolved', severity: 'high', operation_id: sent[1].operation_id });
  const [entry] = getSyncHistory()[0].resolutions;
  assert.equal(entry.reviewedVersion, 2);
  assert.deepEqual(entry.choices, choices);
});
