import test from 'node:test';
import assert from 'node:assert/strict';
import {
  loadPersistedState,
  pruneExpiredEntries,
  savePersistedState,
  savePersistedStateDetailed,
  subscribePersistedState,
} from './versionedStorage.js';

function createMockStorage() {
  const store = new Map();
  let quotaFailures = 0;

  return {
    get length() {
      return store.size;
    },
    key(idx) {
      return Array.from(store.keys())[idx] ?? null;
    },
    getItem(k) {
      return store.has(k) ? store.get(k) : null;
    },
    setItem(k, v) {
      if (quotaFailures > 0) {
        quotaFailures -= 1;
        const err = new Error('Quota exceeded');
        err.name = 'QuotaExceededError';
        throw err;
      }
      store.set(k, String(v));
    },
    removeItem(k) {
      store.delete(k);
    },
    failNextQuota() {
      quotaFailures += 1;
    },
  };
}

test('loadPersistedState migrates older schema versions and persists upgraded payload', () => {
  globalThis.localStorage = createMockStorage();
  savePersistedState('draft', { title: 'Legacy' }, 1);

  const loaded = loadPersistedState('draft', {
    version: 2,
    migrate: (oldData, fromVer, toVer) => ({
      ...oldData,
      migratedFrom: fromVer,
      schema: toVer,
    }),
    validate: (d) => typeof d.title === 'string' && d.schema === 2,
  });

  assert.deepEqual(loaded, { title: 'Legacy', migratedFrom: 1, schema: 2 });

  const stored = JSON.parse(globalThis.localStorage.getItem('kshemos:draft'));
  assert.equal(stored.version, 2);
});

test('loadPersistedState removes entry and returns fallback when migration fails validation', () => {
  globalThis.localStorage = createMockStorage();
  savePersistedState('bad', { n: 1 }, 1);

  const loaded = loadPersistedState('bad', {
    version: 2,
    fallback: 'default',
    migrate: () => ({ invalid: true }),
    validate: (d) => typeof d.required === 'string',
  });

  assert.equal(loaded, 'default');
  assert.equal(globalThis.localStorage.getItem('kshemos:bad'), null);
});

test('savePersistedStateDetailed prunes expired entries and retries on QuotaExceededError', () => {
  const storage = createMockStorage();
  globalThis.localStorage = storage;

  storage.setItem(
    'kshemos:expired',
    JSON.stringify({ version: 1, data: 'old', expiresAt: Date.now() - 1000 })
  );
  storage.setItem(
    'kshemos:active',
    JSON.stringify({ version: 1, data: 'keep', expiresAt: Date.now() + 60000 })
  );

  storage.failNextQuota();
  const res = savePersistedStateDetailed('new_item', { ok: true }, 1);
  assert.equal(res.ok, true);
  assert.equal(res.prunedCount, 1);
  assert.equal(storage.getItem('kshemos:expired'), null);
  assert.ok(storage.getItem('kshemos:active'));
});

test('pruneExpiredEntries removes malformed entries safely', () => {
  const storage = createMockStorage();
  storage.setItem('kshemos:corrupt', '{not-json');
  storage.setItem('unrelated:key', '{not-json');

  const count = pruneExpiredEntries(Date.now(), storage);
  assert.equal(count, 1);
  assert.equal(storage.getItem('kshemos:corrupt'), null);
  assert.ok(storage.getItem('unrelated:key'));
});

test('subscribePersistedState notifies on matching storage events and unsubscribes cleanly', () => {
  const listeners = new Set();
  const target = {
    addEventListener(type, fn) {
      if (type === 'storage') listeners.add(fn);
    },
    removeEventListener(type, fn) {
      if (type === 'storage') listeners.delete(fn);
    },
  };

  const events = [];
  const unsubscribe = subscribePersistedState(
    'filters',
    (data, meta) => events.push({ data, meta }),
    { version: 1, target }
  );

  for (const fn of listeners) {
    fn({
      key: 'kshemos:filters',
      newValue: JSON.stringify({ version: 1, data: { severity: 'high' }, expiresAt: null }),
    });
    fn({
      key: 'kshemos:other',
      newValue: JSON.stringify({ version: 1, data: { ignored: true }, expiresAt: null }),
    });
    fn({ key: 'kshemos:filters', newValue: null });
  }

  unsubscribe();
  assert.equal(listeners.size, 0);
  assert.equal(events.length, 2);
  assert.deepEqual(events[0].data, { severity: 'high' });
  assert.equal(events[1].meta.removed, true);
});
