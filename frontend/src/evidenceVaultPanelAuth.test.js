import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const panel = readFileSync(
  join(here, 'components/EvidenceVaultPanel.jsx'),
  'utf8',
);

test('EvidenceVaultPanel sends the officer bearer and surfaces failures', () => {
  assert.match(panel, /Authorization: `Bearer \$\{token\}`/);
  assert.match(panel, /kshemos\.officer-api-token/);
  assert.match(panel, /setError/, 'failures must be surfaced, not swallowed');
  assert.doesNotMatch(
    panel,
    /if \(res\.ok\) \{\s*setRecord/,
    'intake must not silently ignore non-ok responses',
  );
});
