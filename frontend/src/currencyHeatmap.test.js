import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const view = readFileSync(
  join(here, 'components/CurrencyBatchAuditor.jsx'),
  'utf8',
);

test('cross-correlation runs on the backend audit success path too', () => {
  // A shared helper must exist and be invoked from both the backend
  // success branch and the local fallback path (previously the backend
  // branch returned early and the heatmap stayed on seed data).
  assert.match(view, /async function runCrossCorrelation\(/);
  const calls = [...view.matchAll(/runCrossCorrelation\(validEntries\)/g)];
  assert.ok(calls.length >= 2, `expected >=2 call sites, got ${calls.length}`);

  const backendBranch = view.slice(
    view.indexOf('setEngineMode("backend")'),
    view.indexOf('setEngineMode("backend")') + 400,
  );
  assert.match(backendBranch, /runCrossCorrelation\(validEntries\)/);
});
