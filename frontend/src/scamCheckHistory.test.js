import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_HISTORY_ENTRIES,
  SCAM_CHECK_HISTORY_KEY,
  clearScamCheckHistory,
  createScamCheckSummary,
  loadScamCheckHistory,
  recordScamCheckSummary,
} from './scamCheckHistory.js';

function createMemoryStorage() {
  const store = new Map();
  return {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
    _store: store,
  };
}

describe('scamCheckHistory', () => {
  it('stores only non-PII summary fields and strips long digit runs', () => {
    const entry = createScamCheckSummary(
      {
        risk_score: 84.4,
        risk_band: 'CRITICAL',
        matched_patterns: ['digital arrest', 'urgency'],
        transcript: 'My OTP is 123456 and Aadhaar is 999988887777',
      },
      'CBI officer 9876543210',
      1700000000000
    );

    assert.deepEqual(Object.keys(entry).sort(), [
      'checkedAt',
      'claimLabel',
      'id',
      'matchedCount',
      'riskBand',
      'riskScore',
    ]);
    assert.equal(entry.riskScore, 84);
    assert.equal(entry.riskBand, 'critical');
    assert.equal(entry.matchedCount, 2);
    assert.equal(entry.claimLabel, 'CBI officer');
  });

  it('caps history at MAX_HISTORY_ENTRIES in newest-first order and clears cleanly', () => {
    const storage = createMemoryStorage();
    let history = [];
    for (let i = 0; i < MAX_HISTORY_ENTRIES + 5; i += 1) {
      history = recordScamCheckSummary(
        history,
        { risk_score: i, risk_band: 'low', matched_patterns: [] },
        'Bank officer',
        { now: 1700000000000 + i, storage }
      );
    }

    assert.equal(history.length, MAX_HISTORY_ENTRIES);
    assert.equal(history[0].riskScore, MAX_HISTORY_ENTRIES + 4);
    assert.equal(loadScamCheckHistory(storage).length, MAX_HISTORY_ENTRIES);

    const cleared = clearScamCheckHistory(storage);
    assert.deepEqual(cleared, []);
    assert.equal(storage.getItem(SCAM_CHECK_HISTORY_KEY), null);
  });

  it('handles corrupt JSON and unavailable storage gracefully', () => {
    const broken = {
      getItem: () => 'not-json',
      setItem: () => { throw new Error('quota'); },
      removeItem: () => { throw new Error('denied'); },
    };
    assert.deepEqual(loadScamCheckHistory(broken), []);
    const next = recordScamCheckSummary([], { risk_score: 50, risk_band: 'medium' }, '', { storage: broken, now: 1 });
    assert.equal(next.length, 1);
    assert.deepEqual(clearScamCheckHistory(broken), []);
  });
});
