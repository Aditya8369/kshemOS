import test from 'node:test';
import assert from 'node:assert/strict';
import { KeyEpochManager } from './keyEpochManager.js';

test('KeyEpochManager rotates epoch, re-encrypts drafts, and shreds old key', () => {
  const mgr = new KeyEpochManager(1, (e) => `secret-${e}`);
  mgr.saveRecord('draft-1', { utr: '433812345678' });
  assert.equal(mgr.records.get('draft-1').keyEpoch, 1);

  const res = mgr.rotateEpoch();
  assert.equal(res.activeEpoch, 2);
  assert.equal(res.retiredEpoch, 1);
  assert.equal(mgr.keys.has(1), false);
  assert.equal(mgr.records.get('draft-1').keyEpoch, 2);
  assert.deepEqual(mgr.readRecord('draft-1'), { utr: '433812345678' });
});
