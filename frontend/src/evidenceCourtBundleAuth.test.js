import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const view = readFileSync(join(here, 'components/evidence/EvidenceVaultView.jsx'), 'utf8');

test('case integrity + court-bundle fetches send the officer bearer token', () => {
  for (const path of ['verify-integrity', 'court-bundle']) {
    const idx = view.indexOf(path);
    assert.ok(idx > -1, `fetch for ${path} exists`);
    const window = view.slice(Math.max(0, idx - 400), idx);
    assert.match(window, /Authorization/, `${path} fetch must send Authorization`);
    assert.match(
      window,
      /kshemos\.officer-api-token/,
      `${path} fetch must read the stored officer token`,
    );
  }
});
