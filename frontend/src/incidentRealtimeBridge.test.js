import test from 'node:test';
import assert from 'node:assert/strict';

import {
  applyRealtimeIncidentEvent,
  getLastStreamSeq,
} from './incidentStore.js';

function createMemoryStorage() {
  const store = new Map();
  return {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };
}

test('applyRealtimeIncidentEvent tracks monotonic seq cursor and detects resync frames', () => {
  globalThis.sessionStorage = createMemoryStorage();
  let resyncTriggered = false;

  // Initialize cache with an incident record
  globalThis.sessionStorage.setItem(
    'kshemos.cache.incidents.v2',
    JSON.stringify({
      savedAt: Date.now(),
      incidents: [{ id: 'INC-1', severity: 'medium', status: 'new', version: 1 }],
    }),
  );

  // Even when cache uses secureDraftStore (or fallback), seq tracking updates cleanly
  applyRealtimeIncidentEvent({
    channel: 'incidents:all',
    seq: 4,
    payload: { incident_id: 'INC-1', severity: 'critical', status: 'triaged', version: 2 },
  });
  assert.equal(getLastStreamSeq('incidents:all'), 4);

  // Duplicate or out-of-order seq is ignored
  const dupResult = applyRealtimeIncidentEvent({
    channel: 'incidents:all',
    seq: 3,
    payload: { incident_id: 'INC-1', severity: 'low' },
  });
  assert.equal(dupResult, false);
  assert.equal(getLastStreamSeq('incidents:all'), 4);

  // Truncated ring triggers resync callback
  applyRealtimeIncidentEvent(
    { type: 'resync_required', channel: 'incidents:all', last_seq: 4 },
    { onResync: () => { resyncTriggered = true; } },
  );
  assert.equal(resyncTriggered, true);
});
