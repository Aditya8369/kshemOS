import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { fetchTrendingBackend } from './reputationHash.js';

const here = dirname(fileURLToPath(import.meta.url));

test('fetchTrendingBackend unwraps the {items} envelope', async () => {
  const originalFetch = globalThis.fetch;
  let capturedUrl;
  globalThis.fetch = async (url) => {
    capturedUrl = url;
    return {
      ok: true,
      status: 200,
      json: async () => ({ items: [{ identifier_hash: 'abc', report_count: 3 }] }),
    };
  };
  try {
    const items = await fetchTrendingBackend(5);
    assert.match(capturedUrl, /\/api\/reputation\/trending/);
    assert.equal(items.length, 1);
    assert.equal(items[0].identifier_hash, 'abc');
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('ReputationLookupCard refreshes trending from the backend after reporting', () => {
  const card = readFileSync(join(here, 'components/ReputationLookupCard.jsx'), 'utf8');
  assert.match(card, /fetchTrendingBackend/);
  const reportIdx = card.indexOf('/api/reputation/report');
  const afterReport = card.slice(reportIdx, reportIdx + 1200);
  assert.match(afterReport, /fetchTrendingBackend|setTrending/);
});
