import test from 'node:test';
import assert from 'node:assert/strict';
import { recordAuditEvent } from './recordAuditEvent.js';

const event = { actor: '', action: 'handoff', from_state: 'open', to_state: 'closed' };
const respond = (status, body) => ({
  ok: status < 400,
  status,
  json: async () => body,
});

function record(responses, apiBase = 'http://api.test') {
  const localWrites = [];
  const result = recordAuditEvent({
    apiBase,
    incidentId: 'INC-1',
    event,
    appendLocal: async (...args) => {
      localWrites.push(args);
      return 'local bundle';
    },
    fetchImpl: async () => {
      const next = responses.shift();
      if (next instanceof Error) throw next;
      return next;
    },
  });
  return result.then((outcome) => ({ outcome, localWrites }));
}

test('a rejected event shows the server reason and is not stored locally', async () => {
  const { outcome, localWrites } = await record([
    respond(422, { detail: [{ loc: ['body', 'actor'], msg: 'String should have at least 1 character' }] }),
  ]);
  assert.deepEqual(outcome, {
    error: 'Event not saved (422): actor: String should have at least 1 character',
  });
  assert.equal(localWrites.length, 0);
});

test('a saved event with a failed reload is not stored a second time', async () => {
  for (const reload of [respond(500, {}), new TypeError('offline')]) {
    const { outcome, localWrites } = await record([respond(200, {}), reload]);
    assert.match(outcome.error, /^Event saved/);
    assert.equal(localWrites.length, 0);
  }
});

test('a saved event returns the server timeline', async () => {
  const { outcome, localWrites } = await record([respond(200, {}), respond(200, { entries: [] })]);
  assert.deepEqual(outcome, { bundle: { entries: [] }, engineMode: 'backend' });
  assert.equal(localWrites.length, 0);
});

test('the browser ledger is used with no backend URL or an unreachable server', async () => {
  for (const [responses, apiBase] of [[[], ''], [[new TypeError('offline')]]]) {
    const { outcome, localWrites } = await record(responses, apiBase);
    assert.deepEqual(outcome, { bundle: 'local bundle', engineMode: 'local' });
    assert.deepEqual(localWrites, [['INC-1', event]]);
  }
});
