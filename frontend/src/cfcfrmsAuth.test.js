import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const drawer = readFileSync(
  join(here, 'components/National1930QueueDrawer.jsx'),
  'utf8',
);

test('every drawer gateway fetch sends the officer bearer token', () => {
  // The shared helper must construct a real Bearer credential.
  assert.match(drawer, /Authorization: `Bearer \$\{token\}`/);
  assert.match(drawer, /kshemos\.officer-api-token/);

  const callSites = [
    '/api/v1/1930/queue',
    '/api/cfcfrms/outbox',
    '/replay',
    '/api/v1/1930/sync-liaison-logs',
    '/poll',
    '/api/v1/1930/complaints',
  ];
  for (const marker of callSites) {
    const idx = drawer.indexOf(marker);
    assert.ok(idx > -1, `call site ${marker} exists`);
    const window = drawer.slice(Math.max(0, idx - 600), idx + 500);
    assert.match(
      window,
      /authHeaders\(\)/,
      `${marker} fetch must send authHeaders() (Bearer token)`,
    );
  }
});
