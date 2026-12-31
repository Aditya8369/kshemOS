import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const app = readFileSync(join(here, 'App.jsx'), 'utf8');

test('fake-document-verifier route mounts the backend-backed warrant verifier', () => {
  assert.match(
    app,
    /fake-document-verifier'\)\s*return\s*<WarrantVerifierView\s*\/>/,
    'route must render the backend-backed component',
  );
  assert.match(app, /const WarrantVerifierView = lazy\(\(\) => import\('\.\/components\/WarrantVerifierView'\)\)/);
  assert.doesNotMatch(
    app,
    /FakeDocumentVerifierView/,
    'local-only verifier must not be the mounted route component',
  );
});
